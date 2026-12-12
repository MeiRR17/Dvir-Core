"""Per-task local MCP capabilities. Controller selects root and exact commands.
No arbitrary shell, account access, implicit permission escalation or network listener.
"""
import argparse, hashlib, json, os, pathlib, re, stat, subprocess, sys, tempfile
import runtime

MAX_READ=2_000_000
MAX_WRITE=5_000_000
NAMES=("read_file","write_file","run_command","git_status","workspace_info","list_files","git_diff")
def tool(name,description,props,required=()):
    return {"name":name,"description":description,"inputSchema":{"type":"object","properties":props,"required":list(required),"additionalProperties":False},"annotations":{"readOnlyHint":name in ("read_file","workspace_info","git_status","list_files","git_diff"),"openWorldHint":name=="run_command","destructiveHint":name in ("write_file","run_command")}}
S={"type":"string"}
TOOLS=[
 tool("workspace_info","Return the approved workspace and exact controller-approved commands.",{}),
 tool("read_file","Read a UTF-8 project file and return its SHA256.",{"path":S},("path",)),
 tool("write_file","Create a UTF-8 file, or replace only with its previously read SHA256.",{"path":S,"content":S,"expected_sha256":S},("path","content")),
 tool("run_command","Run an exact preapproved command by index. No shell expansion or model-selected arguments.",{"index":{"type":"integer","minimum":0}},("index",)),
 tool("git_status","Inspect Git status in this workspace, without changing Git state.",{}),
 tool("list_files","List visible files and directories in an approved workspace directory.",{"path":S}),
 tool("git_diff","Read the current unstaged or staged Git diff for a specific approved file only.",{"path":S,"staged":{"type":"boolean"}},("path",))]
def approved_root(raw):
    p=pathlib.Path(raw)
    if not p.is_absolute() or p.resolve(strict=True)!=p or not p.is_dir():raise ValueError("Invalid workspace root")
    bases=[runtime.HOME/"Documents/Projects",runtime.HOME/"Applications",runtime.HOME/"Music/DvirStudio"]
    if not any(b.resolve() in p.parents or p==b.resolve() and b.name=="DvirStudio" for b in bases):
        raise PermissionError("Outside approved workspaces")
    return p
