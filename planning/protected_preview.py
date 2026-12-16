"""Protected local synthetic preview; never starts the installed dashboard."""
import argparse
import faulthandler
import hashlib
import http.client as http_client
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import threading
import time
import uuid
import release

MARKER="preview-owner.json"
POINTER="selected.json"
PREVIOUS="previous.json"
MANIFEST="preview-manifest.json"
PREFIXES=("dashboard/","workflows/","gateway/","integrations/mcp/",
          "integrations/portfolio/","shared/","workspaces/","maintenance/","planning/")
SUFFIXES={".py",".json",".html",".js",".css",".yaml",".yml",".md",".txt"}
def private(path):
    s=path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
        raise PermissionError("private preview directory required")
def init(root):
    if not root.name.startswith("dvir-preview-") or root.resolve().is_relative_to(release.RUNTIME.parent.resolve()):
        raise ValueError("dedicated preview root required")
    root.mkdir(mode=0o700,exist_ok=False)
    release.write(root,MARKER,b'{"schema":1,"purpose":"synthetic-preview"}')
def check_root(root):
    private(root)
    if not root.name.startswith("dvir-preview-") or release.regular(root/MARKER)!=b'{"schema":1,"purpose":"synthetic-preview"}':
        raise PermissionError("not a dedicated preview root")
    if root.resolve().is_relative_to(release.RUNTIME.parent.resolve()):
        raise PermissionError("installed runtime forbidden")
def git(source,*args):
    return subprocess.check_output(["git","-C",str(source),*args],timeout=30)
def commit_pin(source,expected):
    if not isinstance(expected,str) or not re.fullmatch("[0-9a-f]{40}",expected) or git(source,"rev-parse","HEAD").decode().strip()!=expected:
        raise ValueError("source commit mismatch")
    if git(source,"status","--porcelain","--untracked-files=no"):
        raise ValueError("tracked source is dirty")
def make_generation(root,source,expected):
    commit_pin(source,expected)
    name="generation-"+uuid.uuid4().hex
    directory=root/name
    directory.mkdir(mode=0o700)
    files={}
    for item in git(source,"ls-tree","-r","-z",expected).split(b"\0"):
        if not item:continue
        info,raw=item.split(b"\t",1); mode,kind,blob=info.decode().split()
        path=raw.decode()
        if not path.startswith(PREFIXES) or Path(path).suffix not in SUFFIXES:continue
        if mode not in ("100644","100755") or kind!="blob":raise ValueError("unsafe tracked member")
        release.validate_key(path)
        data=release.regular(release.scoped(source,path))
        if hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()!=blob:
            raise ValueError("tracked blob mismatch")
        files[path]=data
    for path,data in release.manifest(source).items():
        if path.startswith("refine/"):files["dashboard/"+path]=data
    for path,data in files.items():release.write(directory,path,data)
    manifest={"schema":1,"commit":expected,"files":{p:release.sha(v) for p,v in files.items()}}
    raw=json.dumps(manifest,sort_keys=True,separators=(",",":")).encode()
    release.write(directory,MANIFEST,raw)
    release.sync_dir(root)
    return {"generation":name,"commit":expected,"manifest_sha256":release.sha(raw)}
def read_pointer(root):
    raw=release.previous(root,{POINTER:None})[POINTER]
    return json.loads(raw) if raw is not None else None
def generation(root,pointer,expected):
    if not isinstance(pointer,dict) or set(pointer)!={"generation","commit","manifest_sha256"} or pointer["commit"]!=expected:
        raise ValueError("selected commit mismatch")
    name=pointer["generation"]
    if not re.fullmatch("generation-[a-f0-9]{32}",name):raise ValueError("bad generation")
    directory=release.scoped(root,name);private(directory)
    raw=release.regular(directory/MANIFEST)
    if release.sha(raw)!=pointer["manifest_sha256"]:raise ValueError("manifest digest mismatch")
    m=json.loads(raw)
    if m["schema"]!=1 or m["commit"]!=expected or not m["files"]:raise ValueError("manifest commit mismatch")
    actual=set()
    for current,dirs,files in os.walk(directory,followlinks=False):
        for name in dirs:
            if (Path(current)/name).is_symlink():raise ValueError("symlink in generation")
        for name in files:
            member=Path(current)/name
            if member.is_symlink():raise ValueError("symlink in generation")
            actual.add(member.relative_to(directory).as_posix())
    if actual!=set(m["files"])|{MANIFEST}:raise ValueError("unmanifested generation member")
    for path,h in m["files"].items():
        release.validate_key(path)
        if release.sha(release.regular(release.scoped(directory,path)))!=h:raise ValueError("member digest mismatch")
    return directory,m
