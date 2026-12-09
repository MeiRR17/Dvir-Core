import unittest
from unittest.mock import patch
import macos as m

class Tests(unittest.TestCase):
    def test_allowlist(self):
        with self.assertRaises(KeyError):
            m.app_path("untrusted")
    def test_reject_failed_launch(self):
        with patch.object(m, "verify", return_value={"signature":{"exit":1,"output":"bad"},"gatekeeper":{"exit":0}}), patch.object(m,"run") as run:
            with self.assertRaises(RuntimeError):
                m.launch("rectangle")
            run.assert_not_called()
    def test_reject_invalid_snapshot(self):
        with self.assertRaises(ValueError):
            m.restore("../bad")
    def test_configure_restores_on_failure(self):
        with patch.object(m,"snapshot",return_value="test"), patch.object(m,"write_key",side_effect=RuntimeError("failed")), patch.object(m,"restore") as restore:
            with self.assertRaises(RuntimeError):
                m.configure()
            restore.assert_called_once_with("test")

if __name__ == "__main__":
    unittest.main()

