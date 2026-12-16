import pathlib,tempfile,unittest,uuid,sys,subprocess,fcntl,os
from unittest.mock import patch
import runtime as r
import jobs
class WorkerObservation(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=pathlib.Path(self.tmp.name)
        self.patch=patch.object(r,"ROOT",self.root);self.patch.start();r.setup()
        self.tid=str(uuid.uuid4())
        self.record={"task_id":self.tid,"status":"running","started_at":100,"execution_kind":"queued_worker"}
        r.save(self.record)
    def tearDown(self):self.patch.stop();self.tmp.cleanup()
    def test_absent_lock_no_mutation(self):
        p=r.taskfile(self.tid);before=p.read_bytes()
        with patch("os.kill") as kill,patch("os.killpg") as killpg,patch("subprocess.Popen") as proc:
            result=jobs.activity_observation(self.record,now=500)
            self.assertEqual(result["state"],"recovery_review_required")
            self.assertFalse(result["automatic_retry"]);self.assertFalse(result["automatic_termination"])
            kill.assert_not_called();killpg.assert_not_called();proc.assert_not_called()
        self.assertEqual(p.read_bytes(),before)
        self.assertFalse((self.root/"locks"/("job-"+self.tid)).exists())
    def test_grace_and_sync(self):
        self.assertEqual(jobs.activity_observation(self.record,now=120)["state"],"within_grace_period")
        self.assertEqual(jobs.activity_observation({**self.record,"execution_kind":"synchronous"},now=500)["state"],"overdue_unconfirmed")
        self.assertEqual(jobs.activity_observation({**self.record,"started_at":"bad"},now=500)["state"],"unconfirmed")
    def test_real_lock_held_and_released(self):
        lock=self.root/"locks"/("job-"+self.tid)
        code="import sys,fcntl; f=open(sys.argv[1],'a');fcntl.flock(f,fcntl.LOCK_EX);print('ready',flush=True);sys.stdin.read()"
        proc=subprocess.Popen([sys.executable,"-c",code,str(lock)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        try:
            self.assertEqual(proc.stdout.readline().strip(),"ready")
            self.assertEqual(jobs.activity_observation(self.record,now=500)["state"],"worker_lock_held")
        finally:proc.stdin.close();proc.wait(timeout=5);proc.stdout.close()
        self.assertEqual(jobs.activity_observation(self.record,now=500)["state"],"recovery_review_required")
    def test_symlink_lock_unconfirmed(self):
        path=self.root/"locks"/("job-"+self.tid);outside=self.root/"outside";outside.write_text("fixture");path.symlink_to(outside)
        self.assertEqual(jobs.activity_observation(self.record,now=500)["state"],"unconfirmed")
