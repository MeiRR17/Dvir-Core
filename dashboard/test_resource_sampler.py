import tempfile,unittest,json
from pathlib import Path
from resource_sampler import cpu_busy,memory_free,swap_bytes,load1,cpu_delta
from resource_history import append,read
class TestSampler(unittest.TestCase):
    def test_cpu_delta(self):
        self.assertIsNone(cpu_busy("CPU usage: 5% user, 10% sys, 85% idle"))
        self.assertEqual(cpu_busy("CPU usage: 5% user, 10% sys, 85% idle\nCPU usage: 10% user, 6% sys, 84% idle"),16)
    def test_native_tick_delta(self):
        self.assertEqual(cpu_delta((100,100,100,0),(110,106,184,0)),16)
        self.assertIsNone(cpu_delta((1,1,1,1),(1,1,1,1)))
        self.assertEqual(cpu_delta((2**32-2,0,0,0),(2,0,6,0)),40)
    def test_units_and_unknown(self):
        self.assertEqual(memory_free("System-wide memory free percentage: 85%"),85)
        self.assertEqual(swap_bytes("total = 2048.0M used = 1024.0M free = 1024.0M"),1024**3)
        self.assertEqual(load1("{ 3.27 2.1 1.4 }"),3.27)
        for fn in (cpu_busy,memory_free,swap_bytes,load1):self.assertIsNone(fn(None))
    def test_history_retention(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"history.json"
            append(p,{"disk_free":100},100000)
            self.assertEqual(len(append(p,{"disk_free":90},100030)),1)
            self.assertEqual(len(append(p,{"disk_free":90},100060)),2)
            self.assertEqual(len(read(p,200000)),0)
            self.assertEqual(len(append(p,{"disk_free":80},200000)),1)
    def test_corrupt_history(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"history.json";p.write_text("not json")
            self.assertEqual(read(p),[])
            self.assertEqual(len(append(p,{"disk_free":100})),1)
