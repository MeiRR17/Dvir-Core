"""Actual end-to-end read-only tool calls; retain only commissioning evidence."""
import json,subprocess,sys,time,tempfile,os
from pathlib import Path
from importlib.metadata import version
HERE=Path(__file__).resolve().parent
STATE=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
def main():
    calls=[("productivity_overview",{},"task_counts"),("productivity_services",{},"services"),
           ("productivity_resources",{},"disk_free_bytes"),("productivity_tool_status",{"rank":1},"rank")]
    results=[]
    for name,args,expected in calls:
        p=subprocess.run([sys.executable,str(HERE/"scoped_call.py")],input=json.dumps({"tool":name,"arguments":args}),
                         text=True,capture_output=True,timeout=40,check=True)
        d=json.loads(p.stdout);assert d["tool_count"]==4 and d["tool"]==name and expected in d["result"]
        value=d["result"][expected]
        if name=="productivity_overview":assert sum(value.values())==71
        elif name=="productivity_services":assert len(value)==5
        elif name=="productivity_resources":assert type(value) is int and value>0
        else:assert value==1
        results.append({"name":name,"status":"read-only-call-passed"})
        print(name,value,flush=True)
    for req in [{"tool":"shell"},{"tool":"productivity_tool_status","arguments":{"rank":True}},{"tool":"productivity_resources","arguments":{"url":"http://external.invalid"}}]:
        p=subprocess.run([sys.executable,str(HERE/"scoped_call.py")],input=json.dumps(req),text=True,capture_output=True,timeout=10)
        assert p.returncode!=0
    data={"at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"status":"verified",
          "sdk_version":version("mcp"),"tools":results,"negative_probes":3,
          "transport":"Existing authenticated terminal / separate local stdio adapter",
          "unified_gateway_registered":False,"direct_chatgpt_catalog_registered":False}
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".scoped-mcp-",dir=STATE)
    with os.fdopen(fd,"w") as f:json.dump(data,f)
    os.replace(tmp,STATE/"scoped-mcp.json")
    print(json.dumps(data))
if __name__=="__main__":main()
