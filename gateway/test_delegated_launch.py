import unittest
from unittest.mock import patch
from pathlib import Path
import delegated_launch as launch
class LaunchTests(unittest.TestCase):
    def test_native_modes(self):
        for provider in ("claude","codex"):
            args=launch.native_args(provider)
            self.assertNotIn("--print",args)
            self.assertNotIn("--trust",args)
            self.assertNotIn("bypassPermissions",args)
            self.assertNotIn("danger-full-access",args)
        self.assertIn("acceptEdits",launch.native_args("claude"))
        self.assertIn("workspace-write",launch.native_args("codex"))
    def test_billing_gate(self):
        with patch.dict(launch.os.environ,{},clear=True),patch.object(launch.r,"billing",return_value=False),patch.object(launch.r,"auth") as auth:
            self.assertEqual(launch.admission("claude"),["BILLING_ATTESTATION_REQUIRED"])
            auth.assert_not_called()
    def test_project_and_task(self):
        task={"id":"task","state":"queued","project":"example","project_root":"/example","agent":"claude","goal":"private example"}
        with patch.object(launch.dw,"task",return_value=task),patch.object(launch.dw,"project_root",return_value=Path("/example")),patch.object(launch,"admission",return_value=["BILLING_ATTESTATION_REQUIRED"]):
            item,root,args=launch.prepare("task")
            self.assertEqual(root,Path("/example"))
            self.assertIn("delegated_task",args[-1])
            self.assertNotIn("private example",args[-1])
            self.assertEqual(launch.preflight("task")["state"],"blocked")
        with patch.object(launch.dw,"task",return_value=task),patch.object(launch.dw,"project_root",return_value=Path("/moved")):
            with self.assertRaises(ValueError):launch.prepare("task")
if __name__=="__main__":unittest.main()
