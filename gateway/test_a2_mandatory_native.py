"""No actual provider calls. Mandatory negative entry point regression."""
import io,json,pathlib,tempfile,unittest,uuid
from unittest.mock import patch,Mock
import runtime as r
import jobs
from a2_runtime_adapter import ExistingGateway
from runtime import restrictive_profile_args

class MandatoryNative(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=pathlib.Path(self.tmp.name)
        self.p=patch.object(r,"ROOT",self.root);self.p.start();r.setup()
        self.tid=str(uuid.uuid4())
    def tearDown(self):
        self.p.stop();self.tmp.cleanup()
    def test_direct_submit_never_spawns(self):
        with patch("subprocess.Popen") as launch:
            with self.assertRaises(PermissionError):
                jobs.agent_submit("codex","fixture","test","synthetic","high")
            launch.assert_not_called()
        self.assertEqual(list((self.root/"tasks").glob("*")),[])
    def test_a9_mocked_runtime_still_denies_before_spawn(self):
        fake=Mock()
        fake.MODEL={"codex":"fixture"};fake.EFFORT={"codex":{"high"}}
        fake.BAD_ENV=();fake.ROOT=self.root
        fake.env.return_value={};fake.official_billing.return_value=False
        with patch.object(jobs,"r",fake),patch("subprocess.Popen") as launch:
            with self.assertRaises(PermissionError):
                jobs.agent_submit("codex","Synthetic","test","synthetic","high")
            launch.assert_not_called()
    def test_worker_forged_queue_record_denied(self):
        exact=r.exact_native_request("codex","fixture","test","synthetic","high",None)
        r.save({"task_id":self.tid,"provider":"codex","status":"queued","scope":"synthetic",
                "effort":"high","resume_task":None,"requested_model":exact["model"],
                "request_digest":exact["request_digest"]})
        envelope={"_task_id":self.tid,"provider":"codex","scope":"synthetic",
                  "prompt":"fixture","reason":"test","effort":"high","resume_task":None}
        with patch("sys.stdin",io.StringIO(json.dumps(envelope))),patch("subprocess.Popen") as launch:
            with self.assertRaises(PermissionError):jobs.worker(self.tid)
            launch.assert_not_called()
        self.assertEqual(r.agent_status(self.tid)["status"],"queued")
    def test_direct_prompt_denied_even_with_task_uuid(self):
        for provider in ("codex","claude"):
            with patch("subprocess.Popen") as launch,patch.object(r,"official_billing",return_value=True):
                with self.assertRaises(PermissionError):
                    r.agent_prompt(provider,"fixture","test","synthetic","high",_task_id=self.tid)
                launch.assert_not_called()
    def test_adapter_denies_before_reservation_or_provider_probe(self):
        authorize=Mock(return_value=True)
        backend=ExistingGateway(r,jobs,authorize)
        with patch("subprocess.Popen") as launch:
            with self.assertRaises(PermissionError):
                backend.submit("codex","fixture","test","synthetic","high",None)
            launch.assert_not_called()
        authorize.assert_not_called()
    def test_no_env_switch(self):
        with patch.dict("os.environ",{"DVIR_NATIVE_ENABLED":"1","DVIR_NATIVE_APPROVED":"1"}):
            req=r.exact_native_request("codex","fixture","test","synthetic","high",None)
            with self.assertRaises(PermissionError):r.require_native_execution("launch",req,self.tid)
    def test_exact_request_matches_adapter_digest(self):
        from a2_runtime_adapter import digest
        req=r.exact_native_request("codex","fixture","test","synthetic","high",None)
        self.assertEqual(req["request_digest"],digest("fixture","test","synthetic","high",None))
    def test_profile_minimum_read_only_no_network(self):
        work=self.root/"workspace";work.mkdir(mode=0o700)
        s=" ".join(restrictive_profile_args(work))
        self.assertIn('default_permissions="dvir_sentinel"',s)
        self.assertIn('":minimal"="read"',s)
        self.assertIn(json.dumps(str(work.resolve()))+'="read"',s)
        self.assertIn('network.enabled=false',s)
        self.assertNotIn('":root"',s)
        self.assertNotIn('="write"',s)
if __name__=="__main__":unittest.main()
