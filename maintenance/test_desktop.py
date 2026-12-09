import unittest
from unittest.mock import patch
from types import SimpleNamespace
import desktop

class DesktopTests(unittest.TestCase):
    def test_unknown_action_rejected(self):
        with patch.object(desktop.subprocess, "run") as run:
            with self.assertRaises(KeyError):
                desktop.perform("arbitrary-command")
            run.assert_not_called()

    def test_health_denied(self):
        with patch.object(desktop.subprocess, "run", return_value=SimpleNamespace(returncode=1, stdout="", stderr="denied")):
            self.assertFalse(desktop.perform("health")["ui_elements_enabled"])

    def test_health_enabled(self):
        with patch.object(desktop.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="true\n", stderr="")):
            self.assertTrue(desktop.perform("health")["ui_elements_enabled"])

    def test_conflict_action_requires_matching_dialog(self):
        script = desktop.SCRIPTS["rectangle-resolve-tiling"]
        self.assertIn('static text "Conflict with macOS tiling"', script)
        self.assertIn('button "Disable in macOS"', script)

