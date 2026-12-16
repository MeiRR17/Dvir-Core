"""Run the existing product qualification on the exact checkout without source overlays."""
from pathlib import Path
import os, sys, subprocess
root=Path(__file__).resolve().parents[1]
sha=os.environ["GITHUB_SHA"]
assert subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()==sha
assert not subprocess.check_output(["git","-C",str(root),"diff","--name-only","HEAD"],text=True).strip()
mode,dagu=sys.argv[1:]
if mode=="http":
    args=[str(root/"dashboard/qualification_shared_backend.py"),dagu]
elif mode=="browser":
    args=[str(root/"dashboard-refine/tests/a1-shared-qualification.py"),sha,dagu]
else:raise ValueError("unknown mode")
subprocess.run([sys.executable,*args],cwd=root,check=True)
