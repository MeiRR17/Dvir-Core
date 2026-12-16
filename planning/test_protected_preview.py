"""Crash during protected preview readiness; actual HTTP product health."""
import os,json,time,http.client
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
            # Successful second selection then explicit health-gated rollback.
            second=subprocess.run(cmd,env=env,timeout=120,capture_output=True,text=True)
            self.assertEqual(second.returncode,0,second.stderr)
            self.assertNotEqual(preview.selected(root,commit),before)
            rollback=[sys.executable,str(source/"planning/protected_preview.py"),"rollback",str(root),"--commit",commit]
            result=subprocess.run(rollback,env=env,timeout=120,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(preview.selected(root,commit),before)
            serve=[sys.executable,str(source/"planning/protected_preview.py"),"serve",str(root),"--commit",commit]
            child=subprocess.Popen(serve,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                deadline=time.monotonic()+20
                ready=[]
                while time.monotonic()<deadline and child.poll() is None:
                    ready=list(root.glob("session-*/ready.json"))
                    if ready:break
                    time.sleep(.05)
                self.assertTrue(ready)
                info=json.loads(ready[0].read_text())
                self.assertEqual(info["commit"],commit)
                from urllib.parse import urlsplit
                c=http.client.HTTPConnection("127.0.0.1",urlsplit(info["origin"]).port,timeout=5)
                try:
                    c.request("GET","/refine/")
                    response=c.getresponse()
                    self.assertEqual(response.status,200)
                    response.read()
                finally:c.close()
                with self.assertRaises(BlockingIOError):preview.selected(root,commit)
            finally:
                if child.poll() is None:child.terminate()
                child.communicate(timeout=10)
            self.assertEqual(preview.selected(root,commit),before)
            with self.assertRaises(ValueError):preview.selected(root,"0"*40)
            directory,_=preview.generation(root,before,commit)
            release.write(directory,"dashboard/refine/version.json",b"{}")
            with self.assertRaises(ValueError):preview.selected(root,commit)
