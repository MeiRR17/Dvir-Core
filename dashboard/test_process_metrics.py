import unittest
from process_metrics import parse
from resource_incidents import derive
class TestProcessMetrics(unittest.TestCase):
    def test_private_paths_and_other_uid(self):
        raw="123 501 120.5 1024 /private/secret/Example App\n456 0 99 2048 /root/secret\n789 501 1 2048 /bin/worker"
        d=parse(raw,501)
        self.assertEqual(d["count"],2)
        self.assertEqual(d["top_cpu"][0],{"name":"Example App","cpu_percent":120.5,"rss_bytes":1048576})
        self.assertEqual(d["top_rss"][0]["name"],"worker")
        self.assertNotIn("secret",str(d))
    def test_missing_or_invalid(self):
        self.assertIsNone(parse(None,501))
        self.assertEqual(parse("1 501 nan 1 test\n2 501 -1 1 test",501)["count"],0)
    def test_incident_hysteresis(self):
        rows=[dict(epoch=100+i*60,source="launchd-sampler-v1",cpu_busy_percent=v) for i,v in enumerate([86,90,89,80,74,73])]
        a=derive(rows)
        self.assertEqual(len(a),1)
        self.assertEqual(a[0]["status"],"recovered")
        self.assertEqual(a[0]["confirmed_at"],220)
        self.assertEqual(a[0]["recovered_at"],400)
    def test_gap_not_recovery(self):
        rows=[dict(epoch=t,source="launchd-sampler-v1",cpu_busy_percent=v) for t,v in [(100,90),(160,90),(220,90),(500,5)]]
        self.assertEqual(derive(rows)[0]["status"],"interrupted")
    def test_missing_and_short_spike(self):
        rows=[dict(epoch=100+i*60,source="launchd-sampler-v1",cpu_busy_percent=v) for i,v in enumerate([99,None,99,99,5])]
        self.assertEqual(derive(rows),[])
