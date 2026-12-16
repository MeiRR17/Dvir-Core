"""Disposable qualification-only PWA staging. Never install a live release."""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import re
import shutil

REQUIRED={"index.html","manifest.webmanifest","sw.js","icon.svg",
          "icon-192.png","icon-512.png","version.json"}
ASSET=re.compile(r"assets/[A-Za-z0-9_.-]+\.(?:js|css)\Z")

def inventory(directory):
    if directory.is_symlink() or not directory.is_dir():
        raise RuntimeError("PWA build/staging directory missing or unsafe")
    result={}
    for p in sorted(directory.rglob("*")):
        name=p.relative_to(directory).as_posix()
        if p.is_symlink():
            raise RuntimeError("PWA symlink denied: "+name)
        if p.is_dir():
            if name!="assets":
                raise RuntimeError("unexpected PWA directory: "+name)
            continue
        if not p.is_file() or (name not in REQUIRED and not ASSET.fullmatch(name)):
            raise RuntimeError("unexpected PWA file: "+name)
        result[name]=hashlib.sha256(p.read_bytes()).hexdigest()
    if not REQUIRED<=result.keys() or not any(x.endswith(".js") and x.startswith("assets/") for x in result) or not any(x.endswith(".css") and x.startswith("assets/") for x in result):
        raise RuntimeError("incomplete PWA build; build exact checkout before qualification")
    return result

@contextmanager
def staged_pwa(root):
    """Use actual dist; refuse stale or mismatched existing staging.

    Only create dashboard/refine in the disposable qualification checkout;
    leave any preexisting directory untouched. Remove only this invocation's
    generated staging on exit. No network, subprocess, build or service here.
    """
    root=Path(root)
    source=root/"dashboard-refine/dist"
    destination=root/"dashboard/refine"
    expected=inventory(source)
    created=False
    if destination.exists() or destination.is_symlink():
        if inventory(destination)!=expected:
            raise RuntimeError("staged PWA differs from exact build; use a fresh checkout")
    else:
        destination.mkdir(mode=0o700)
        created=True
    try:
        if created:
            shutil.copytree(source,destination,dirs_exist_ok=True)
        if inventory(destination)!=expected:
            raise RuntimeError("PWA staging verification failed")
        print("PWA qualification staging verified:",len(expected),"files; created:",created,flush=True)
        yield destination
    finally:
        if created:
            shutil.rmtree(destination)
