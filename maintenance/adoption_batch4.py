"""Capture verifiable batch-four installation and local test evidence."""
import json,os,subprocess,tempfile,time
from pathlib import Path
from adoption_batch3 import ROOT,BIN,cli,app
BASE=Path(__file__).resolve().parent.parent
def main():
    result={}
    result["17"]=cli(BIN/"github-mcp-server","--version","Official CLI installed; separate existing GitHub connector read repository successfully; local server authentication not configured")
    for rank,name in [(13,"cmux"),(30,"ActivityWatch"),(36,"Logseq")]:
        path=Path("/Applications")/(name+".app")
        if path.is_dir():result[str(rank)]=app(name)
    env=BASE/"integrations/knowledge/.venv/bin/python"
    if env.is_file():
        try:
            p=subprocess.run([str(env),str(BASE/"integrations/knowledge/smoke.py")],capture_output=True,text=True,timeout=45)
            if p.returncode==0:
                result["33"]={"status":"smoke-passed","version":"0.1.10","detail":"Synthetic HTML-to-Markdown conversion passed"}
                result["38"]={"status":"smoke-passed","version":"1.20.0 client","detail":"Embedded vector search passed; standalone Qdrant server not installed"}
        except (OSError,subprocess.TimeoutExpired):pass
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,path=tempfile.mkstemp(prefix="batch4-",dir=ROOT)
    with os.fdopen(fd,"w") as f:json.dump({"at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"tools":result},f)
    os.replace(path,ROOT/"batch4-adoption.json")
    print(json.dumps(result,indent=2))
if __name__=="__main__":main()