def request(http,path,cookie=None):
    c=http_client.HTTPConnection("127.0.0.1",http.server_port,timeout=10)
    try:
        headers={"Sec-Fetch-Site":"same-origin"}
        if cookie:headers["Cookie"]="dvir_session="+cookie
        c.request("GET",path,headers=headers)
        r=c.getresponse()
        return r.status,r.getheader("Cache-Control",""),r.read(release.MAX_BYTES+1)
    finally:c.close()
def start_product(root,directory,m,launch_id=None,progress=lambda _:None):
    sys.dont_write_bytecode=True
    state=root/("session-"+(launch_id or uuid.uuid4().hex));state.mkdir(mode=0o700)
    progress("session-created")
    home=state/"home";home.mkdir(mode=0o700)
    tmp=state/"tmp";tmp.mkdir(mode=0o700)
    # Separate fixture HOME and cwd. Not an OS security sandbox.
    # Do not inherit provider credentials or application configuration.
    preserved={k:os.environ[k] for k in ("PATH","LANG","LC_ALL","LC_CTYPE") if k in os.environ}
    os.environ.clear();os.environ.update(preserved)
    os.environ.update(HOME=str(home),TMPDIR=str(tmp),PYTHONDONTWRITEBYTECODE="1")
    os.chdir(directory)
    standard=[x for x in sys.path if x and any(Path(x).resolve().is_relative_to(Path(prefix).resolve()) for prefix in (sys.base_prefix,sys.prefix))]
    sys.path[:]=[str(directory/"dashboard"),str(directory),str(directory/"integrations/mcp"),str(directory/"integrations/portfolio")]+standard
    progress("import-product")
    from server import create_server,Handler
    from pilot_backend import provision_fixture_grant
    from workflows.contract import digest
    from workflows.library import fixture
    if Path(sys.modules["server"].__file__).resolve()!=directory/"dashboard/server.py":
        raise RuntimeError("wrong product source")
    token=secrets.token_hex(32)
    definition=fixture();goal="Synthetic report"
    req={"workflow_id":definition["id"],"workflow_version":definition["version"],
         "definition_digest":digest(definition),"input_digest":digest({"goal":goal}),
         "idempotency_key":uuid.uuid4().hex,"inputs":{"goal":goal}}
    provision_fixture_grant(state/"runs",token,req,time.time()+600,integrated=True)
    from integrations.portfolio.test_portfolio import catalog
    cat=state/"catalog.json"
    release.write(state,"catalog.json",json.dumps(catalog()).encode())
    progress("fixture-provisioned")
    http=create_server(0,state/"runs",cat,"gh:1")
    if http.RequestHandlerClass is not Handler or http.server_address[0]!="127.0.0.1":
        http.server_close();raise RuntimeError("wrong listener")
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    progress("loopback-listening")
    try:
        status,cache,raw=request(http,"/api/v2/command-center",token)
        b=json.loads(raw)
        if status!=200 or "no-store" not in cache or b["execution_mode"]!="synthetic" or b["schema_version"]!="2.0" or b["capabilities"]["approve"] or b["resources"]["reserved_jobs"]!=0:
            raise RuntimeError("product health denied")
        if not b["capabilities"]["submit"] or len(b["projects"]["projects"])!=1:raise RuntimeError("fixture not commissioned")
        if any(agent.get("available") for agent in b["agents"] if agent["id"]!="fixture-engine"):
            raise RuntimeError("unexpected native capability")
        for path,want in (("/api/v2/command-center",401),("/api/status",403),("/api/control-token",403)):
            if request(http,path)[0]!=want:raise RuntimeError("denied path exposed")
        progress("api-health-passed")
        for path,h in m["files"].items():
            if not path.startswith("dashboard/refine/"):continue
            url="/"+path.removeprefix("dashboard/")
            if url=="/refine/index.html":url="/refine/"
            status,cache,raw=request(http,url)
            if status!=200 or "no-store" not in cache or release.sha(raw)!=h:raise RuntimeError("served build mismatch")
        auth={"cookies":[{"name":"dvir_session","value":token,"domain":"127.0.0.1","path":"/","expires":-1,"httpOnly":True,"secure":False,"sameSite":"Strict"}],"origins":[]}
        release.write(state,"browser.json",json.dumps(auth).encode())
        progress("assets-health-passed")
        return http,thread,state
    except BaseException:
        http.shutdown();http.server_close();thread.join(timeout=10);raise
