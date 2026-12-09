import unittest
from hardware import parse_displays,parse_vm,parse_models
class TestHardware(unittest.TestCase):
    def test_display(self):
        raw="Persistent screen id: a\nType: 35 inch external screen\nResolution: 3440x1440\nHertz: 100\nRotation: 180\nResolutions for rotation 180:\nHertz: 180\n"
        self.assertEqual(parse_displays(raw)[0]["hz"],100)
        self.assertEqual(parse_displays(raw)[0]["rotation"],180)
    def test_vm(self):
        self.assertEqual(parse_vm("Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages wired down: 2.\n")["wired"],32768)
    def test_missing(self):
        self.assertIsNone(parse_displays(None));self.assertIsNone(parse_vm(None));self.assertIsNone(parse_models(None))
    def test_models(self):
        self.assertEqual(parse_models("NAME  ID  SIZE  MODIFIED\nqwen  abc  5 GB  1 day ago")[0]["size"],"5 GB")

