import tempfile,unittest,subprocess
from pathlib import Path
from project_inventory import inventory
from resource_history import append
class TestViews(unittest.TestCase):
    def test_repo_metadata(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"fixture";p.mkdir()
            subprocess.run(["/usr/bin/git","init","-q",str(p)],check=True)
            subprocess.run(["/usr/bin/git","-C",str(p),"-c","user.email=fixture@example.invalid","-c","user.name=Fixture","commit","--allow-empty","-qm","fixture"],check=True)
            r=inventory(Path(t))
            self.assertEqual(r["projects"][0]["name"],"fixture")
            self.assertEqual(r["projects"][0]["tracked_changes"],0)
    def test_history_interval_and_expiration(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"history.json"
            self.assertEqual(len(append(p,{"disk_free":100},100000)),1)
            self.assertEqual(len(append(p,{"disk_free":90},100030)),1)
            self.assertEqual(len(append(p,{"disk_free":90},100060)),2)
            self.assertEqual(len(append(p,{"disk_free":80},200000)),1)
