import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("readiness", Path(__file__).with_name("openclaw_readiness.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

class ReadinessTests(unittest.TestCase):
    @patch.object(mod.shutil, "which", return_value=None)
    @patch.object(mod.subprocess, "run")
    def test_missing(self, run, which):
        self.assertEqual(mod.probe("openclaw", ["--version"]), {"available": False})
        run.assert_not_called()

    @patch.object(mod.shutil, "which", return_value="/bin/example")
    @patch.object(mod.subprocess, "run")
    def test_success(self, run, which):
        run.return_value = subprocess.CompletedProcess([], 0, "1.2.3\n", "")
        self.assertEqual(mod.probe("openclaw", ["--version"]), {"available": True, "version_ok": True, "version": "1.2.3"})
        run.assert_called_once_with(["/bin/example", "--version"], capture_output=True, text=True, timeout=10, check=False)

    @patch.object(mod.shutil, "which", return_value="/bin/example")
    @patch.object(mod.subprocess, "run", side_effect=subprocess.TimeoutExpired("example", 10))
    def test_timeout(self, run, which):
        self.assertEqual(mod.probe("openclaw", ["--version"]), {"available": True, "version_ok": False})

    @patch.object(mod.shutil, "which", return_value="/bin/example")
    @patch.object(mod.subprocess, "run", side_effect=OSError)
    def test_os_error(self, run, which):
        self.assertFalse(mod.probe("openclaw", ["--version"])["version_ok"])

    @patch.object(mod.shutil, "which", return_value="/bin/example")
    @patch.object(mod.subprocess, "run")
    def test_nonzero(self, run, which):
        run.return_value = subprocess.CompletedProcess([], 1, "unexpected", "error")
        self.assertIsNone(mod.probe("openclaw", ["--version"])["version"])

    @patch.object(mod, "probe", return_value={"available": False})
    def test_inventory(self, probe):
        result = mod.inventory()
        self.assertEqual(result["schema_version"], 1)
        self.assertEqual(set(result["tools"]), {"openclaw", "node", "npm", "ollama", "codex", "claude"})

if __name__ == "__main__":
    unittest.main()
