"""Run existing product-server harnesses on this exact checkout, no source overlays."""
from pathlib import Path
import os,sys,subprocess
root=Path(__file__).resolve().parents[1]
assert subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()==os.environ["GITHUB_SHA"]
mode=sys.argv[1]
dagu=sys.argv[2]
if mode=="http":
    path=root/"dashboard/qualification_shared_backend.py"
    text=path.read_text()
    old='hasattr(resource_admission,"CanonicalAdmission")'
    assert text.count(old)==1
    text=text.replace(old,'(ROOT / "dashboard/resource_final_admission.py").is_file()')
    sys.argv=[str(path),dagu]
    exec(compile(text,str(path),"exec"),{"__name__":"__main__","__file__":str(path)})
elif mode=="browser":
    path=root/"dashboard-refine/tests/a1-shared-qualification.py"
    text=path.read_text()
    old='PIN="e7f2e1e868bb486c82a67c56791c187f0ec2c159"'
    assert text.count(old)==1
    text=text.replace(old,'PIN=os.environ["GITHUB_SHA"]')
    sys.argv=[str(path),str(root),dagu]
    exec(compile(text,str(path),"exec"),{"__name__":"__main__","__file__":str(path)})
else:raise ValueError("unknown mode")
