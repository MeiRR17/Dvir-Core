"""A2/A8/A6 bounded fixture composition.

A8 owns run identity and state; A6 owns the global lease; A2 owns turns.
This module accepts only a fixture backend and never registers remote tools
or dispatches a real model. Live policy/worker commissioning is separate.
"""
import json
import time
from workflows.contract import digest
from workflows.ledger import event
from workflows.library import fixture
from gateway.a2_runtime_adapter import TERMINAL, digest as request_digest
from dashboard.resource_intelligence import route

class FixtureBinding:
    def __init__(self, ledger, adapter, router, authorize, stop_authorize):
        if adapter.capabilities().get("fixture") is not True:
            raise PermissionError("native binding not commissioned")
        self.ledger,self.adapter,self.router=ledger,adapter,router
        self.authorize,self.stop_authorize=authorize,stop_authorize
        with ledger.tx() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS a2_fixture_bindings(
                run TEXT PRIMARY KEY REFERENCES runs(id), node TEXT NOT NULL,
                attempt INTEGER NOT NULL, token TEXT NOT NULL, session TEXT UNIQUE NOT NULL,
                lease TEXT UNIQUE NOT NULL, worker TEXT NOT NULL, cursor INTEGER NOT NULL DEFAULT 0,
                released INTEGER NOT NULL DEFAULT 0)""")

    def _scope(self, db, principal, project, run, token, operation, *, stop=False, exact=None):
        row=self.ledger.scoped(db,run,principal,project)
        if (principal,project)!=("fixture-owner","fixture") or row["definition_digest"]!=digest(fixture()):
            raise PermissionError("fixture scope only")
        if row["token"]!=token or row["state"] not in ("running","cancel_requested","pause_requested"):
            raise PermissionError("invalid or stale run fence")
        policy=self.stop_authorize if stop else self.authorize
        # Trusted local fixture callback, not an authenticated remote principal.
        target={"run_id":run,"definition_digest":row["definition_digest"],
                "request_digest":row["request_digest"],"token":token,**(exact or {})}
        if policy(principal,project,operation,target) is not True:
            raise PermissionError("denied")
        return row

    def bind(self, principal, project, run, token, node, attempt, registry, usage):
        with self.ledger.tx() as db:
            row=self._scope(db,principal,project,run,token,"bind",exact={"node_id":node,"attempt":attempt})
            if row["state"]!="running" or time.time()>=row["deadline"]:
                raise PermissionError("run not eligible")
            n=db.execute("SELECT * FROM nodes WHERE run_id=? AND id=?",(run,node)).fetchone()
            if not n or n["state"]!="running" or type(attempt) is not int or attempt<1 or n["attempts"]!=attempt:
                raise PermissionError("node attempt not owned")
            spec=next((x for x in fixture()["nodes"] if x["id"]==node),None)
            if spec is None or any(db.execute("SELECT state FROM nodes WHERE run_id=? AND id=?",(run,dep)).fetchone()[0]!="succeeded" for dep in spec["depends_on"]):
                raise PermissionError("dependencies incomplete")
            old=db.execute("SELECT * FROM a2_fixture_bindings WHERE run=?",(run,)).fetchone()
            if old:
                if (old["node"],old["attempt"],old["token"])!=(node,attempt,token) or old["released"]:
                    raise PermissionError("binding conflict")
                return dict(old)
            # Route only the named provider. Never let resource routing substitute.
            candidates={**registry,"providers":[p for p in registry.get("providers",[]) if p.get("id")=="codex"]}
            task={"id":run,"project":project,"capability":"coding","data_class":"synthetic","extra_spend_usd":0}
            decision=self.router.reserve(task,candidates,usage)
            if decision.get("status")!="reserved":
                raise PermissionError("resource reservation denied")
            # Crash between stores is fail-closed: A6 retains lease, duplicate task blocked.
            # No automatic release/retry of an unknown external outcome.
            sid=self.adapter.create_session("codex")
            db.execute("INSERT INTO a2_fixture_bindings(run,node,attempt,token,session,lease,worker) VALUES(?,?,?,?,?,?,?)",
                       (run,node,attempt,token,sid,decision["lease"],decision["worker"]))
            event(db,run,"agent_bound",{"node_id":node,"attempt":attempt,"session_id":sid,"worker":decision["worker"]})
            return dict(db.execute("SELECT * FROM a2_fixture_bindings WHERE run=?",(run,)).fetchone())

    def _binding(self,db,principal,project,run,token,operation,*,stop=False,exact=None):
        b=db.execute("SELECT * FROM a2_fixture_bindings WHERE run=?",(run,)).fetchone()
        if not b:
            raise PermissionError("no active binding")
        row=self._scope(db,principal,project,run,token,operation,stop=stop,
                        exact={"node_id":b["node"],"attempt":b["attempt"],
                               "session_id":b["session"],**(exact or {})})
        if not b or b["token"]!=token or b["released"]:
            raise PermissionError("no active binding")
        if not stop:
            n=db.execute("SELECT state,attempts FROM nodes WHERE run_id=? AND id=?",(run,b["node"])).fetchone()
            if n is None or n["state"]!="running" or n["attempts"]!=b["attempt"]:
                raise PermissionError("node attempt changed")
        return row,b

    def _observe(self,db,b):
        state=self.adapter.reconcile(b["session"])
        page=self.adapter.events(b["session"],b["cursor"])
        for e in page["events"]:
            event(db,b["run"],"agent_state",{"node_id":b["node"],"attempt":b["attempt"],
                 "session_id":b["session"],"agent_seq":e["seq"],"state":e["state"]})
        db.execute("UPDATE a2_fixture_bindings SET cursor=? WHERE run=?",(page["next_cursor"],b["run"]))
        return state

    def turn(self,principal,project,run,token,prompt,idem,registry,usage,*,resume=False):
        with self.ledger.tx() as db:
            row,b=self._binding(db,principal,project,run,token,"turn",exact={"turn_digest":request_digest(prompt,idem,resume),"idempotency_key":idem,"resume":resume})
            if row["state"]!="running" or time.time()>=row["deadline"]:
                raise PermissionError("run not eligible")
            # Fresh route evidence must still match the worker/provider chosen
            # by the durable A6 reservation. No silent rerouting.
            candidates={**registry,"workers":[w for w in registry.get("workers",[]) if w.get("id")==b["worker"]],
                        "providers":[p for p in registry.get("providers",[]) if p.get("id")=="codex"]}
            task={"id":run,"project":project,"capability":"coding","data_class":"synthetic","extra_spend_usd":0}
            decision=route(task,candidates,usage)
            if decision.get("status")!="eligible":
                raise PermissionError("resource evidence no longer eligible")
            if not self.router.db.execute("SELECT 1 FROM leases WHERE task=? AND lease=? AND state='reserved' AND provider='codex'",(run,b["lease"])).fetchone():
                raise PermissionError("reservation not active")
            t=self.adapter.start_turn(b["session"],prompt,"bounded synthetic qualification",idem,resume=resume)
            self._observe(db,b)
            return t

    def observe(self,principal,project,run,token):
        with self.ledger.tx() as db:
            _,b=self._binding(db,principal,project,run,token,"observe",stop=True)
            return self._observe(db,b)

    def cancel(self,principal,project,run,token):
        # Separate stop authority: revoking effect grant must not strand the worker.
        with self.ledger.tx() as db:
            _,b=self._binding(db,principal,project,run,token,"cancel",stop=True)
            result=self.adapter.cancel(b["session"])
            self._observe(db,b)
            return result

    def release(self,principal,project,run,token):
        with self.ledger.tx() as db:
            _,b=self._binding(db,principal,project,run,token,"release",stop=True)
            t=self._observe(db,b)["turn"]
            if not t or t["status"] not in TERMINAL:
                return False
            if not self.router.release(b["lease"],confirmed_terminal=True):
                return False
            db.execute("UPDATE a2_fixture_bindings SET released=1 WHERE run=?",(run,))
            event(db,run,"agent_lease_released",{"node_id":b["node"],"attempt":b["attempt"]})
            return True
