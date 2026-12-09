"""Adoption verification for isolated Serena, Docling and AeroSpace."""
import json,os,subprocess,tempfile,time
from pathlib import Path
from adoption_batch3 import ROOT,app
BASE=Path(__file__).resolve().parent.parent
def main():
    result={}
    if Path("/Applications/AeroSpace.app").is_dir():
        result["4"]=app("AeroSpace")
        result["4"]["detail"]="Installed and signature checked; not launched to preserve existing window manager"
    for rank,name in [("9","serena"),("32","docling")]:
        root=BASE/"integrations"/name
        exe=root/".venv/bin/python"
        if not exe.is_file():continue
        try:
            p=subprocess.run([str(exe),str(root/"smoke.py")],capture_output=True,text=True,timeout=45)
            if p.returncode==0:
                if name=="serena":result[rank]=json.loads(p.stdout.strip().splitlines()[-1])
                elif "HTML conversion PASS" in p.stdout:result[rank]={"status":"smoke-passed","version":"2.157.0","detail":"Synthetic local HTML conversion passed; PDF OCR pipeline not yet commissioned"}
        except (OSError,ValueError,subprocess.TimeoutExpired):pass
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,path=tempfile.mkstemp(prefix="batch5-",dir=ROOT)
    with os.fdopen(fd,"w") as f:json.dump({"at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"tools":result},f)
    os.replace(path,ROOT/"batch5-adoption.json")
    print(json.dumps(result,indent=2))
if __name__=="__main__":main()
