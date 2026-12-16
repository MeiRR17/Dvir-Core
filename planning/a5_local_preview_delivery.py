"""Disposable exact-SHA preview delivery qualification on Darwin or Linux.

No production controller, native execution, Dagu dispatch or external listener.
The owner runs this from the exact reviewed Git checkout. Builds are performed
in fresh shallow local clones; no writes to the caller's worktree.
"""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
import release
import protected_preview as preview

BASE="a46cf361908f0115e31fdc436d7b9a06fcb84225"

def run(args,env,cwd=None,timeout=180,expected=0):
    p=subprocess.run([str(x) for x in args],env=env,cwd=cwd,timeout=timeout,
                     stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    if p.returncode!=expected:
        # Build and unittest output do not contain session secrets; preview
        # subprocess stdout is intentionally not echoed.
        raise RuntimeError("command "+Path(str(args[0])).name+" exited "+str(p.returncode)+
                           ", expected "+str(expected)+"; "+p.stderr[-4000:])
    return p.stdout

def build(source,dest,sha,env,npm):
    run(["git","init","-q",dest],env)
    run(["git","-C",dest,"fetch","--no-tags","--depth=1",source,sha],env)
    run(["git","-C",dest,"-c","core.hooksPath=/dev/null","checkout","--detach","FETCH_HEAD"],env)
    preview.commit_pin(dest,sha)
    front=dest/"dashboard-refine"
    if (front/"dist").exists():raise RuntimeError("fresh build must not reuse dist")
    run([npm,"ci","--ignore-scripts","--no-audit","--no-fund"],env,front,timeout=300)
    run([npm,"run","build"],env,front,timeout=180)
    preview.commit_pin(dest,sha)
    return {k:release.sha(v) for k,v in release.manifest(dest).items() if k.startswith("refine/")}

def qualify(source,sha,previous_sha):
    preview.commit_pin(source,sha)
    if previous_sha==sha:raise ValueError("two distinct revisions required")
    if previous_sha!=BASE:raise ValueError("approved previous baseline required")
    # No production launchctl operation; no credentials inherited by child.
    npm=shutil.which("npm")
    if not npm:raise RuntimeError("existing Node/npm required")
    with tempfile.TemporaryDirectory(prefix="a5-c005-") as temp:
        work=Path(temp).resolve()
        home=work/"home";home.mkdir(mode=0o700)
        env={k:os.environ[k] for k in ("PATH","LANG","LC_ALL","LC_CTYPE") if k in os.environ}
        userconfig=work/"npm-user.conf";userconfig.touch(mode=0o600)
        globalconfig=work/"npm-global.conf";globalconfig.touch(mode=0o600)
        env.update(HOME=str(home),TMPDIR=str(work),PYTHONDONTWRITEBYTECODE="1",
                   GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL="/dev/null",
                   GIT_TERMINAL_PROMPT="0",NPM_CONFIG_USERCONFIG=str(userconfig),
                   NPM_CONFIG_GLOBALCONFIG=str(globalconfig),NPM_CONFIG_CACHE=str(work/"npm-cache"))
        prior=work/"prior";current=work/"candidate"
        old_assets=build(source,prior,previous_sha,env,npm)
        new_assets=build(source,current,sha,env,npm)
        script=current/"planning/protected_preview.py"
        env["PYTHONPATH"]=str(current/"planning")
        root=work/"dvir-preview-delivery"
        def cli(action,commit=None,checkout=None,expected=0):
            args=[sys.executable,script,action,root]
            if commit:args+=["--commit",commit]
            if checkout:args+=["--source",checkout]
            return run(args,env,expected=expected)
        cli("init")
        crash="""import os,sys
from pathlib import Path
import release,protected_preview
def hook(point):
    if point==sys.argv[4]:os._exit(73)
release.checkpoint=hook
protected_preview.prepare(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
"""
        def interrupt(checkout,commit,point):
            run([sys.executable,"-c",crash,root,checkout,commit,point],env,expected=73)
        # Interrupted first install must not create an approved release.
        interrupt(prior,previous_sha,"before-health")
        cli("recover",previous_sha,expected=1)
        if preview.read_pointer(root) is not None:raise AssertionError("first install selected")
        old=json.loads(cli("prepare",previous_sha,prior))
        for point in ("dir-fsync:selected.json","before-health","after-health"):
            interrupt(current,sha,point)
            if json.loads(cli("recover",previous_sha))!=old:raise AssertionError("prior not restored")
            if json.loads(cli("recover",previous_sha))!=old:raise AssertionError("recovery not idempotent")
            cli("recover",sha,expected=1)
        new=json.loads(cli("prepare",sha,current))
        if old==new or new["commit"]!=sha:raise AssertionError("candidate not selected")
        # Start the exact selected generation in an owned child and check the
        # private readiness handoff plus served content and authorization.
        child=subprocess.Popen([sys.executable,str(script),"serve",str(root),"--commit",sha],
                               env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+30;ready=[]
            while time.monotonic()<deadline and child.poll() is None:
                ready=list(root.glob("session-*/ready.json"))
                if ready:break
                time.sleep(.05)
            if not ready or len(ready)!=1:raise RuntimeError("no unique live readiness")
            info=json.loads(ready[0].read_text())
            u=urlsplit(info["origin"])
            if info["commit"]!=sha or u.hostname!="127.0.0.1" or u.scheme!="http":
                raise AssertionError("wrong live identity")
            auth=json.loads(Path(info["storage_state"]).read_text())
            token=auth["cookies"][0]["value"]
            def request(path,authenticated=False):
                c=http.client.HTTPConnection("127.0.0.1",u.port,timeout=10)
                try:
                    h={"Sec-Fetch-Site":"same-origin"}
                    if authenticated:h["Cookie"]="dvir_session="+token
                    c.request("GET",path,headers=h)
                    r=c.getresponse()
                    return r.status,r.getheader("Cache-Control",""),r.read(release.MAX_BYTES+1)
                finally:c.close()
            for path,wanted in new_assets.items():
                url="/"+path if path!="refine/index.html" else "/refine/"
                status,cache,data=request(url)
                if status!=200 or "no-store" not in cache or release.sha(data)!=wanted:
                    raise AssertionError("served asset mismatch: "+path)
            status,cache,data=request("/api/v2/command-center",True)
            b=json.loads(data)
            if status!=200 or "no-store" not in cache or b["execution_mode"]!="synthetic" or b["resources"]["reserved_jobs"]!=0 or b["capabilities"]["approve"]:
                raise AssertionError("unhealthy product")
            for path,code in (("/api/v2/command-center",401),("/api/status",403),("/api/control-token",403),("/api/v2/portfolio",401)):
                if request(path)[0]!=code:raise AssertionError("unauthorized route: "+path)
            cli("recover",sha,expected=1)  # lifetime lock must exclude mutation
        finally:
            if child.poll() is None:child.terminate()
            try:child.communicate(timeout=10)
            except subprocess.TimeoutExpired:child.kill();child.communicate(timeout=10)
        if json.loads(cli("recover",sha))!=new:raise AssertionError("stop changed selection")
        # An explicit cross-SHA rollback rechecks actual product health.
        if json.loads(cli("rollback",previous_sha))!=old:raise AssertionError("rollback mismatch")
        if json.loads(cli("recover",previous_sha))!=old:raise AssertionError("rollback not durable")
        cli("recover",sha,expected=1)
        directory,_=preview.generation(root,old,previous_sha)
        extra=directory/"dashboard"/"unmanifested.py"
        release.write(directory,"dashboard/unmanifested.py",b"# synthetic tamper\n")
        cli("recover",previous_sha,expected=1)
        extra.unlink()
        release.write(directory,"dashboard/refine/version.json",b"{}")
        cli("recover",previous_sha,expected=1)
        # Existing production guard, not production release acceptance.
        out=subprocess.run([sys.executable,str(current/"planning/release.py"),"apply"],
                           env=env,capture_output=True,text=True,timeout=10)
        if out.returncode==0 or "Production apply disabled" not in out.stderr:
            raise AssertionError("production path not blocked")
        return {"schema":1,"scope":"local-synthetic-preview-lifecycle",
                "platform":platform.system(),"architecture":platform.machine(),
                "commit":sha,"previous_commit":previous_sha,
                "candidate_manifest_sha256":new["manifest_sha256"],
                "previous_manifest_sha256":old["manifest_sha256"],
                "fresh_builds":2,"candidate_assets_verified":len(new_assets),
                "previous_assets_verified":len(old_assets),"first_install_recovery":True,
                "interrupted_switch_points":3,"repeated_recovery":True,
                "health_gate":True,"actual_loopback_serve":True,"lifetime_lock":True,
                "cross_sha_rollback":True,"wrong_sha_denied":True,"tamper_denied":True,
                "unauthorized_routes_denied":4,"production_apply_denied":True,
                "production_health_gap":"not-qualified","os_containment":"not-qualified",
                "browser_workflow":"not-qualified-by-this-test","native_inference_calls":0,
                "production_deployed":False,"remote_ingress":False}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--commit",required=True)
    p.add_argument("--previous",default=BASE)
    a=p.parse_args()
    print(json.dumps(qualify(a.source.resolve(),a.commit,a.previous),sort_keys=True))
if __name__=="__main__":main()
