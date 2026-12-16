"""Native gate unit tests: no provider calls and no real account evidence."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
import runtime
from a2_runtime_adapter import ExistingGateway,digest

class NativeGateTests(unittest.TestCase):
    def setup_backend(self):
        r=Mock()
        r.MODEL={"codex":"gpt-6.2-astra"}
        r.BAD_ENV=()
        r.auth.return_value={"ok":True}
        r.official_billing.return_value=True
        r.agent_usage.return_value={"auth":"chatgpt","plan":"plus","ordinary_usage_allowed":True,
            "credits_present":False,"quota_exhausted":False,"checked_at":time.time()}
        jobs=Mock()
        return r,jobs
    def test_no_controller_no_dispatch(self):
        r,j=self.setup_backend()
        b=ExistingGateway(r,j)
        self.assertFalse(b.admission("codex"))
        with self.assertRaises(PermissionError):b.submit("codex","fixture","reason","synthetic","high",None)
        j.agent_submit.assert_not_called()
    def test_billing_quota_and_stale_deny(self):
        r,j=self.setup_backend()
        b=ExistingGateway(r,j,lambda req:True)
        r.official_billing.return_value=False
        self.assertFalse(b.admission("codex"))
        r.official_billing.return_value=True
        q=r.agent_usage.return_value
        for key,val in (("credits_present",True),("quota_exhausted",True),("ordinary_usage_allowed",None),
                        ("plan","unknown"),("checked_at",time.time()-300)):
            with self.subTest(key=key):
                saved=q[key];q[key]=val
                self.assertFalse(b.admission("codex"))
                q[key]=saved
        self.assertFalse(b.admission("claude"))
        j.agent_submit.assert_not_called()
    def test_exact_grant_and_digest(self):
        r,j=self.setup_backend();seen=[]
        b=ExistingGateway(r,j,lambda req:seen.append(req) or False)
        with self.assertRaises(PermissionError):b.submit("codex","fixture","reason","synthetic","high",None)
        self.assertEqual(seen[0]["request_digest"],digest("fixture","reason","synthetic","high",None))
        j.agent_submit.assert_not_called()
        b.dispatch_authorize=lambda req: req==seen[0]
        b.submit("codex","fixture","reason","synthetic","high",None)
        j.agent_submit.assert_called_once_with("codex","fixture","reason","synthetic","high",None)
    def test_strict_attestation_file(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(runtime,"ROOT",Path(tmp)):
            p=Path(tmp)/"billing-attestation.json"
            data={"owner_confirmed":True,"codex":True,"recorded_at":time.time()}
            p.write_text(json.dumps(data));p.chmod(0o600)
            self.assertFalse(runtime.official_billing("codex"))
            data["official_observations"]={"codex":{"source":"official_usage_page","credits_disabled":True,
                "auto_reload_disabled":True,"balance_zero":True,"observed_at":time.time()}}
            p.write_text(json.dumps(data));self.assertTrue(runtime.official_billing("codex"))
            p.chmod(0o644);self.assertFalse(runtime.official_billing("codex"));p.chmod(0o600)
            data["official_observations"]["codex"]["observed_at"]=time.time()-90000
            p.write_text(json.dumps(data));self.assertFalse(runtime.official_billing("codex"))
            p.unlink();outside=Path(tmp)/"other";outside.write_text(json.dumps(data));p.symlink_to(outside)
            self.assertFalse(runtime.official_billing("codex"))
if __name__=="__main__":unittest.main()
