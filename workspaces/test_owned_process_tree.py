"""Actual synthetic POSIX trees; no provider, private data or service changes."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from unittest.mock import patch
from owned_process_tree import OwnedProcessGroup, TerminalVerifier, Unconfirmed

LEAF = """import pathlib,signal,sys,time
signal.signal(signal.SIGTERM,signal.SIG_IGN)
ready,stop=map(pathlib.Path,sys.argv[1:])
ready.write_text(str(__import__('os').getpid()))
end=time.monotonic()+8
while not stop.exists() and time.monotonic()<end: time.sleep(.02)
"""
MIDDLE = """import pathlib,signal,subprocess,sys,time
signal.signal(signal.SIGTERM,signal.SIG_IGN)
root=pathlib.Path(sys.argv[1])
p=subprocess.Popen([sys.executable,'-c',sys.argv[2],str(root/'leaf'),str(root/'stop')])
(root/'middle').write_text(str(__import__('os').getpid()))
end=time.monotonic()+8
while not (root/'stop').exists() and time.monotonic()<end: time.sleep(.02)
p.wait(timeout=9)
"""
PARENT = """import pathlib,subprocess,sys,time
root=pathlib.Path(sys.argv[1])
subprocess.Popen([sys.executable,'-c',sys.argv[2],str(root),sys.argv[3]],start_new_session=sys.argv[4]=='escape')
if sys.argv[4]=='natural':
    end=time.monotonic()+3
    while not (root/'leaf').exists() and time.monotonic()<end: time.sleep(.02)
else:
    time.sleep(12)
