import pathlib,tempfile,unittest
from unittest.mock import patch
import scoped_workspace_mcp as m
class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.home=pathlib.Path(self.tmp.name).resolve();self.root=self.home/"Documents/Projects/test";self.root.mkdir(parents=True)
        p=patch.object(m.runtime,"HOME",self.home);p.start();self.addCleanup(p.stop)
        self.w=m.Workspace(str(self.root),[["/usr/bin/wc","-l","a.txt"]])
    def test_read_write_run(self):
        self.w.call("write_file",{"path":"a.txt","content":"one\n"})
        v=self.w.call("read_file",{"path":"a.txt"});self.assertEqual(v["content"],"one\n")
        self.assertEqual(self.w.call("run_command",{"index":0})["exit_code"],0)
        with self.assertRaises(ValueError):self.w.call("write_file",{"path":"a.txt","content":"two"})
        self.w.call("write_file",{"path":"a.txt","content":"two","expected_sha256":v["sha256"]})
    def test_scope(self):
        outside=self.home/"private";outside.write_text("private")
        (self.root/"link").symlink_to(outside)
        for path in ("../private",str(outside),".git/config",".env","secret.txt","link"):
            with self.assertRaises(PermissionError):self.w.path(path)
        with self.assertRaises(PermissionError):self.w.call("run_command",{"index":1})
        with self.assertRaises(PermissionError):m.Workspace(str(self.home))
    def test_listing_excludes_hidden_and_links(self):
        (self.root/"a.txt").write_text("a");(self.root/".env").write_text("hidden")
        (self.root/"link").symlink_to(self.root/"a.txt")
        self.assertEqual(self.w.call("list_files",{})["entries"],[{"name":"a.txt","kind":"file"}])
    def test_stdio_contract(self):
        r=self.w.respond({"id":1,"method":"tools/list"})
        self.assertEqual(len(r["result"]["tools"]),7)
if __name__=="__main__":unittest.main()
