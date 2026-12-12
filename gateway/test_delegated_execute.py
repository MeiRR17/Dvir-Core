import unittest
from unittest.mock import patch
from pathlib import Path
import delegated_execute as ex
class NativeExecutionTests(unittest.TestCase):
    def test_explicit_controller_approval(self):
        with self.assertRaises(PermissionError):ex.execute("invalid")
    def test_native_modes(self):
        claude=ex.native_args("claude",["/usr/bin/wc -l result.txt"])
        self.assertIn("--restricted",claude)
        self.assertIn("dontAsk",claude)
        self.assertIn("Read,Write,Edit,Bash(/usr/bin/wc -l result.txt)",claude)
        codex=ex.native_args("codex")
        self.assertIn("workspace-write",codex)
        for args in (claude,codex):
            self.assertNotIn("--trust",args)
            self.assertNotIn("danger-full-access",args)
            self.assertNotIn("bypassPermissions",args)
    def test_exact_approval(self):
        for x in ("git *","ls; cat file","echo $(id)","a|b","a,b"):
            with self.assertRaises(ValueError):ex.command_rules([x])
    def test_no_implicit_bash(self):
        self.assertIn("Read,Write,Edit",ex.native_args("claude"))
        self.assertNotIn("Read,Write,Edit,Bash",ex.native_args("claude"))
if __name__=="__main__":unittest.main()
