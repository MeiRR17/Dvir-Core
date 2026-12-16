"""No inference: temporary records and owned synthetic OS children."""
import json,pathlib,subprocess,sys,tempfile,unittest,uuid
from unittest.mock import patch
import runtime as r
import jobs
class NativeAcceptance(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=pathlib.Path(self.tmp.name)
        self.p=patch.object(r,"ROOT",self.root);self.p.start();r.setup()
        self.tid=str(uuid.uuid4());self.sid=str(uuid.uuid4())
        self.work=self.root/"work"/self.tid;self.work.mkdir(mode=0o700)
        self.record={"task_id":self.tid,"provider":"codex","scope":"synthetic",
                     "status":"completed","session_id":self.sid,"work_id":self.tid,
                     "requested_model":r.MODEL["codex"],"observed_models":[r.MODEL["codex"]]}
        r.save(self.record)
    def tearDown(self):
        self.p.stop();self.tmp.cleanup()
    def test_unverified_resume_denied_before_queue(self):
        r.save(dict(self.record,status="completed_model_unverified",observed_models=[]))
        with patch.object(jobs.subprocess,"Popen") as launch:
            with self.assertRaises(ValueError):
                jobs.agent_submit("codex","fixture","test","synthetic",resume_task=self.tid)
            launch.assert_not_called()
        self.assertEqual(len(list((self.root/"tasks").glob("*.json"))),1)
    def test_resume_identity_and_model(self):
        self.assertEqual(r.verified_resume(self.tid,"codex","synthetic")["session_id"],self.sid)
        for change in ({"observed_models":[]},{"observed_models":["other"]},
                       {"requested_model":"other"},{"session_id":"bad"},
                       {"work_id":"../outside"},{"status":"running"}):
            r.save(dict(self.record,**change))
            with self.assertRaises(ValueError):r.verified_resume(self.tid,"codex","synthetic")
    def test_resume_symlink_workspace(self):
        self.work.rmdir();outside=self.root/"outside";outside.mkdir()
        self.work.symlink_to(outside,target_is_directory=True)
        with self.assertRaises(ValueError):r.verified_resume(self.tid,"codex","synthetic")
    def test_tool_event_stops_owned_process_only(self):
        marker=self.root/"sentinel";marker.write_text("unchanged")
        payload=json.dumps({"type":"item.started","item":{"type":"command_execution"}})
        code="import time,sys; print(sys.argv[1],flush=True); time.sleep(30)"
        owned=subprocess.Popen([sys.executable,"-c",code,payload],stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE,text=True,start_new_session=True)
        other=subprocess.Popen([sys.executable,"-c","import time; time.sleep(30)"],start_new_session=True)
        try:
            with self.assertRaises(r.UnexpectedNativeEffect):
                r.collect_output(owned,"fixture",self.record,timeout=3)
            self.assertIsNotNone(owned.poll());self.assertIsNone(other.poll())
            self.assertEqual(marker.read_text(),"unchanged")
        finally:
            for p in (owned,other):
                if p.poll() is None:p.terminate();p.wait(timeout=5)
            owned.stdin.close();owned.stdout.close()
if __name__=="__main__":unittest.main()
