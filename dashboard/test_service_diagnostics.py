import unittest
from service_diagnostics import project,log_counts,bytesize
class DiagnosticsTests(unittest.TestCase):
    def fixture(self):
        return {"state":"running","health":"healthy","oom":False,"exit":0,"restarts":0,"memory":2**31,"nano_cpus":1500000000,"image":"sha256:"+"a"*64,"privileged":False,"bindings":{"80/tcp":[{"HostIp":"127.0.0.1","HostPort":"8769"}]},"mount_types":["volume"],"secret":"SECRET"}
    def test_projection(self):
        d=project("paperless","app",self.fixture(),{"CPUPerc":"12.4%","MemUsage":"500MiB / 2GiB"},log_counts("error SECRET\nwarning PRIVATE"))
        self.assertEqual(d["memory_used_bytes"],500*2**20)
        self.assertTrue(d["loopback_policy_ok"]);self.assertTrue(d["named_volumes_only"])
        self.assertNotIn("SECRET",str(d));self.assertNotIn("PRIVATE",str(d))
        self.assertEqual(d["log_summary"]["error_like"],1)
    def test_public_and_mount_refused(self):
        d=self.fixture();d["bindings"]["80/tcp"][0]["HostIp"]="0.0.0.0";d["mount_types"]=["bind"]
        r=project("paperless","app",d)
        self.assertFalse(r["loopback_policy_ok"]);self.assertFalse(r["named_volumes_only"])
    def test_no_broker_port(self):
        d=self.fixture();d["bindings"]={}
        self.assertTrue(project("paperless","broker",d)["loopback_policy_ok"])
        self.assertFalse(project("paperless","app",d)["loopback_policy_ok"])
    def test_bytes(self):
        self.assertEqual(bytesize("1.5GiB"),int(1.5*2**30));self.assertIsNone(bytesize("unknown"))
