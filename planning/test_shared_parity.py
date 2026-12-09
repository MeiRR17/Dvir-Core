import unittest
from shared_parity import compare,FILES
class SharedParityTests(unittest.TestCase):
    def test_matching(self):
        self.assertEqual(set(compare(lambda n:n.encode(),lambda n:n.encode())),set(FILES))
    def test_drift(self):
        with self.assertRaisesRegex(ValueError,"Shared contract drift"):
            compare(lambda n:n.encode(),lambda n:b"changed")
    def test_missing(self):
        def missing(n):raise FileNotFoundError(n)
        with self.assertRaises(FileNotFoundError):compare(lambda n:n.encode(),missing)
