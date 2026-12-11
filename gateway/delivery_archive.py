"""Local delivery ZIP: only exact registered, byte-verified artifacts; no executable archive paths."""
import hashlib
import html
import io
import json
import os
import pathlib
import sqlite3
import stat
import threading
import zipfile
from contextlib import closing
from evidence import validate_record
from evidence_artifacts import private_descriptor, MAX_RECHECK_BYTES
from delivery_manifest import build_delivery

MAX_TOTAL=64*1024*1024
MAX_FILES=40
_LOCK=threading.Lock()

def read_verified_bytes(root,record,budget):
    artifact=record["artifact"]
    validate_record(record)
    size=artifact["byte_length"]
    if size>MAX_RECHECK_BYTES or size>budget:
        raise ValueError("Artifact size limit")
    parts=artifact["path"].split("/")
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    fd=os.open(root,flags)
    try:
        private_descriptor(fd)
        for part in parts[:-1]:
            child=os.open(part,flags,dir_fd=fd)
            os.close(fd)
            fd=child
            private_descriptor(fd)
        item=os.open(parts[-1],os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW,dir_fd=fd)
        with os.fdopen(item,"rb") as stream:
            before=private_descriptor(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or before.st_size!=size:
                raise ValueError("Unsafe or changed artifact")
            data=stream.read(size+1)
            after=os.fstat(stream.fileno())
            if (len(data)!=size or (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=
                (after.st_size,after.st_mtime_ns,after.st_ctime_ns) or
                hashlib.sha256(data).hexdigest()!=artifact["sha256"]):
                raise ValueError("Artifact integrity mismatch")
    finally:
        os.close(fd)
    return data

def build_archive(root,snapshot,project):
    if not _LOCK.acquire(blocking=False):
        raise ValueError("Archive export busy")
    try:
        return _build_archive(pathlib.Path(root),snapshot,project)
    finally:
        _LOCK.release()

def _build_archive(root,snapshot,project):
    manifest=build_delivery(snapshot,project)
    entries=[]
    buffer=io.BytesIO()
    total=0
    included=0
    esc=lambda value:html.escape(str(value),quote=True)
    with zipfile.ZipFile(buffer,"w",compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("manifest.json",json.dumps(manifest,ensure_ascii=False,indent=2))
        for index,ref in enumerate(manifest["evidence_references"],1):
            if not ref["artifact_registered"]:continue
            entry={k:ref[k] for k in ("run_id","evidence_id","plan_id","step_id")}
            entry["state"]="unavailable_or_unsafe"
            entries.append(entry)
            if included>=MAX_FILES:
                entry["state"]="file_limit";continue
            try:
                with closing(sqlite3.connect((root/"evidence.sqlite").absolute().as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
                    row=db.execute("SELECT payload FROM evidence WHERE run_id=? AND evidence_id=?",
                                   (ref["run_id"],ref["evidence_id"])).fetchone()
                if not row:raise FileNotFoundError()
                record=validate_record(json.loads(row[0]))
                if (record["source"]!="controller" or record.get("project")!=project or
                    any(record.get(k)!=ref[k] for k in ("run_id","evidence_id","plan_id","step_id","status","observed_at_utc")) or
                    record.get("commit_sha")!=ref["commit_sha"]):
                    raise ValueError("Evidence scope changed")
                artifact=record["artifact"]
                if artifact["byte_length"]>min(MAX_RECHECK_BYTES,MAX_TOTAL-total):
                    entry["state"]="size_limit";continue
                data=read_verified_bytes(root/"evidence-artifacts",record,MAX_TOTAL-total)
                # Only PNG signature receives an image extension. All other bytes are inert .bin.
                png=artifact["media_type"]=="image/png" and data.startswith(b"\x89PNG\r\n\x1a\n")
                name=f"artifacts/{index:04d}"+(".png" if png else ".bin")
                archive.writestr(name,data)
                total+=len(data);included+=1
                entry.update(state="bytes_verified",archive_path=name,byte_length=len(data),
                             sha256=artifact["sha256"],png_signature=png)
            except FileNotFoundError:
                entry["state"]="missing"
            except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):
                pass
        report={"schema_version":1,"project":project,"manifest_sha256":manifest["manifest_sha256"],
                "entries":entries,"included_files":included,"included_bytes":total,
                "max_files":MAX_FILES,"max_total_bytes":MAX_TOTAL,
                "delivery_authorized":False,"execution_authorized":False,
                "semantic_validation":False,"ci_reverified":False}
        archive.writestr("artifact-index.json",json.dumps(report,ensure_ascii=False,indent=2))
        rows=[]
        for e in entries:
            name=e.get("archive_path")
            link=('<a href="'+esc(name)+'">Open bytes</a>') if name else ""
            preview=('<img loading="lazy" src="'+esc(name)+'" alt="Registered screenshot">') if e.get("png_signature") else ""
            rows.append("<tr><td>"+esc(e["run_id"])+" / "+esc(e["evidence_id"])+"</td><td>"+esc(e["state"])+"</td><td>"+link+preview+"</td></tr>")
        page=('<!doctype html><html lang="en"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src \'self\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>Delivery evidence</title><style>body{font:16px system-ui;margin:32px;color:#182333}table{border-collapse:collapse;width:100%}td,th{padding:12px;border-bottom:1px solid #ccc;text-align:left}img{display:block;max-width:480px;width:100%;margin-top:8px}</style><h1>'+esc(project)+'</h1><p>Local evidence archive. Byte integrity only; not a delivery approval. No CI recheck or semantic validation. Treat contents as private.</p><p><a href="manifest.json">Manifest</a> · <a href="artifact-index.json">Artifact index</a></p><table><tr><th>Evidence</th><th>State</th><th>Artifact</th></tr>'+"".join(rows)+"</table></html>")
        archive.writestr("index.html",page)
    return buffer.getvalue()
