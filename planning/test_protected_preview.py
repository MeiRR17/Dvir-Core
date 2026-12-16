"""Crash during protected preview readiness; actual HTTP product health."""
import os
from pathlib import Path
import subprocess,sys,tempfile,unittest
import release
import protected_preview as preview

class ReadinessTests(unittest.TestCase):
    def test_health_boundaries(self):
        old={"entry":b"old"};new={"entry":b"new"}
        code="""import os,sys
from pathlib import Path
import release
def hook(point):
    if point==sys.argv[2]:os._exit(73)
release.checkpoint=hook
release.transaction(Path(sys.argv[1]),{'entry':b'new'},lambda:None,lambda _:None,lambda:None)
"""
        for point in ("dir-fsync:entry","before-health","after-health","journal-unlink","journal-cleared"):
            with self.subTest(point=point),tempfile.TemporaryDirectory() as d:
                root=Path(d);release.write(root,"entry",old["entry"])
                p=subprocess.run([sys.executable,"-c",code,d,point],env={**os.environ,"PYTHONPATH":str(Path(release.__file__).parent)},timeout=10)
                self.assertEqual(p.returncode,73)
                release.recover_pending(root)
                self.assertEqual(release.previous(root,new),new if point.startswith("journal-") else old)
                self.assertFalse(release.recover_pending(root))

class ProductTests(unittest.TestCase):
    def test_protected_product_and_recovery(self):
        source=Path(__file__).resolve().parents[1]
        commit=subprocess.check_output(["git","-C",str(source),"rev-parse","HEAD"],text=True).strip()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"dvir-preview-test";preview.init(root)
            cmd=[sys.executable,str(source/"planning/protected_preview.py"),"prepare",str(root),"--source",str(source),"--commit",commit]
            env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1"}
            result=subprocess.run(cmd,env=env,timeout=120,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            before=preview.selected(root,commit)
            code="""import os,sys
from pathlib import Path
import release,protected_preview
def hook(point):
    if point==sys.argv[4]:os._exit(73)
release.checkpoint=hook
protected_preview.prepare(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
"""
            for point in ("before-health","after-health"):
                p=subprocess.run([sys.executable,"-c",code,str(root),str(source),commit,point],env={**env,"PYTHONPATH":str(source/"planning")},timeout=120,capture_output=True,text=True)
                self.assertEqual(p.returncode,73,p.stderr)
                self.assertEqual(preview.selected(root,commit),before)
                self.assertEqual(preview.selected(root,commit),before)
            with self.assertRaises(ValueError):preview.selected(root,"0"*40)
            directory,_=preview.generation(root,before,commit)
            release.write(directory,"dashboard/refine/version.json",b"{}")
            with self.assertRaises(ValueError):preview.selected(root,commit)