def stop(http,thread):
    http.shutdown();http.server_close();thread.join(timeout=10)
    if thread.is_alive():raise RuntimeError("preview failed to stop")
def switch_locked(root,pointer):
    old=read_pointer(root)
    def verify():
        directory,m=generation(root,pointer,pointer["commit"])
        http,thread,_=start_product(root,directory,m)
        stop(http,thread)
    entries={POINTER:json.dumps(pointer,sort_keys=True).encode(),
             PREVIOUS:json.dumps(old,sort_keys=True).encode()}
    release.transaction_locked(root,entries,verify,lambda _:None,lambda:None)
    return pointer
def prepare(root,source,expected):
    check_root(root)
    with release.guard(root):
        release.recover_locked(root)
        pointer=make_generation(root,source,expected)
        return switch_locked(root,pointer)
def rollback(root,expected):
    check_root(root)
    with release.guard(root):
        release.recover_locked(root)
        raw=release.previous(root,{PREVIOUS:None})[PREVIOUS]
        if raw is None:raise ValueError("no previous approved generation")
        target=json.loads(raw)
        generation(root,target,expected)
        return switch_locked(root,target)

def selected(root,expected):
    check_root(root)
    with release.guard(root):
        release.recover_locked(root)
        pointer=read_pointer(root)
        generation(root,pointer,expected)
        return pointer
def serve(root,expected,launch_id=None):
    # Preserve the existing handoff for A1; a supervised launch can bind it
    # to one fresh session and to the actual serving process.
    if launch_id is not None and not re.fullmatch("[a-f0-9]{32}",launch_id):
        raise ValueError("invalid launch identity")
    started=time.monotonic()
    def progress(stage):
        print("preview-stage "+stage+" "+str(round(time.monotonic()-started,3)),file=sys.stderr,flush=True)
    progress("startup")
    check_root(root)
    with release.guard(root):
        progress("guard-acquired")
        release.recover_locked(root)
        progress("recovery-complete")
        pointer=read_pointer(root)
        directory,m=generation(root,pointer,expected)
        progress("manifest-verified")
        # Capture a bounded startup stack if the real product blocks; this
        # watchdog is diagnostic only and does not extend the health deadline.
        faulthandler.dump_traceback_later(10,repeat=False)
        try:http,thread,state=start_product(root,directory,m,launch_id,progress)
        finally:faulthandler.cancel_dump_traceback_later()
        try:
            info={"commit":expected,"origin":"http://127.0.0.1:"+str(http.server_port),
                  "storage_state":str(state/"browser.json"),"pid":os.getpid(),
                  "launch_id":state.name.removeprefix("session-"),
                  "manifest_sha256":pointer["manifest_sha256"]}
            release.write(state,"ready.json",json.dumps(info).encode())
            progress("readiness-published")
            print("Protected synthetic preview ready; private handoff "+str(state/"ready.json"),flush=True)
            thread.join()
        finally:stop(http,thread)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["init","prepare","recover","rollback","serve"])
    p.add_argument("root",type=Path)
    p.add_argument("--source",type=Path)
    p.add_argument("--commit")
    p.add_argument("--ready-id")
    a=p.parse_args();root=a.root.absolute()
    if a.ready_id is not None and a.action!="serve":p.error("--ready-id is serve-only")
    if a.action=="init":init(root)
    elif a.action=="prepare":
        if a.source is None:raise ValueError("source required")
        print(json.dumps(prepare(root,a.source.resolve(),a.commit)))
    elif a.action=="recover":print(json.dumps(selected(root,a.commit)))
    elif a.action=="rollback":print(json.dumps(rollback(root,a.commit)))
    else:serve(root,a.commit,a.ready_id)
if __name__=="__main__":main()
