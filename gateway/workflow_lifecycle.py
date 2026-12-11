"""Explicit local dashboard lifecycle; private Unix socket, no PID-based killing."""
import argparse
import fcntl
import http.server
import http.client
import json
import os
import pathlib
import secrets
import socket
import stat
import subprocess
import sys
import threading
import time
from contextlib import closing
import runtime
import dashboard
from commissioning_preflight import assess

PORT=18766
def private_root(root):
    st=root.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("Unsafe state root")

def control_path(root):
    return root/"workflow-control.sock"

def request(root,command):
    try:private_root(root)
    except FileNotFoundError:return {"state":"not_running"}
    path=control_path(root)
    try:st=path.lstat()
    except FileNotFoundError:return {"state":"not_running"}
    if not stat.S_ISSOCK(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("Unsafe control socket")
    with closing(socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)) as conn:
        conn.settimeout(2)
        try:conn.connect(str(path))
        except (ConnectionRefusedError,FileNotFoundError):return {"state":"not_running"}
        conn.sendall(command.encode()+b"\n")
        with conn.makefile("rb") as stream:
            raw=stream.readline(1025)
        if len(raw)>1024:raise ValueError("Control response limit")
        result=json.loads(raw)
        if result.get("state") not in ("running","stopping") or result.get("port")!=PORT:
            raise ValueError("Invalid control response")
        return result

def worker(instance):
    root=runtime.ROOT
    if assess()["blocking_checks"]:raise ValueError("Preflight blocked")
    runtime.setup()
    private_root(root)
    fd=os.open(root/"workflow-lifecycle.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077 or info.st_nlink!=1:
            raise ValueError("Unsafe lifecycle lock")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        path=control_path(root)
        try:
            st=path.lstat()
            if not stat.S_ISSOCK(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
                raise ValueError("Unsafe stale socket")
            if request(root,"status")["state"]!="not_running":raise ValueError("Control socket already active")
            path.unlink()
        except FileNotFoundError:pass
        with http.server.ThreadingHTTPServer(("127.0.0.1",PORT),dashboard.Handler) as server:
            with closing(socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)) as control:
                control.bind(str(path))
                os.chmod(path,0o600)
                control.listen(4)
                control.settimeout(.25)
                stopping=threading.Event()
                def commands():
                    while not stopping.is_set():
                        try:conn,_=control.accept()
                        except socket.timeout:continue
                        except OSError:break
                        with conn:
                            try:
                                conn.settimeout(1)
                                with conn.makefile("rb") as stream:command=stream.readline(32)
                                if command not in (b"status\n",b"stop\n"):continue
                                state="stopping" if command==b"stop\n" else "running"
                                conn.sendall(json.dumps({"state":state,"port":PORT,"instance":instance}).encode()+b"\n")
                                if command==b"stop\n":
                                    stopping.set()
                                    server.shutdown()
                            except OSError:continue
                thread=threading.Thread(target=commands,daemon=True)
                thread.start()
                try:server.serve_forever(poll_interval=.2)
                finally:
                    stopping.set()
                    thread.join(timeout=2)
                    path.unlink(missing_ok=True)
    finally:os.close(fd)

def start():
    root=runtime.ROOT
    if assess()["blocking_checks"]:raise ValueError("Preflight blocked")
    existing=request(root,"status")
    if existing["state"]=="running":return existing
    if existing["state"]!="not_running":raise ValueError("Server is stopping")
    instance=secrets.token_hex(16)
    proc=subprocess.Popen([sys.executable,str(pathlib.Path(__file__).resolve()),"_worker",instance],
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        start_new_session=True,close_fds=True)
    for _ in range(80):
        if proc.poll() is not None:raise ValueError("Managed startup failed; check preflight or port")
        status=request(root,"status")
        if status.get("instance")==instance and status["state"]=="running":return status
        time.sleep(.1)
    # Do not send signals to an unverified PID or assume a late startup failed.
    raise ValueError("Startup not confirmed; check status")

def stop():
    root=runtime.ROOT
    response=request(root,"stop")
    if response["state"]=="not_running":return response
    for _ in range(50):
        try:
            state=request(root,"status")
        except (OSError,ValueError):
            # The listener may close an accepted connection while shutting down.
            time.sleep(.1)
            continue
        if state["state"]=="not_running":
            if not control_path(root).exists():return {"state":"not_running"}
        elif state.get("instance")!=response.get("instance"):raise ValueError("Instance changed")
        time.sleep(.1)
    return {"state":"stop_requested_not_confirmed"}

def health():
    before=request(runtime.ROOT,"status")
    if before["state"]!="running":return dict(before,dashboard_responding=False)
    with closing(http.client.HTTPConnection("127.0.0.1",PORT,timeout=5)) as conn:
        conn.request("GET","/")
        response=conn.getresponse()
        data=response.read(1024*1024+1)
        responding=response.status==200 and len(data)<=1024*1024 and b"Dvir Workflow" in data
    after=request(runtime.ROOT,"status")
    if after!=before:raise ValueError("Instance changed during health check")
    return dict(after,dashboard_responding=responding)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("start","status","health","stop","_worker"))
    parser.add_argument("instance",nargs="?")
    args=parser.parse_args()
    try:
        if args.action=="_worker":
            if not args.instance:raise ValueError("Missing instance")
            worker(args.instance)
            return 0
        if args.instance is not None:raise ValueError("Unexpected argument")
        result={"start":start,"status":lambda:request(runtime.ROOT,"status"),"health":health,"stop":stop}[args.action]()
        print(json.dumps({k:v for k,v in result.items() if k!="instance"}))
        return 0 if result["state"]!="stop_requested_not_confirmed" and (args.action!="health" or result.get("dashboard_responding")) else 1
    except (OSError,ValueError,KeyError,TypeError,AttributeError,RuntimeError):
        print(json.dumps({"state":"unavailable","detail":"Check local preflight, socket and port; no other process was killed."}))
        return 1
if __name__=="__main__":raise SystemExit(main())
