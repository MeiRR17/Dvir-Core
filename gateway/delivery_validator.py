"""Validate a local delivery archive without extracting or executing any member."""
import argparse
import hashlib
import json
import os
import re
import stat
import zipfile

MAX_ARCHIVE=96*1024*1024
MAX_TOTAL=80*1024*1024
MAX_METADATA=8*1024*1024
MAX_ARTIFACT=20*1024*1024
MAX_MEMBERS=44
BASE={"manifest.json","artifact-index.json","index.html"}
SHA=re.compile(r"[0-9a-f]{64}")
ART=re.compile(r"artifacts/[0-9]{4}\.(png|bin)")

def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def strict_json(raw):
    def pairs(items):
        result={}
        for k,v in items:
            if k in result:raise ValueError("Duplicate JSON key")
            result[k]=v
        return result
    def invalid(value):raise ValueError("Non-finite JSON number")
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=invalid)

def sha(value):
    return isinstance(value,str) and SHA.fullmatch(value) is not None

def inspect_archive(stream,expected_sha256=None):
    """Caller supplies a seekable local file; optional digest must come from a trusted source."""
    result={"schema_version":1,"state":"invalid","archive_sha256":None,
            "trusted_digest_matched":False,"authenticity_verified":False,
            "delivery_authorized":False,"execution_authorized":False,
            "semantic_validation":False,"viewer_code_authenticated":False,
            "included_files_checked":0,"omitted_artifacts":None,"errors":[]}
    def require(condition,code):
        if not condition:raise ValueError(code)
    try:
        require(expected_sha256 is None or sha(expected_sha256),"invalid_expected_digest")
        stream.seek(0,os.SEEK_END)
        require(0<stream.tell()<=MAX_ARCHIVE,"archive_size_limit")
        stream.seek(0)
        digest=hashlib.sha256()
        remaining=MAX_ARCHIVE
        while True:
            chunk=stream.read(min(65536,remaining+1))
            if not chunk:break
            remaining-=len(chunk)
            require(remaining>=0,"archive_size_limit")
            digest.update(chunk)
        result["archive_sha256"]=digest.hexdigest()
        if expected_sha256 is not None:
            require(result["archive_sha256"]==expected_sha256,"external_digest_mismatch")
            result["trusted_digest_matched"]=True
        stream.seek(0)
        with zipfile.ZipFile(stream) as z:
            infos=z.infolist()
            names=[i.filename for i in infos]
            require(len(names)<=MAX_MEMBERS and len(set(names))==len(names),"member_count_or_duplicate")
            require(BASE<=set(names),"required_member_missing")
            require(all(n in BASE or ART.fullmatch(n) for n in names),"unexpected_member")
            require(sum(i.file_size for i in infos)<=MAX_TOTAL,"expanded_size_limit")
            for i in infos:
                mode=(i.external_attr>>16)&0xffff
                require(not i.is_dir() and stat.S_IFMT(mode) in (0,stat.S_IFREG),"nonregular_member")
                require(not i.flag_bits&1 and i.compress_type==zipfile.ZIP_STORED,"unsupported_encoding")
                require(i.file_size==i.compress_size and i.file_size<=(MAX_METADATA if i.filename in BASE else MAX_ARTIFACT),"member_size_limit")
            manifest=strict_json(z.read("manifest.json"))
            index=strict_json(z.read("artifact-index.json"))
            require(manifest["schema_version"]==index["schema_version"]==1 and manifest["kind"]=="project_delivery_manifest","unsupported_schema")
            require(manifest["project"]==index["project"],"project_mismatch")
            expected=manifest.pop("manifest_sha256")
            require(sha(expected) and hashlib.sha256(canonical(manifest)).hexdigest()==expected and index["manifest_sha256"]==expected,"manifest_digest_mismatch")
            require(all(manifest[k] is False for k in ("delivery_authorized","delivery_ready","execution_authorized","files_included","ci_reverified")),"unexpected_manifest_claim")
            require(all(index[k] is False for k in ("delivery_authorized","execution_authorized","semantic_validation","ci_reverified")),"unexpected_index_claim")
            refs=manifest["evidence_references"]
            require(isinstance(refs,list) and len(refs)<=100,"reference_limit")
            refmap={}
            for ref in refs:
                key=(ref["run_id"],ref["evidence_id"])
                require(all(isinstance(v,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}",v) for v in key),"invalid_evidence_identity")
                require(key not in refmap and type(ref["artifact_registered"]) is bool,"duplicate_or_invalid_reference")
                refmap[key]=ref
            wanted={k for k,v in refmap.items() if v["artifact_registered"]}
            seen=set()
            files=set()
            total=0
            entries=index["entries"]
            require(isinstance(entries,list) and len(entries)<=100,"entry_limit")
            for entry in entries:
                key=(entry["run_id"],entry["evidence_id"])
                require(key in wanted and key not in seen,"invalid_entry_scope")
                seen.add(key)
                ref=refmap[key]
                require(all(entry[k]==ref[k] for k in ("plan_id","step_id")),"entry_scope_mismatch")
                state=entry["state"]
                require(state in ("bytes_verified","missing","unavailable_or_unsafe","size_limit","file_limit"),"unknown_entry_state")
                if state!="bytes_verified":
                    require(not any(k in entry for k in ("archive_path","byte_length","sha256","png_signature")),"unexpected_omitted_payload")
                    continue
                name=entry["archive_path"]
                require(isinstance(name,str) and ART.fullmatch(name) and name in names and name not in files,"invalid_or_missing_artifact")
                require(type(entry["byte_length"]) is int and entry["byte_length"]==z.getinfo(name).file_size and sha(entry["sha256"]),"artifact_metadata_mismatch")
                require(type(entry["png_signature"]) is bool and entry["png_signature"]==name.endswith(".png"),"artifact_type_mismatch")
                with z.open(name) as file:
                    first=file.read(8)
                    require(not entry["png_signature"] or first==b"\x89PNG\r\n\x1a\n","png_signature_mismatch")
                    h=hashlib.sha256(first)
                    while chunk:=file.read(65536):h.update(chunk)
                require(h.hexdigest()==entry["sha256"],"artifact_digest_mismatch")
                files.add(name)
                total+=entry["byte_length"]
                result["included_files_checked"]+=1
            require(seen==wanted,"artifact_index_incomplete")
            require(set(names)==BASE|files,"unindexed_member")
            require(type(index["included_files"]) is int and index["included_files"]==len(files)<=40 and type(index["included_bytes"]) is int and index["included_bytes"]==total<=64*1024*1024,"artifact_totals_mismatch")
            # CRC check only; never execute HTML or regard self-reported checksums as signatures.
            z.read("index.html")
            result["omitted_artifacts"]=len(wanted)-len(files)
        result["state"]="consistent_with_recorded_digests"
    except (ValueError,KeyError,TypeError,AttributeError,OverflowError,RecursionError,RuntimeError,OSError,EOFError,zipfile.BadZipFile) as exc:
        result["errors"].append(str(exc) if type(exc) is ValueError and re.fullmatch(r"[a-z_]{1,80}",str(exc)) else "invalid_archive_or_schema")
    return result

def main():
    parser=argparse.ArgumentParser(description="Inspect a local delivery ZIP without extraction. Internal digests do not authenticate its origin.")
    parser.add_argument("archive")
    parser.add_argument("--expected-sha256",help="ZIP SHA-256 obtained independently from a trusted sender")
    args=parser.parse_args()
    try:
        fd=os.open(args.archive,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):raise ValueError("Regular file required")
            report=inspect_archive(stream,args.expected_sha256)
    except (OSError,ValueError):
        report={"state":"invalid","errors":["archive_unavailable"],"delivery_authorized":False}
    print(json.dumps(report,indent=2))
    return 0 if report["state"]=="consistent_with_recorded_digests" else 1

if __name__=="__main__":
    raise SystemExit(main())
