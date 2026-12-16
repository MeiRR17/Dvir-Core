"""Real child-process crashes, not caught Python exceptions."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import release

OLD={"server.py":b"old-server","refine/index.html":b"old-entry","new.js":None}
NEW={"server.py":b"new-server","refine/index.html":b"new-entry","new.js":b"asset"}
CHILD="""import os,sys
from pathlib import Path
import release
from test_release_crash import OLD,NEW
root=Path(sys.argv[1]); mode=sys.argv[2]; target=sys.argv[3]
def hook(point):
    if target==point:os._exit(73)
release.checkpoint=hook
if mode=='apply':
    release.transaction(root,NEW,lambda:None,lambda x:None,lambda:None)
elif mode=='recover':release.recover_pending(root)
elif mode=='rollback':release.rollback_to(root,OLD)
elif mode=='serve':release.serve(root)
"""
class CrashTests(unittest.TestCase):
    def setup_root(self,root):
        for key,data in OLD.items():
            if data is not None:release.write(root,key,data)
    def child(self,root,mode,point):
        env=dict(os.environ,PYTHONPATH=str(Path(release.__file__).parent))
        return subprocess.run([sys.executable,"-c",CHILD,str(root),mode,point],
                              env=env,timeout=10,capture_output=True)
    def test_every_apply_boundary(self):
        points=["file-fsync:"+release.JOURNAL,"replace:"+release.JOURNAL,
                "dir-fsync:"+release.JOURNAL,"journal-ready"]
        points += [phase+":"+key for key in NEW for phase in ("file-fsync","replace","dir-fsync")]
        points += ["journal-unlink","journal-cleared"]
        for point in points:
            with self.subTest(point=point),tempfile.TemporaryDirectory() as d:
                root=Path(d);self.setup_root(root)
                self.assertEqual(self.child(root,"apply",point).returncode,73)
                release.recover_pending(root)
                expected=NEW if point in ("journal-unlink","journal-cleared") else OLD
                self.assertEqual(release.previous(root,NEW),expected)
                self.assertFalse(release.recover_pending(root))
    def test_every_recovery_boundary_and_repeat(self):
        points=[phase+":"+key for key in ("server.py","refine/index.html")
                for phase in ("file-fsync","replace","dir-fsync")]
        points+=["delete:new.js","journal-unlink","journal-cleared"]
        for point in points:
            with self.subTest(point=point),tempfile.TemporaryDirectory() as d:
                root=Path(d);self.setup_root(root)
                self.assertEqual(self.child(root,"apply","dir-fsync:new.js").returncode,73)
                self.assertEqual(self.child(root,"recover",point).returncode,73)
                release.recover_pending(root)
                self.assertEqual(release.previous(root,NEW),OLD)
                self.assertFalse(release.recover_pending(root))
    def test_explicit_rollback_interruption(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.setup_root(root)
            release.transaction(root,NEW,lambda:None,lambda x:None,lambda:None)
            self.assertEqual(self.child(root,"rollback","replace:server.py").returncode,73)
            self.assertTrue(release.recover_pending(root))
            self.assertEqual(release.previous(root,NEW),OLD)
    def test_startup_exec_recovers_before_import(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            old=b"from pathlib import Path\nassert (Path(__file__).parent/'entry.js').read_bytes()==b'old'\nprint('OLD READY')\n"
            release.write(root,"server.py",old)
            release.write(root,"entry.js",b"old")
            with release.guard(root):
                release.journal(root,{"server.py":old,"entry.js":b"old"})
                release.write(root,"server.py",b"raise AssertionError('mixed startup')\n")
                release.write(root,"entry.js",b"new")
            result=self.child(root,"serve","none")
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn(b"OLD READY",result.stdout)
            self.assertFalse(release.recover_pending(root))
    def test_guard_and_corrupt_journal_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.setup_root(root)
            with release.guard(root):
                result=self.child(root,"serve","none")
                self.assertNotEqual(result.returncode,0)
            release.atomic_bytes(root,release.JOURNAL,b"{}")
            before=release.previous(root,NEW)
            self.assertNotEqual(self.child(root,"serve","none").returncode,0)
            self.assertEqual(release.previous(root,NEW),before)
            self.assertTrue((root/release.JOURNAL).exists())

    def test_live_exec_holds_guard_until_exit(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            release.write(root,"server.py",b"from pathlib import Path\nimport time\nPath(__file__).with_name('ready').touch()\ntime.sleep(30)\n")
            env=dict(os.environ,PYTHONPATH=str(Path(release.__file__).parent))
            proc=subprocess.Popen([sys.executable,"-c",CHILD,str(root),"serve","none"],env=env)
            try:
                deadline=time.monotonic()+5
                while not (root/"ready").exists() and time.monotonic()<deadline and proc.poll() is None:
                    time.sleep(.02)
                self.assertTrue((root/"ready").exists())
                with self.assertRaises(BlockingIOError):
                    release.transaction(root,{"server.py":b"new"},lambda:None,lambda x:None,lambda:None)
                self.assertFalse((root/release.JOURNAL).exists())
            finally:
                if proc.poll() is None:proc.terminate()
                proc.wait(timeout=5)
            self.assertFalse(release.recover_pending(root))
