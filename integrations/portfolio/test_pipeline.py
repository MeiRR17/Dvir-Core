import json
import unittest
from upstream import qualify, publish_draft
class PipelineTest(unittest.TestCase):
    def test_qualification_and_publish_boundary(self):
        head="a"*40; old="b"*40; branch="upstream-review/"+"a"*16
        receipt={"status":"prepared_unqualified","branch":branch,"head":head,"base_pin":old}
        calls=[]
        def runner(name, sha):
            calls.append((name,sha)); return 0
        review=qualify(receipt,runner)
        self.assertEqual(len(calls),5)
        self.assertTrue(all(sha==head for _,sha in calls))
        with self.assertRaises(ValueError):qualify(receipt,lambda n,s:1)
        commands=[]
        remote="https://github.com/example/mirror.git"
        def cmd(argv):
            commands.append(argv)
            if argv[:3]==["gh","repo","view"]: return json.dumps({"nameWithOwner":"example/mirror","visibility":"PRIVATE"})
            if "get-url" in argv:return remote
            if "rev-parse" in argv:return head
            if "ls-remote" in argv:return old+"\trefs/heads/main"
            if "push" in argv:return ""
            if argv[:3]==["gh","pr","create"]:return "https://github.com/example/mirror/pull/1"
            raise AssertionError(argv)
        with self.assertRaises(ValueError):publish_draft("/fixture",review,destination="example/mirror",base_branch="main",expected_base=old,command=cmd)
        self.assertEqual(commands,[])
        r=publish_draft("/fixture",review,destination="example/mirror",base_branch="main",expected_base=old,approved=True,command=cmd)
        self.assertEqual(r["status"],"draft_pr_created")
        self.assertTrue(any("--draft" in a for a in commands))
        self.assertFalse(any("--force" in a for a in commands))
    def test_public_destination_denied(self):
        review={"status":"review_candidate","draft_pr_only":True,"merge":False,"head":"a"*40,"branch":"upstream-review/"+"a"*16}
        with self.assertRaises(ValueError):publish_draft("/fixture",review,destination="example/mirror",base_branch="main",expected_base="b"*40,approved=True,command=lambda a:json.dumps({"nameWithOwner":"example/mirror","visibility":"PUBLIC"}))
