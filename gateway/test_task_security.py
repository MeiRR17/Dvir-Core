import pathlib,tempfile,unittest,uuid,sys,subprocess,os
from unittest.mock import patch
import runtime as r
import jobs
class TaskSecurity(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=pathlib.Path(self.tmp.name)
        self.patch=patch.object(r,"ROOT",self.root);self.patch.start();r.setup()
        self.tid=str(uuid.uuid4())
        r.save({"task_id":self.tid,"status":"running","provider":"codex"})
    def tearDown(self):
        self.patch.stop();self.tmp.cleanup()
    def test_cancel_is_cooperative(self):
        with patch("os.kill") as kill,patch("os.killpg") as killpg:
            self.assertEqual(jobs.agent_cancel(self.tid)["status"],"cancellation_requested")
            self.assertTrue(r.cancellation_requested(self.tid))
            kill.assert_not_called();killpg.assert_not_called()
        other=str(uuid.uuid4())
        self.assertFalse(r.cancellation_requested(other))
    def test_cancel_marker_symlink(self):
        outside=self.root/"outside";outside.write_text("fixture")
        (self.root/"cancel"/self.tid).symlink_to(outside)
        with self.assertRaises(OSError):jobs.agent_cancel(self.tid)
        self.assertEqual(outside.read_text(),"fixture")
    def test_task_record_identity_and_symlink(self):
        p=r.taskfile(self.tid)
        p.write_text('{"task_id":"wrong"}')
        with self.assertRaises(ValueError):r.agent_status(self.tid)
        p.unlink();outside=self.root/"outside";outside.write_text("{}");p.symlink_to(outside)
        with self.assertRaises(OSError):r.agent_status(self.tid)
        self.assertEqual(jobs.agent_history()["tasks"],[])
    def test_strict_numeric_and_uuid(self):
        with self.assertRaises(ValueError):jobs.agent_history(True)
        with self.assertRaises(ValueError):jobs.agent_task_output(self.tid,True)
        with self.assertRaises(ValueError):jobs.agent_cancel("../outside")
    def test_actual_owned_child_cancellation(self):
        # Two synthetic local processes; only the owned process is passed to collector.
        args=[sys.executable,"-c","import time; time.sleep(30)"]
        owned=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,start_new_session=True)
        other=subprocess.Popen(args,start_new_session=True)
        try:
            jobs.agent_cancel(self.tid)
            with self.assertRaises(r.TaskCancelled):
                r.collect_output(owned,"fixture",r.agent_status(self.tid),timeout=3)
            self.assertIsNotNone(owned.poll())
            self.assertIsNone(other.poll())
        finally:
            for proc in (owned,other):
                if proc.poll() is None:proc.terminate();proc.wait(timeout=5)
            owned.stdin.close();owned.stdout.close()