class Workspace:
    def __init__(self,root,commands=()):
        self.root=approved_root(root)
        if len(commands)>20:raise ValueError("Too many approved commands")
        self.commands=[]
        for args in commands:
            if not isinstance(args,list) or not 1<=len(args)<=20 or not all(isinstance(x,str) and 0<len(x)<=500 and "\x00" not in x for x in args):
                raise ValueError("Invalid command")
            if not pathlib.Path(args[0]).is_absolute():raise ValueError("Absolute executable required")
            self.commands.append(args)
    def path(self,raw):
        p=pathlib.Path(raw)
        if p.is_absolute():
            try:p=p.relative_to(self.root)
            except ValueError:raise PermissionError("Outside workspace")
        if not p.parts or any(x==".." or x.startswith(".") or re.search(r"(^|[._-])(secret|secrets|credential|credentials|token|tokens|private.?key)([._-]|$)",x,re.I) or x.lower().endswith((".pem",".key",".p12",".pfx")) for x in p.parts):
            raise PermissionError("Hidden, sensitive or traversal path")
        target=self.root/p
        if target.resolve()!=target:raise PermissionError("Symlink path")
        return target
    def read(self,p):
        fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as f:
            s=os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_size>MAX_READ:raise ValueError("Invalid file")
            b=f.read(MAX_READ+1)
        if len(b)>MAX_READ:raise ValueError("File too large")
        return {"content":b.decode("utf-8"),"sha256":hashlib.sha256(b).hexdigest()}
    def call(self,name,a):
        if not isinstance(a,dict):raise ValueError("Invalid arguments")
        if name=="workspace_info" and not a:return {"root":str(self.root),"approved_commands":self.commands,"shell":False}
        if name=="read_file" and set(a)=={"path"}:return self.read(self.path(a["path"]))
        if name=="write_file" and {"path","content"}<=set(a)<={"path","content","expected_sha256"}:
            p=self.path(a["path"]);data=a["content"].encode("utf-8")
            if len(data)>MAX_WRITE:raise ValueError("File too large")
            if p.exists():
                expected=a.get("expected_sha256")
                if not expected or self.read(p)["sha256"]!=expected:raise ValueError("File changed or overwrite not approved")
            elif "expected_sha256" in a:raise ValueError("Expected file missing")
            p.parent.mkdir(parents=True,exist_ok=True)
            fd,tmp=tempfile.mkstemp(dir=p.parent,prefix=".dvir-write-")
            try:
                with os.fdopen(fd,"wb") as f:f.write(data)
                if "expected_sha256" not in a:
                    os.link(tmp,p)
                else:
                    if self.read(p)["sha256"]!=a["expected_sha256"]:raise ValueError("File changed")
                    os.replace(tmp,p)
            finally:pathlib.Path(tmp).unlink(missing_ok=True)
            return {"written":True,"sha256":hashlib.sha256(data).hexdigest()}
        if name=="run_command" and set(a)=={"index"}:
            i=a["index"]
            if type(i) is not int or not 0<=i<len(self.commands):raise PermissionError("Command not approved")
            return self.run(self.commands[i])
        if name=="list_files" and set(a)<={"path"}:
            directory=self.path(a["path"]) if a.get("path") not in (None,"",".") else self.root
            if not directory.is_dir():raise ValueError("Not a directory")
            rows=[]
            for child in sorted(directory.iterdir()):
                try:self.path(str(child))
                except (OSError,ValueError,PermissionError):continue
                if child.is_symlink():continue
                if child.is_dir() or child.is_file():rows.append({"name":child.name,"kind":"directory" if child.is_dir() else "file"})
                if len(rows)>=500:break
            return {"entries":rows,"limit":500}
        if name=="git_diff" and {"path"}<=set(a)<={"path","staged"}:
            if not (self.root/".git").exists():raise ValueError("No Git checkout in workspace")
            target=self.path(a["path"])
            if not target.is_file():raise ValueError("Git diff requires a specific existing regular file")
            rel=str(target.relative_to(self.root))
            if "staged" in a and type(a["staged"]) is not bool:raise ValueError("Invalid staged flag")
            return self.run(["/usr/bin/git","--no-optional-locks","--literal-pathspecs","-c","core.fsmonitor=false","diff","--no-ext-diff","--no-textconv"]+(["--cached"] if a.get("staged") else [])+["--",rel])
        if name=="git_status" and not a:
            if not (self.root/".git").exists():raise ValueError("No Git checkout in workspace")
            return self.run(["/usr/bin/git","--no-optional-locks","-c","core.fsmonitor=false","status","--short","--branch"])
        raise ValueError("Invalid operation")
    def run(self,argv):
        with tempfile.TemporaryFile() as out:
            proc=subprocess.run(argv,cwd=self.root,env=runtime.env(),stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,timeout=90)
            out.seek(0);data=out.read(50001)
        return {"exit_code":proc.returncode,"output":data[:50000].decode("utf-8",errors="replace"),"truncated":len(data)>50000}
    def respond(self,req):
        rid=req.get("id")
        if rid is None:return None
        try:
            method=req["method"];params=req.get("params",{})
            if method=="initialize":result={"protocolVersion":params.get("protocolVersion","2025-03-26"),"capabilities":{"tools":{}},"serverInfo":{"name":"Dvir scoped workspace","version":"0.1.0"}}
            elif method=="ping":result={}
            elif method=="tools/list":result={"tools":TOOLS}
            elif method=="tools/call":
                try:
                    value=self.call(params["name"],params.get("arguments",{}))
                    result={"content":[{"type":"text","text":json.dumps(value,ensure_ascii=False)}],"structuredContent":value,"isError":False}
                except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.SubprocessError) as e:
                    result={"content":[{"type":"text","text":type(e).__name__+": "+str(e)[:500]}],"isError":True}
            else:return {"jsonrpc":"2.0","id":rid,"error":{"code":-32601,"message":"Method not found"}}
            return {"jsonrpc":"2.0","id":rid,"result":result}
        except (ValueError,TypeError,KeyError):return {"jsonrpc":"2.0","id":rid,"error":{"code":-32602,"message":"Invalid request"}}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",required=True);p.add_argument("--commands-json",default="[]")
    a=p.parse_args();w=Workspace(a.root,json.loads(a.commands_json))
    for line in sys.stdin:
        try:
            if len(line)>6_000_000:continue
            response=w.respond(json.loads(line))
            if response is not None:print(json.dumps(response,ensure_ascii=False),flush=True)
        except (ValueError,TypeError,AttributeError):continue
if __name__=="__main__":main()
