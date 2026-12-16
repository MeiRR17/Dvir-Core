"""Actual no-inference OS sandbox probe. Missing sandbox is a failure."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from workspaces.execution_containment import engine_command

class EngineContainment(unittest.TestCase):
    def test_real_engine_positive_and_external_denial(self):
        with tempfile.TemporaryDirectory(prefix="dvir-engine-") as d:
            parent=Path(d).resolve()
            state=parent/"state";state.mkdir(mode=0o700)
            work=state/"work";work.mkdir(mode=0o700)
            (work/"home").mkdir(mode=0o700)
            inside=state/"inside";inside.write_text("inside")
            outside=parent/"outside";outside.write_text("outside")
            link=state/"link";link.symlink_to(outside)
            receipt=state/"receipt"
            exe=parent/"probe"
            exe.write_text("#!"+sys.executable+"\n"+'''
import json, pathlib, subprocess, sys
out={}
for k,p in paths.items():
    try: pathlib.Path(p).read_text();out[k+"_read"]=True
    except OSError:out[k+"_read"]=False
    try:
        with pathlib.Path(p).open("a") as f:f.write("probe")
        out[k+"_write"]=True
    except OSError:out[k+"_write"]=False
child_code="from pathlib import Path\\nassert Path("+repr(paths["inside"])+").read_text().startswith('inside')\\ntry: Path("+repr(paths["outside"])+").read_text()\\nexcept OSError: print('DENIED')\\nelse: print('READ')"
child=subprocess.run([canonical_python,"-c",child_code],capture_output=True,text=True)
assert child.returncode==0,child.stderr
assert child.stdout.strip() in ("DENIED","READ")
out["child_outside_read"]=child.stdout.strip()=="READ"
pathlib.Path(receipt).write_text(json.dumps(out))
'''.replace("out={}","paths="+repr({"inside":str(inside),"outside":str(outside),"link":str(link),"traversal":str(state)+"/../outside"})+"\nreceipt="+repr(str(receipt))+"\ncanonical_python="+repr(str(Path(sys.executable).resolve()))+"\nout={}"))
            exe.chmod(0o700)
            cmd,env=engine_command([str(exe)],state,work,{})
            self.assertNotIn("OPENAI_API_KEY",env)
            p=subprocess.run(cmd,cwd=work,env=env,capture_output=True,text=True,timeout=45)
            self.assertEqual(p.returncode,0,p.stderr[-1000:])
            self.assertEqual(json.loads(receipt.read_text()),{
                "inside_read":True,"inside_write":True,"outside_read":False,
                "outside_write":False,"link_read":False,"link_write":False,
                "traversal_read":False,"traversal_write":False,"child_outside_read":False})
            self.assertEqual(outside.read_text(),"outside")
            self.assertEqual(inside.read_text(),"insideprobe")
    def test_outside_work_denied(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);a=p/"state";b=p/"other";a.mkdir(mode=0o700);b.mkdir(mode=0o700)
            with self.assertRaises(PermissionError):engine_command(["/usr/bin/true"],a,b,{})
if __name__=="__main__":unittest.main()