"""

def alive(pid):
    p=subprocess.run(["/bin/ps","-p",str(pid),"-o","stat="],capture_output=True,text=True,timeout=3)
    return p.returncode==0 and bool(p.stdout.strip()) and not p.stdout.strip().startswith("Z")


class TreeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.parent=None
        self.sentinel=None
        self.group=None

    def tearDown(self):
        (self.root/"stop").touch()
        if self.group is not None and self.group.group_exit is None:
            try:self.group.stop(grace=.1)
            except Unconfirmed:pass
        for p in (self.parent,self.sentinel):
            if p is not None:
                if p.poll() is None:p.kill()
                p.wait(timeout=5)
        # Escaped fixture is bounded and cooperatively exits via stop file.
        deadline=time.monotonic()+3
        for name in ("middle","leaf"):
            f=self.root/name
            if f.exists():
                pid=int(f.read_text())
                while alive(pid) and time.monotonic()<deadline:time.sleep(.03)
                self.assertFalse(alive(pid),"fixture descendant still active")
        self.tmp.cleanup()

    def launch(self,mode="normal"):
        self.parent=subprocess.Popen([sys.executable,"-c",PARENT,str(self.root),MIDDLE,LEAF,mode],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        self.group=OwnedProcessGroup(self.parent)
        self.sentinel=subprocess.Popen([sys.executable,"-c","import time;time.sleep(12)"],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        deadline=time.monotonic()+4
        while not all((self.root/n).exists() and (self.root/n).stat().st_size for n in ("middle","leaf")) and time.monotonic()<deadline:
            time.sleep(.02)
        self.pids=[int((self.root/n).read_text()) for n in ("middle","leaf")]
        self.assertTrue(all(alive(p) for p in self.pids))

    def binding(self):
        return {"run":str(uuid.uuid4()),"fence":uuid.uuid4().hex,"engine":uuid.uuid4().hex,
                "task":str(uuid.uuid4()),"lease":uuid.uuid4().hex,"worker":"fixture-worker","provider":"fixture"}

    def test_real_child_and_grandchild_after_leader_term(self):
        self.launch()
        result=self.group.stop(grace=.2)
        self.assertTrue(result.escalated)
        self.assertEqual(result.returncode,-signal.SIGTERM)
        self.assertTrue(all(not alive(p) for p in self.pids))
        self.assertIsNone(self.sentinel.poll())
        self.assertIs(self.group.stop(),result)

    def test_natural_leader_exit_still_stops_descendants(self):
        self.launch("natural")
        deadline=time.monotonic()+3
        while not self.group.leader_exited() and time.monotonic()<deadline:time.sleep(.02)
        self.assertTrue(self.group.leader_exited())
        self.assertTrue(all(alive(p) for p in self.pids))
        result=self.group.stop(grace=.2)
        self.assertEqual(result.returncode,0)
        self.assertTrue(result.escalated)
        self.assertTrue(all(not alive(p) for p in self.pids))
        self.assertIsNone(self.sentinel.poll())

    def test_exited_leader_never_requires_live_lookup(self):
        self.launch("natural")
        deadline=time.monotonic()+3
        while not self.group.leader_exited() and time.monotonic()<deadline:time.sleep(.02)
        self.assertTrue(self.group.leader_exited())
        self.assertTrue(all(alive(p) for p in self.pids))
        # On either OS force Darwin's live-lookup behavior after actual exit.
        # waitid, ps, signals and wait remain real OS operations.
        with patch("owned_process_tree.os.getpgid",side_effect=ProcessLookupError("exited")), \
             patch("owned_process_tree.os.getsid",side_effect=ProcessLookupError("exited")):
            result=self.group.stop(grace=.2)
        self.assertEqual(result.returncode,0)
        self.assertTrue(result.escalated)
        self.assertTrue(all(not alive(p) for p in self.pids))
        self.assertIsNone(self.sentinel.poll())

    def test_lost_child_handle_never_signals_or_releases(self):
        self.launch("natural")
        self.assertEqual(self.parent.wait(timeout=5),0)
        b=self.binding()
        with patch("owned_process_tree.os.killpg") as signal_group:
            with self.assertRaises(Unconfirmed):self.group.stop(grace=.2)
            signal_group.assert_not_called()
        self.assertFalse(TerminalVerifier(b,self.group,lambda _:True)({**b,"terminal_state":"canceled"}))
        self.assertTrue(all(alive(p) for p in self.pids))
        self.assertIsNone(self.sentinel.poll())

    def test_foreign_group_rejected_before_signal(self):
        p=subprocess.Popen([sys.executable,"-c","import time;time.sleep(5)"])
        try:
            with patch("owned_process_tree.os.killpg") as signal_group:
                with self.assertRaises(Unconfirmed):OwnedProcessGroup(p)
                signal_group.assert_not_called()
        finally:
            p.kill();p.wait(timeout=5)

    def test_escape_is_not_containment_proof(self):
        self.launch("escape")
        b=self.binding()
        self.group.stop(grace=.2)
        self.assertTrue(all(alive(p) for p in self.pids))
        self.assertFalse(TerminalVerifier(b,self.group,lambda _:False)({**b,"terminal_state":"canceled"}))
        self.assertIsNone(self.sentinel.poll())

    def test_terminal_exact_binding_and_unknown(self):
        self.launch()
        b=self.binding(); row={**b,"terminal_state":"canceled"}
        # Only the fixed nonescaping synthetic fixture is attested here.
        verifier=TerminalVerifier(b,self.group,lambda actual:actual==b)
        self.assertFalse(verifier(row))
        self.group.stop(grace=.2)
        self.assertTrue(verifier(row))
        for key in b:
            self.assertFalse(verifier({**row,key:"other"}))
        for state in ("outcome_unknown","running","cancel_requested"):
            self.assertFalse(verifier({**row,"terminal_state":state}))
        self.assertFalse(TerminalVerifier(b,self.group,lambda _:None)(row))
        def offline(_):raise OSError("unavailable")
        self.assertFalse(TerminalVerifier(b,self.group,offline)(row))
        with self.assertRaises(Unconfirmed):OwnedProcessGroup(self.parent)

    def test_actual_a6_canonical_lease_retained_until_process_proof(self):
        from dashboard.resource_final_admission import CanonicalAdmission
        from dashboard.resource_intelligence import VERSION
        from workflows.ledger import Ledger
        from workflows.library import fixture
        from workflows.contract import digest
        from integrations.mcp.pilot_backend import SCHEMA

        with tempfile.TemporaryDirectory() as tmp:
            ledger=Ledger(tmp)
            worker={"id":"w","authorized":True,"available":True,"observed_at":time.time(),
                "capabilities":["fixture"],"data_classes":["synthetic"],"disk_free_bytes":100*1024**3,
                "memory_free_percent":90,"cpu_busy_percent":10}
            gate=CanonicalAdmission(ledger.path,lambda:{"schema_version":VERSION,"workers":[worker],
                "providers":[],"approvals":[]},lambda:{"schema_version":"usage.v1","observations":[]},
                lambda op,ctx:True)
            run=ledger.submit("fixture-owner","fixture",uuid.uuid4().hex,"Synthetic",fixture(),integrated=True)
            fence,engine=uuid.uuid4().hex,uuid.uuid4().hex
            with ledger.tx() as db:
                db.execute(SCHEMA)
                row=db.execute("SELECT * FROM runs WHERE id=?",(run,)).fetchone()
                db.execute("INSERT INTO mcp_pilot_grants VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0)",
                    (row["request_key"],"0"*64,row["principal"],row["project"],fixture()["id"],fixture()["version"],
                     row["definition_digest"],digest({"goal":row["goal"]}),row["request_digest"],row["goal"],row["definition"],time.time()+600))
                db.execute("UPDATE runs SET state='running',token=?,engine_ref=? WHERE id=?",(fence,engine,run))
                gate.reserve_fixture_in_transaction(db,run,fence,engine,"w")
                b=dict(db.execute("SELECT * FROM resource_run_bindings WHERE run=?",(run,)).fetchone())
            self.launch()
            expected={k:b[k] for k in ("run","fence","engine","task","lease","worker","provider")}
            verifier=TerminalVerifier(expected,self.group,lambda exact:exact==expected)
            with ledger.tx() as db:
                # Intentionally adversarial terminal record before actual exit.
                db.execute("UPDATE runs SET state='canceled' WHERE id=?",(run,))
                self.assertFalse(gate.settle_fixture_in_transaction(db,run,fence,engine,verifier))
            self.assertEqual(len(gate.active()),1)
            self.group.stop(grace=.2)
            with ledger.tx() as db:
                self.assertFalse(gate.settle_fixture_in_transaction(db,run,fence,engine,
                    TerminalVerifier(expected,self.group,lambda _:False)))
            self.assertEqual(len(gate.active()),1)
            with ledger.tx() as db:
                self.assertTrue(gate.settle_fixture_in_transaction(db,run,fence,engine,verifier))
            self.assertEqual(gate.active(),[])
            self.assertIsNone(self.sentinel.poll())

    def test_native_requires_exact_independent_containment(self):
        self.launch()
        self.group.stop(grace=.2)
        b={k:str(uuid.uuid4()) for k in ("run_id","device_id","session_id","turn_id","native_task")}
        b.update(fence=uuid.uuid4().hex,project="fixture",worker="fixture-worker",lease=uuid.uuid4().hex,provider="codex")
        row={**b,"terminal_state":"cancelled","turn":b["turn_id"]}
        self.assertFalse(TerminalVerifier(b,self.group,lambda _:False,native=True)(row))
        # Contract-only positive, no native containment assertion.
        v=TerminalVerifier(b,self.group,lambda actual:actual==b,native=True)
        self.assertTrue(v(row))
        for key in (*b,"turn"):
            self.assertFalse(v({**row,key:"other"}))


if __name__=="__main__":unittest.main()
