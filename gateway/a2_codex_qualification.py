"""Official Codex JSONL protocol qualification, not an inference transport.

The native subprocess is restricted to local thread/account-free operations.
The protocol builders are separate so a future reviewed worker can use them
under the existing Gateway's admission, provider lock and isolation.
"""
import json
import os
import select
import signal
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

MODEL="gpt-6.2-astra"

class NativeQualification:
    METHODS=frozenset({"initialize","thread/start","thread/read","thread/resume"})
    def __init__(self,binary,root):
        root=Path(root).resolve()
        home=root/"home";home.mkdir(mode=0o700)
        (home/".codex").mkdir(mode=0o700)
        work=root/"fixture";work.mkdir(mode=0o700)
        self.work=work
        self.env={"HOME":str(home),"CODEX_HOME":str(home/".codex"),"PATH":"/usr/bin:/bin:/opt/homebrew/bin",
                  "TMPDIR":str(root),"LANG":"en_US.UTF-8"}
        self.proc=subprocess.Popen([str(binary),"app-server"],cwd=work,env=self.env,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            start_new_session=True,bufsize=0)
        self.buf=b"";self.seq=0
    def send(self,x):
        self.proc.stdin.write((json.dumps(x,separators=(",",":"))+"\n").encode());self.proc.stdin.flush()
    def receive(self,deadline):
        while b"\n" not in self.buf:
            remaining=deadline-time.monotonic()
            if remaining<=0 or not select.select([self.proc.stdout],[],[],remaining)[0]:
                raise TimeoutError("native qualification response timeout")
            chunk=os.read(self.proc.stdout.fileno(),65536)
            if not chunk:
                detail=self.proc.stderr.read(4096).decode(errors="replace").strip() if self.proc.poll() is not None else ""
                raise EOFError("native qualification process ended: "+detail)
            self.buf+=chunk
            if len(self.buf)>2*1024*1024: raise ValueError("native response too large")
        line,self.buf=self.buf.split(b"\n",1)
        return json.loads(line)
    def rpc(self,method,params):
        if method not in self.METHODS: raise PermissionError("inference/other RPC prohibited")
        self.seq+=1;i=self.seq
        self.send({"id":i,"method":method,"params":params})
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            x=self.receive(deadline)
            if "method" in x and "id" in x:
                self.send({"id":x["id"],"error":{"code":-32000,"message":"Denied in qualification"}})
            elif x.get("id")==i and "method" not in x:
                if "error" in x: raise ValueError("native rejected "+method)
                return x["result"]
        raise TimeoutError("native RPC timeout")
    def initialize(self):
        self.rpc("initialize",{"clientInfo":{"name":"dvir-a2-qualification","version":"0.1.0"}})
        self.send({"method":"initialized","params":{}})
    def params(self):
        return {"cwd":str(self.work),"model":MODEL,"approvalPolicy":"never","sandbox":"read-only"}
    def create(self):
        x=self.rpc("thread/start",self.params())
        return str(uuid.UUID(x["thread"]["id"]))
    def resume(self,thread):
        x=self.rpc("thread/resume",{"threadId":str(uuid.UUID(thread)),**self.params()})
        return str(uuid.UUID(x["thread"]["id"]))
    def read(self,thread):
        x=self.rpc("thread/read",{"threadId":str(uuid.UUID(thread)),"includeTurns":False})
        return str(uuid.UUID(x["thread"]["id"]))
    def close(self):
        if self.proc.poll() is None:
            try:os.killpg(self.proc.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid,signal.SIGKILL);self.proc.wait(timeout=3)
        for f in (self.proc.stdin,self.proc.stdout,self.proc.stderr):f.close()

def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--binary",required=True);a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="dvir-a2-native-") as tmp:
        q=NativeQualification(Path(a.binary).resolve(),tmp)
        try:
            q.initialize();print("native initialize: PASS",flush=True)
            try:q.rpc("turn/start",{})
            except PermissionError:print("native inference RPC deny: PASS",flush=True)
            else:raise AssertionError("inference RPC allowed")
            # A thread without a turn may not be persisted by all native versions.
            # Record the exact phase; never send a turn to force persistence.
            try:
                sid=q.create();print("native empty thread create: PASS",flush=True)
                if q.read(sid)!=sid:raise AssertionError("thread identity mismatch")
                print("native empty thread read: PASS",flush=True)
                if q.resume(sid)!=sid:raise AssertionError("thread identity mismatch")
                print("native empty thread resume: PASS",flush=True)
            except (ValueError,TimeoutError,EOFError) as e:
                print("native empty-thread qualification incomplete:",str(e),flush=True)
                return 2
        finally:q.close()
    return 0

if __name__=="__main__":raise SystemExit(main())
