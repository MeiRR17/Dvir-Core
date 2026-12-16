"""Real OS subprocess fixtures, no provider inference or native account access."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"gateway"))
import runtime
import jobs
from a2_runtime_adapter import ExistingGateway, RuntimeAdapter
from worker_process_stop import OwnedGatewayStop, OwnedTurn


def uid(): return str(uuid.uuid4())


class ActualStopTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.patch=patch.object(runtime,"ROOT",self.root)
        self.patch.start()
        runtime.setup()
        self.execution_allowed=True
        self.backend=ExistingGateway(runtime,jobs,dispatch_authorize=lambda request: self.execution_allowed)
        self.adapter=RuntimeAdapter(self.root/"adapter",self.backend)
        self.sid=self.adapter.create_session("codex")
        self.bound=OwnedTurn(uid(),"fixture",uid(),uuid.uuid4().hex,self.sid,uid(),uid())
        self.stop_allowed=True
        self.proof=False
        self.children=[]
        self.thread=None
        self.errors=[]
        with self.adapter.tx() as db:
            db.execute("INSERT INTO turns(id,session,idem,digest,status,task) VALUES(?,?,?,?,?,?)",
                       (self.bound.turn_id,self.sid,"fixture","fixture","running",self.bound.task_id))
        self.record={"task_id":self.bound.task_id,"provider":"codex","scope":"synthetic",
                     "requested_model":self.backend.model("codex"),"status":"running",
                     "started_at":time.time(),"execution_kind":"queued_worker"}
        runtime.save(self.record)
        self.bridge=OwnedGatewayStop(self.adapter,self.resolve,self.authorize,self.quiescent)

    def resolve(self,run,fence):
        return self.bound if (run,fence)==(self.bound.run_id,self.bound.fence) else None

    def authorize(self,b,operation):
        return self.stop_allowed and b==self.bound and operation in ("cancel","observe_stop")

    def quiescent(self,b):
        return self.proof and b==self.bound and self.child.poll() is not None

    def tearDown(self):
        for p in self.children:
            if p.poll() is None: p.kill()
            p.wait(timeout=5)
        if self.thread: self.thread.join(timeout=10)
        for p in self.children:
            for stream in (p.stdin,p.stdout,p.stderr):
                if stream and not stream.closed: stream.close()
        self.patch.stop()
        self.tmp.cleanup()

    def request(self):
        return self.bridge.request_stop(self.bound.run_id,self.bound.fence)

    def confirm(self):
        return self.bridge.confirm_stop(self.bound.run_id,self.bound.fence)

    def start_owned(self,ignore_term):
        ready=self.root/"ready"
        code=("import pathlib,signal,sys,time;"
              +("signal.signal(signal.SIGTERM,signal.SIG_IGN);" if ignore_term else "")
              +"pathlib.Path(sys.argv[1]).write_text('ready');time.sleep(45)")
        self.child=subprocess.Popen([sys.executable,"-c",code,str(ready)],
                      stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                      text=True,start_new_session=True)
        self.children.append(self.child)
        self.sentinel=subprocess.Popen([sys.executable,"-c","import time;time.sleep(45)"],
                      stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                      start_new_session=True)
        self.children.append(self.sentinel)
        deadline=time.monotonic()+5
        while not ready.exists() and time.monotonic()<deadline: time.sleep(.02)
        self.assertTrue(ready.exists())
        def supervise():
            try:
                runtime.collect_output(self.child,"fixture",dict(self.record),timeout=20)
                self.errors.append("unexpected normal completion")
            except runtime.TaskCancelled:
                runtime.save(dict(self.record,status="cancelled",finished_at=time.time()))
            except BaseException as e:
                self.errors.append(type(e).__name__)
        self.thread=threading.Thread(target=supervise,daemon=True)
        self.thread.start()

    def exercise_real_stop(self,ignore_term,expected_signal):
        self.start_owned(ignore_term)
        # Fixture readiness is not a provider/account attestation. Exercise the
        # real A2 exact-request gate, with dispatch mocked solely to avoid inference.
        with patch.object(self.backend,"readiness",return_value={"eligible":True}), patch.object(jobs,"agent_submit",return_value={"fixture":True}) as dispatch:
            self.assertEqual(self.backend.submit("codex","fixture","fixture","synthetic","high",None),{"fixture":True})
            self.execution_allowed=False
            with self.assertRaises(PermissionError):
                self.backend.submit("codex","fixture","fixture","synthetic","high",None)
            dispatch.assert_called_once()
        # No execution admission is required or invoked on the stop path.
        with patch.object(self.backend,"admission",side_effect=AssertionError("execute authority consulted")):
            self.assertEqual(self.request(),{"state":"cancel_requested","confirmed":False})
            self.thread.join(timeout=15)
            self.assertFalse(self.thread.is_alive())
            self.assertEqual(self.errors,[])
            self.assertEqual(self.child.returncode,-expected_signal)
            self.assertIsNone(self.sentinel.poll())
            self.assertEqual(self.confirm(),{"state":"outcome_unknown","confirmed":False})
            self.proof=True
            self.assertEqual(self.confirm(),{"state":"canceled","confirmed":True})
            self.assertIsNone(self.sentinel.poll())
            self.assertEqual(self.request()["state"],"terminal_unverified")

    def test_revoked_execution_real_term_sentinel_alive(self):
        self.exercise_real_stop(False,signal.SIGTERM)

    def test_revoked_execution_real_kill_escalation_sentinel_alive(self):
        self.exercise_real_stop(True,signal.SIGKILL)

    def test_no_stop_authority_no_marker(self):
        self.stop_allowed=False
        with self.assertRaises(PermissionError): self.request()
        self.assertFalse(runtime.cancellation_requested(self.bound.task_id))
        with self.assertRaises(PermissionError): self.confirm()

    def test_stale_fence_and_wrong_task_no_marker(self):
        with self.assertRaises(PermissionError):
            self.bridge.request_stop(self.bound.run_id,uuid.uuid4().hex)
        other=uid()
        with self.adapter.tx() as db:
            db.execute("UPDATE turns SET task=? WHERE id=?",(other,self.bound.turn_id))
        with self.assertRaises(PermissionError): self.request()
        self.assertFalse(runtime.cancellation_requested(self.bound.task_id))
        self.assertFalse(runtime.cancellation_requested(other))

    def test_exact_bound_turn_never_cancels_newer_turn(self):
        other=uid()
        with self.adapter.tx() as db:
            db.execute("INSERT INTO turns(id,session,idem,digest,status,task) VALUES(?,?,?,?,?,?)",
                       (uid(),self.sid,"newer","fixture","running",other))
        runtime.save(dict(self.record,task_id=other))
        self.assertEqual(self.request()["state"],"cancel_requested")
        self.assertTrue(runtime.cancellation_requested(self.bound.task_id))
        self.assertFalse(runtime.cancellation_requested(other))

    def test_supervisor_identity_mismatch_no_marker(self):
        runtime.save(dict(self.record,scope="public"))
        with self.assertRaises(PermissionError): self.request()
        self.assertFalse(runtime.cancellation_requested(self.bound.task_id))

    def test_terminal_without_process_proof_is_not_confirmed(self):
        runtime.save(dict(self.record,status="cancelled"))
        self.assertEqual(self.confirm()["state"],"outcome_unknown")

    def test_cancel_failure_unknown(self):
        with patch.object(self.backend,"cancel",side_effect=OSError("fixture")):
            self.assertEqual(self.request(),{"state":"outcome_unknown","confirmed":False})
        self.assertFalse(runtime.cancellation_requested(self.bound.task_id))


if __name__=="__main__": unittest.main()
