"""Offline verification of the exact synthetic dashboard screenshot CI bundle."""
import argparse
import hashlib
import json
import pathlib
import re
import stat
import struct
import zipfile
from delivery_validator import strict_json

LEGACY_IMAGES={"dashboard-synthetic.png","workspace-overview-synthetic.png",
        "workspace-evidence-synthetic.png","workspace-mobile-synthetic.png"}
IMAGES=LEGACY_IMAGES|{"workspace-quality-synthetic.png","workspace-continuity-synthetic.png",
        "workspace-delivery-synthetic.png","workspace-diagnostics-synthetic.png"}
MANIFESTS={"manifest.json","workspace-previews.json"}
MEMBERS=IMAGES|MANIFESTS
MAX_ZIP=32*1024*1024
MAX_IMAGE=16*1024*1024
MAX_META=128*1024

def inspect(path,commit,run_id,archive_sha256=None):
    if not re.fullmatch(r"[0-9a-f]{40}",commit) or not re.fullmatch(r"[1-9][0-9]{0,19}",str(run_id)):
        raise ValueError("Expected exact commit and run ID")
    if archive_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}",archive_sha256):
        raise ValueError("Expected SHA-256")
    with pathlib.Path(path).open("rb") as stream:
        digest=hashlib.sha256()
        size=0
        while block:=stream.read(65536):
            size+=len(block)
            if size>MAX_ZIP:raise ValueError("Archive size limit")
            digest.update(block)
        actual=digest.hexdigest()
        if archive_sha256 is not None and actual!=archive_sha256:raise ValueError("Archive digest mismatch")
        stream.seek(0)
        with zipfile.ZipFile(stream) as z:
            infos=z.infolist()
            names={i.filename for i in infos}
            if len(infos)!=len(names) or names not in (MEMBERS,LEGACY_IMAGES|MANIFESTS):
                raise ValueError("Unexpected or duplicate members")
            for i in infos:
                limit=MAX_IMAGE if i.filename in IMAGES else MAX_META
                if (i.file_size>limit or i.is_dir() or i.flag_bits&1 or
                    i.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) or
                    stat.S_IFMT(i.external_attr>>16) not in (0,stat.S_IFREG)):
                    raise ValueError("Unsafe ZIP member")
            main=strict_json(z.read("manifest.json"))
            workspace=strict_json(z.read("workspace-previews.json"))
            for manifest in (main,workspace):
                if (manifest["classification"]!="synthetic_ci_fixture" or manifest["owner_data"] is not False or
                    manifest["commit_sha"]!=commit or str(manifest["workflow_run_id"])!=str(run_id)):
                    raise ValueError("Manifest identity mismatch")
            version=workspace.get("schema_version",1)
            if type(version) is not int or version not in (1,2):
                raise ValueError("Unknown screenshot schema")
            images=LEGACY_IMAGES if version==1 else IMAGES
            if names!=images|MANIFESTS:raise ValueError("Schema member mismatch")
            entries=[main,*workspace["images"]]
            if len(entries)!=len(images) or {e["filename"] for e in entries}!=images:
                raise ValueError("Manifest members mismatch")
            verified=[]
            for entry in entries:
                name=entry["filename"]
                data=z.read(name)
                if len(data)<24 or data[:16]!=b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
                    raise ValueError("Invalid PNG header")
                width,height=struct.unpack(">II",data[16:24])
                if (not 0<width<=20000 or not 0<height<=30000 or width*height>80_000_000 or
                    type(entry["byte_length"]) is not int or len(data)!=entry["byte_length"] or
                    hashlib.sha256(data).hexdigest()!=entry["sha256"] or
                    (width,height)!=(entry["width"],entry["height"])):
                    raise ValueError("Screenshot digest or dimensions mismatch")
                verified.append({"filename":name,"width":width,"height":height,"sha256":entry["sha256"]})
    return {"state":"consistent","bundle_schema_version":version,"commit":commit,"workflow_run_id":str(run_id),
            "archive_sha256":actual,"expected_archive_digest_matched":archive_sha256 is not None,
            "images":sorted(verified,key=lambda i:i["filename"]),
            "classification":"synthetic_ci_fixture","owner_data_claim":False,
            "png_decoding_verified":False,"authenticity_independently_verified":False,
            "owner_mac_commissioned":False,"production_ready":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    parser.add_argument("--commit",required=True)
    parser.add_argument("--run-id",required=True)
    parser.add_argument("--archive-sha256")
    args=parser.parse_args()
    try:report=inspect(args.archive,args.commit,args.run_id,args.archive_sha256)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,zipfile.BadZipFile):
        print(json.dumps({"state":"rejected"}));return 1
    print(json.dumps(report,indent=2));return 0

if __name__=="__main__":raise SystemExit(main())
