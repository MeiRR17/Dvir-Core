import tempfile,unittest
from pathlib import Path
from release import transaction,previous
class ReleaseTests(unittest.TestCase):
    def test_failed_release_restores_existing_and_removes_new(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"server.py").write_bytes(b"old");entries={"server.py":b"new","new.js":b"asset"}
            prior=previous(root,entries);events=[]
            def verify():raise RuntimeError("fixture")
            with self.assertRaisesRegex(RuntimeError,"fixture"):
                transaction(root,entries,verify,lambda old:events.append(old),lambda:events.append("recovered"))
            self.assertEqual(previous(root,entries),prior);self.assertEqual(events,[prior,"recovered"])
    def test_success(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);entries={"server.py":b"new","refine/index.html":b"entry"}
            transaction(root,entries,lambda:None,lambda old:None,lambda:None)
            self.assertEqual(previous(root,entries),entries)
    def test_refuse_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);outside=root/"outside";outside.write_bytes(b"safe");(root/"server.py").symlink_to(outside)
            with self.assertRaises(ValueError):transaction(root,{"server.py":b"new"},lambda:None,lambda x:None,lambda:None)
            self.assertEqual(outside.read_bytes(),b"safe")
    def test_backup_failure_prevents_mutation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"server.py";p.write_bytes(b"old")
            def fail(old):raise OSError("fixture")
            with self.assertRaises(OSError):transaction(root,{"server.py":b"new"},lambda:None,fail,lambda:None)
            self.assertEqual(p.read_bytes(),b"old")
