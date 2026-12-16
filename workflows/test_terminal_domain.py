"""Real synthetic Darwin boundary: escaped child blocks the terminal proof."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from workspaces.execution_containment import FixtureDomain, engine_command, gated_engine_command, prepare_import_root
from workspaces.owned_process_tree import OwnedProcessGroup

class DomainTests(unittest.TestCase):
    def test_escaped_sandbox_member_is_not_quiescent(self):
        self.assertEqual(sys.platform,"darwin","Darwin containment qualification required")
        with tempfile.TemporaryDirectory(prefix="dvir-domain-test-") as root:
            parent=Path(root).resolve()
            state=parent/"state"; state.mkdir(mode=0o700)
            work=state/"work"; work.mkdir(mode=0o700)
            (work/"home").mkdir(mode=0o700)
            prepare_import_root(work)
            seen=state/"escaped"; finished=state/"finished"
            child_code=("import os,time;from pathlib import Path;"
                        "os.setsid();Path("+repr(str(seen))+").write_text('escaped');"
                        "time.sleep(4);Path("+repr(str(finished))+").write_text('finished')")
            exe=parent/"probe"
            python=str(Path(sys.executable).resolve())
            exe.write_text("#!"+sys.executable+"\nimport subprocess,time\nfrom pathlib import Path\n"
                +"subprocess.Popen(["+repr(python)+",'-c',"+repr(child_code)+"],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)\n"
                +"deadline=time.monotonic()+3\nwhile not Path("+repr(str(seen))+").exists():\n"
                +"    if time.monotonic()>deadline:raise RuntimeError('child did not start')\n    time.sleep(.02)\n")
            exe.chmod(0o700)
            cmd,env=engine_command([str(exe)],state,work,{})
            domain=FixtureDomain(state,work)
            try:
                p=subprocess.Popen(gated_engine_command(cmd),cwd=work,env=env,
                    stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
                group=OwnedProcessGroup(p)
                try:
                    end=time.monotonic()+5
                    while not domain.observe_group(p.pid):
                        self.assertFalse(group.leader_exited())
                        self.assertLess(time.monotonic(),end)
                        time.sleep(.025)
                    p.stdin.write(b"G");p.stdin.close()
                    end=time.monotonic()+5
                    while not group.leader_exited():
                        self.assertLess(time.monotonic(),end)
                        time.sleep(.025)
                    self.assertEqual(group.stop().returncode,0)
                    self.assertTrue(seen.exists())
                    self.assertFalse(finished.exists())
                    self.assertFalse(domain.quiescent({}),"escaped sandbox member must block terminal proof")
                    end=time.monotonic()+8
                    while not finished.exists():
                        self.assertLess(time.monotonic(),end)
                        time.sleep(.05)
                    self.assertTrue(domain.quiescent({}))
                finally:
                    if p.stdin and not p.stdin.closed:p.stdin.close()
                    if group.group_exit is None:group.stop()
            finally:
                domain.close()

if __name__=="__main__":unittest.main()
