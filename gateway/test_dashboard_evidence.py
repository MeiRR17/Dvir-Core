import http.client
import http.server
import tempfile
import threading
from contextlib import closing
from urllib.parse import urlencode
from unittest import mock
import unittest
from pathlib import Path

import dashboard
import plans
from dashboard import evidence_snapshot
from evidence_screenshots import archive_png
from test_evidence_screenshots import PNG
from evidence_store import EvidenceStore


class DashboardEvidenceTests(unittest.TestCase):
    def test_absent_ledger_is_not_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "evidence.sqlite"
            self.assertEqual(evidence_snapshot(path)["state"], "not_initialized")
            self.assertFalse(path.exists())

    def test_metadata_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "evidence.sqlite"
            store = EvidenceStore(path)
            record = dict(run_id="r", step_id="s", evidence_id="e",
                          observed_at_utc="2026-12-11T00:00:00Z",
                          source="controller", claim="private output",
                          status="verified", acceptance_criterion="policy_tests",
                          artifact=dict(path="private/file.txt", byte_length=1,
                                        sha256="a"*64, media_type="text/plain"))
            store.append(record)
            result = evidence_snapshot(path)
            self.assertEqual(result["state"], "available")
            row = result["records"][0]
            self.assertEqual(row["status"], "verified")
            self.assertTrue(row["artifact_registered"])
            self.assertNotIn("claim", row)
            self.assertNotIn("artifact", row)
            self.assertNotIn("private", str(result))

    def test_plan_link_resolution_and_legacy_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "evidence.sqlite"
            store = EvidenceStore(db)
            with mock.patch.object(dashboard.r, "ROOT", root):
                plan = plans.plan_create({"goal":"Synthetic plan", "steps":[
                    {"id":"step-a", "action":"Test", "dependencies":[],
                     "acceptance_tests":["test"], "expected_files":[],
                     "rollback":"None"}]}, "fixture-planner", "Dvir-Core")
            base = dict(run_id="r", step_id="step-a", evidence_id="matched",
                        observed_at_utc="2026-12-11T00:00:00Z",
                        source="controller", claim="synthetic", status="verified",
                        acceptance_criterion="test")
            linked = dict(base, project="Dvir-Core", plan_id=plan["plan_id"])
            for record in (linked, dict(linked, evidence_id="wrong-project", project="Other"),
                           dict(linked, evidence_id="wrong-step", step_id="missing"),
                           dict(linked, evidence_id="missing-plan",
                                plan_id="12345678-1234-4321-abcd-123456789abc"),
                           dict(base, evidence_id="legacy")):
                store.append(record)
            result = evidence_snapshot(db)
            self.assertEqual(result["state"], "available")
            rows = {row["evidence_id"]:row for row in result["records"]}
            self.assertEqual(rows["matched"]["link_state"], "matched")
            self.assertEqual(rows["matched"]["project"], "Dvir-Core")
            self.assertEqual(rows["matched"]["plan_id"], plan["plan_id"])
            for key in ("wrong-project","wrong-step","missing-plan"):
                self.assertEqual(rows[key]["link_state"], "unresolved")
            self.assertEqual(rows["legacy"]["link_state"], "unlinked")
            self.assertIsNone(rows["legacy"]["plan_id"])
            self.assertNotIn("Synthetic plan", str(result))
            progress = dashboard.plan_progress_snapshot(root/"plans", result)
            self.assertEqual(len(progress), 1)
            self.assertEqual(progress[0]["done"], 0)
            self.assertEqual(progress[0]["step_details"], [
                {"id":"step-a","status":"pending","assignment":None,"recent_evidence":1,"recent_screenshots":0,"workspace":{"state":"not_prepared"},"coordination":{"declared_paths":0,"conflicts":[]}}])
            self.assertNotIn("Synthetic plan", str(progress))
            unavailable = dashboard.plan_progress_snapshot(
                root/"plans", {"state":"unavailable","records":[]})
            self.assertIsNone(unavailable[0]["step_details"][0]["recent_evidence"])
            self.assertIsNone(unavailable[0]["step_details"][0]["recent_screenshots"])

    def test_project_progress_aggregation_and_unknowns(self):
        inventory = [{"name":"A","gateway_access":"read_only_audit"},
                     {"name":"B","gateway_access":"not_granted"}]
        steps = [{"id":"a","status":"done","recent_evidence":2,"recent_screenshots":1},
                 {"id":"b","status":"running","recent_evidence":1,"recent_screenshots":0},
                 {"id":"c","status":"failed","recent_evidence":0,"recent_screenshots":0},
                 {"id":"d","status":"pending","recent_evidence":0,"recent_screenshots":0}]
        plans_data = [{"project":"A","status":"blocked","step_details":steps},
                      {"project":"C","status":"draft","step_details":[steps[-1]]}]
        rows = {r["project"]:r for r in dashboard.project_progress_snapshot(
            inventory, plans_data, "available")}
        self.assertEqual(rows["A"]["completion_percent"], 25.0)
        self.assertEqual(rows["A"]["blocked_plans"], 1)
        self.assertEqual([rows["A"][k] for k in ("done","running","failed","pending")], [1,1,1,1])
        self.assertEqual(rows["A"]["recent_evidence"], 3)
        self.assertEqual(rows["A"]["recent_screenshots"], 1)
        self.assertIsNone(rows["B"]["completion_percent"])
        self.assertEqual(rows["C"]["gateway_access"], "not_in_inventory")
        missing = dashboard.project_progress_snapshot(inventory, plans_data, "unavailable")
        self.assertTrue(all(r["recent_evidence"] is None and r["recent_screenshots"] is None
                            for r in missing))

    def test_activity_timeline_orders_and_preserves_attribution(self):
        plan = {"project":"Dvir-Core","plan_id":"plan-a","created_at":1,
                "review":{"at":2,"decision":"accepted","findings":"private review"},
                "approved_at":3,"steps":{"step-a":{"status":"done","claimed_at":4,
                "finished_at":5,"evidence":{"test":"private result"}}}}
        events = dashboard.plan_timeline(plan)
        self.assertEqual([e["kind"] for e in events],
                         ["plan_created","plan_reviewed","plan_approved","step_claimed","step_finished"])
        base = {"project":"Dvir-Core","plan_id":"plan-a","step_id":"step-a",
                "observed_at_utc":"1970-01-01T00:00:05.500000Z","status":"verified",
                "run_id":"run","evidence_id":"matched","screenshot_registered":True,
                "link_state":"matched"}
        evidence = {"records":[base,dict(base,evidence_id="wrong",link_state="unresolved",
                                         observed_at_utc="1970-01-01T00:00:06Z")]}
        tasks = [{"task_id":"task-a","provider":"codex","status":"failed",
                  "started_at":4.5,"finished_at":7,"project":"Dvir-Core"}]
        timeline = dashboard.activity_timeline([{"timeline":events}], evidence, tasks)
        self.assertEqual(timeline[0]["kind"], "agent_finished")
        self.assertIsNone(timeline[0]["project"])
        self.assertEqual(timeline[1]["evidence_id"], "wrong")
        self.assertIsNone(timeline[1]["project"])
        self.assertEqual(timeline[2]["evidence_id"], "matched")
        self.assertEqual(timeline[2]["project"], "Dvir-Core")
        self.assertEqual(timeline[3]["kind"], "step_finished")
        self.assertNotIn("private", str(timeline))
        self.assertEqual(len(dashboard.activity_timeline([{"timeline":events*50}],
                         {"records":[]}, [])), 200)

    def test_next_actions_require_plan_gate_and_dependencies(self):
        plan = {"status":"approved","plan":{"steps":[
            {"id":"done","dependencies":[]},{"id":"running","dependencies":[]},
            {"id":"failed","dependencies":[]},{"id":"ready","dependencies":["done"]},
            {"id":"wait","dependencies":["running"]},{"id":"blocked","dependencies":["failed"]}]},
            "steps":{sid:{"status":status} for sid,status in
                     (("done","done"),("running","running"),("failed","failed"),
                      ("ready","pending"),("wait","pending"),("blocked","pending"))}}
        def actions():
            return {a["step_id"]:a for a in dashboard.plan_next_actions(plan)}
        rows=actions()
        self.assertNotIn("done", rows)
        self.assertEqual(rows["ready"]["reason"], "ready")
        self.assertEqual(rows["wait"]["reason"], "waiting_dependencies")
        self.assertEqual(rows["wait"]["unmet_dependencies"], ["running"])
        self.assertEqual(rows["blocked"]["reason"], "dependency_failed")
        self.assertEqual(rows["blocked"]["failed_dependencies"], ["failed"])
        self.assertEqual(rows["failed"]["reason"], "step_failed")
        self.assertEqual(rows["running"]["reason"], "running")
        for state, reason in (("draft","review_required"),("changes_required","revision_required"),
                              ("reviewed","approval_required"),("blocked","plan_blocked"),
                              ("completed","plan_completed"),("invalid","unknown_plan_state")):
            plan["status"]=state
            self.assertEqual(actions()["ready"]["reason"], reason)
            self.assertNotIn("ready", [a["reason"] for a in actions().values()])

    def test_project_continuity_preserves_running_work_and_gates(self):
        overview=[{"project":p} for p in ("A","B","C","D","E")]
        def plan(project, pid, state, actions):
            return {"project":project,"id":pid,"status":state,
                    "next_actions":[{"step_id":sid,"reason":reason} for sid,reason in actions]}
        data=[plan("A","z","executing",[("active","running")]),
              plan("A","a","approved",[("first","ready"),("second","ready")]),
              plan("B","b","reviewed",[("pending","approval_required")]),
              plan("C","c","completed",[]),
              plan("E","e","blocked",[])]
        def rows():
            return {r["project"]:r for r in dashboard.project_continuity_snapshot(overview,data)}
        result=rows()
        self.assertEqual((result["A"]["plan_id"],result["A"]["step_id"]),("z","active"))
        self.assertEqual((result["A"]["running"],result["A"]["ready"]),(1,2))
        self.assertEqual(result["B"]["state"],"approval_required")
        self.assertEqual(result["B"]["blocked"],1)
        self.assertEqual(result["C"]["state"],"completed_visible_plans")
        self.assertEqual(result["D"]["state"],"no_visible_plan")
        self.assertEqual(result["E"]["state"],"no_visible_action")
        self.assertTrue(all(r["execution_authorized"] is False for r in result.values()))
        data[0]["next_actions"]=[]
        self.assertEqual(rows()["A"]["step_id"],"first")
        self.assertIsNone(rows()["D"]["plan_id"])
        data.reverse()
        self.assertEqual(rows()["A"]["step_id"],"first")

    def test_resume_context_is_scoped_bounded_and_never_authorizes(self):
        targets=[{"project":"A","state":"ready","plan_id":"p","step_id":"s",
                  "ready":1,"running":0,"blocked":0},
                 {"project":"B","state":"no_visible_plan","plan_id":None,"step_id":None,
                  "ready":0,"running":0,"blocked":0}]
        plan={"project":"A","id":"p","status":"approved",
              "resume_metadata":{"plan_hash":"a"*64,"acceptance_test_counts":{"s":2}},
              "goal":"PRIVATE PLAN TEXT",
              "next_actions":[{"step_id":"s","status":"pending","reason":"ready",
                               "unmet_dependencies":[],"failed_dependencies":[]}]}
        record={"project":"A","plan_id":"p","step_id":"s","link_state":"matched",
                "run_id":"r","evidence_id":"e","observed_at_utc":"2026-12-11T00:00:00Z",
                "status":"verified","commit_sha":None,"screenshot_registered":False,
                "claim":"PRIVATE CLAIM"}
        evidence={"state":"available","records":[dict(record,evidence_id=str(i)) for i in range(12)]+[
            dict(record,project="B"),dict(record,plan_id="wrong"),
            dict(record,step_id="wrong"),dict(record,link_state="unresolved")]}
        result=dashboard.project_resume_contexts(targets,[plan],evidence)
        a,b=result
        self.assertEqual(a["acceptance_test_count"],2)
        self.assertEqual(a["plan_hash"],"a"*64)
        self.assertEqual(a["matching_recent_evidence"],12)
        self.assertTrue(a["references_truncated"])
        self.assertEqual([e["evidence_id"] for e in a["evidence_references"]],
                         [str(i) for i in range(10)])
        self.assertNotIn("PRIVATE",str(result))
        self.assertTrue(all(c["execution_authorized"] is False and
                            c["requires_fresh_plan_and_permission_check"] is True for c in result))
        self.assertIsNone(b["plan_id"])
        self.assertEqual(b["evidence_references"],[])
        missing=dashboard.project_resume_contexts(targets,[plan],{"state":"unavailable","records":[]})
        self.assertIsNone(missing[0]["matching_recent_evidence"])
        self.assertEqual(missing[0]["evidence_references"],[])

    def test_handoff_registry_persistence_and_exact_context_gate(self):
        import handoff_registry as registry
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            context={"project":"A","plan_id":"plan","plan_hash":"a"*64,
                     "step_id":"step","state":"ready","evidence_state":"available",
                     "execution_authorized":False,"requires_fresh_plan_and_permission_check":True}
            self.assertEqual(registry.history(root)["state"],"not_initialized")
            self.assertFalse((root/"handoffs.sqlite").exists())
            with self.assertRaises(ValueError):
                registry.register(root,dict(context,state="running"),[context])
            self.assertFalse((root/"handoffs.sqlite").exists())
            one=registry.register(root,context,[context])
            two=registry.register(root,context,[context])
            self.assertNotEqual(one["handoff_id"],two["handoff_id"])
            self.assertFalse(one["delivery_verified"])
            self.assertFalse(one["execution_authorized"])
            self.assertEqual(one["state"],"draft_registered")
            self.assertEqual(registry.history(root)["records"],[two,one])
            self.assertEqual((root/"handoffs.sqlite").stat().st_mode&0o777,0o600)
            for bad in (dict(context,execution_authorized=True),
                        dict(context,step_id=None),dict(context,evidence_state="unavailable")):
                with self.assertRaises(ValueError):
                    registry.register(root,bad,[bad])
            self.assertEqual(len(registry.history(root)["records"]),2)

    def test_handoff_registry_rejects_symlink_and_capacity(self):
        import handoff_registry as registry
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            context={"project":"A","plan_id":"plan","plan_hash":"a"*64,
                     "step_id":"step","evidence_state":"available",
                     "execution_authorized":False,"requires_fresh_plan_and_permission_check":True}
            target=root/"unrelated"
            target.write_text("unchanged")
            link=root/"handoffs.sqlite"
            link.symlink_to(target)
            self.assertEqual(registry.history(root)["state"],"unavailable")
            with self.assertRaises(ValueError):
                registry.register(root,context,[context])
            self.assertEqual(target.read_text(),"unchanged")
            link.unlink()
            with mock.patch.object(registry,"MAX_RECORDS",1):
                registry.register(root,context,[context])
                with self.assertRaises(ValueError):
                    registry.register(root,context,[context])
            self.assertEqual(len(registry.history(root)["records"]),1)

    def test_handoff_lifecycle_order_and_evidence_gate(self):
        import handoff_registry as registry
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            context={"project":"A","plan_id":"plan","plan_hash":"a"*64,
                     "step_id":"step","state":"ready","evidence_state":"available",
                     "execution_authorized":False,"requires_fresh_plan_and_permission_check":True}
            draft=registry.register(root,context,[context])
            pid=draft["handoff_id"]
            with self.assertRaises(ValueError):
                registry.advance(root,pid,"draft_registered","execution_reported")
            state="draft_registered"
            for next_state in ("delivery_reported","receipt_reported","execution_reported","results_reported"):
                event=registry.advance(root,pid,state,next_state)
                self.assertEqual(event["source"],"manual_owner_report")
                self.assertFalse(event["attribution_verified"])
                self.assertFalse(event["execution_authorized"])
                with self.assertRaises(ValueError):
                    registry.advance(root,pid,state,next_state)
                state=next_state
            plan={"project":"A","id":"plan","resume_metadata":{"plan_hash":"a"*64},
                  "step_details":[{"id":"step","status":"pending"}]}
            record={"project":"A","plan_id":"plan","step_id":"step","link_state":"matched",
                    "status":"verified","run_id":"r","evidence_id":"e","commit_sha":None}
            snap={"plans":[plan],"evidence":{"state":"available","records":[record]}}
            with self.assertRaises(ValueError):
                registry.advance(root,pid,state,"evidence_review_recorded",snap)
            plan["step_details"][0]["status"]="done"
            snap["evidence"]["records"]=[dict(record,project="B")]
            with self.assertRaises(ValueError):
                registry.advance(root,pid,state,"evidence_review_recorded",snap)
            snap["evidence"]["records"]=[record]
            final=registry.advance(root,pid,state,"evidence_review_recorded",snap)
            self.assertEqual(final["source"],"local_ledger_observation")
            self.assertFalse(final["evidence_review"]["artifact_reverified"])
            self.assertFalse(final["attribution_verified"])
            history=registry.history(root)
            self.assertEqual(history["records"],[draft])
            self.assertEqual(len(history["lifecycles"][pid]),5)
            self.assertEqual(history["lifecycles"][pid][-1],final)

    def test_handoff_result_reconciliation_exact_criteria_and_conflicts(self):
        import handoff_registry as registry
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with mock.patch.object(dashboard.r,"ROOT",root):
                plan=plans.plan_create({"goal":"PRIVATE GOAL","steps":[
                    {"id":"step","action":"PRIVATE ACTION","dependencies":[],
                     "acceptance_tests":["PRIVATE A","PRIVATE B","PRIVATE C","PRIVATE D"],
                     "expected_files":["private/a.txt","private/b.txt"],"rollback":"None"}]},
                     "fixture-planner","Dvir-Core")
            ctx={"project":"Dvir-Core","plan_id":plan["plan_id"],"plan_hash":plan["plan_hash"],
                 "step_id":"step","evidence_state":"available","execution_authorized":False,
                 "requires_fresh_plan_and_permission_check":True}
            draft=registry.register(root,ctx,[ctx])
            report={"handoff_id":draft["handoff_id"],"plan_hash":plan["plan_hash"],"step_id":"step",
                    "tests":[{"index":1,"status":"passed"},{"index":2,"status":"passed"},
                             {"index":3,"status":"failed"}],"files":[1]}
            store=EvidenceStore(root/"evidence.sqlite")
            base=dict(run_id="r",step_id="step",observed_at_utc="2026-12-11T00:00:00Z",
                      project="Dvir-Core",plan_id=plan["plan_id"],source="controller",
                      claim="PRIVATE CLAIM",status="verified",acceptance_criterion="PRIVATE A")
            for i, changes in enumerate(({},{"acceptance_criterion":"PRIVATE B","status":"failed"},
                    {"acceptance_criterion":"PRIVATE C"},{"acceptance_criterion":"PRIVATE C","status":"failed"},
                    {"acceptance_criterion":"PRIVATE D","project":"Other"},
                    {"acceptance_criterion":"PRIVATE D","step_id":"other"})):
                store.append(dict(base,evidence_id="e"+str(i),**changes))
            evidence=dashboard.evidence_snapshot(root/"evidence.sqlite")
            before=registry.history(root)
            out=registry.reconcile_result(root,report,evidence)
            self.assertEqual([t["comparison"] for t in out["tests"]],
                 ["consistent_record","contradictory_record","mixed_records","unreported"])
            self.assertEqual(out["tests"][3]["ledger"],"no_decisive_record")
            self.assertEqual(out["unreported_file_indices"],[2])
            self.assertEqual(out["ledger_step_status"],"pending")
            self.assertFalse(out["artifacts_reverified"])
            self.assertFalse(out["attribution_verified"])
            self.assertNotIn("PRIVATE",str(out))
            self.assertNotIn("private/",str(out))
            self.assertEqual(registry.history(root),before)
            self.assertEqual(registry.reconcile_result(root,report,{"state":"unavailable","records":[]})["tests"][0]["comparison"],"ledger_unavailable")
            for bad in (dict(report,plan_hash="b"*64),dict(report,step_id="other"),
                        dict(report,files=[True]),dict(report,tests=[{"index":1,"status":"passed"}]*2),
                        dict(report,tests=[{"index":5,"status":"passed"}]),
                        dict(report,execution_authorized=True)):
                with self.assertRaises(ValueError):
                    registry.reconcile_result(root,bad,evidence)

    def test_commit_verification_scope_and_ancestry(self):
        import commit_verification as cv
        sha="a"*40
        row={"run_id":"r","evidence_id":"e","project":"Dvir-Core",
             "link_state":"matched","source":"controller","commit_sha":sha}
        evidence={"state":"available","records":[row]}
        def compare(status,merge,base=sha):
            return {"status":status,"base_commit":{"sha":base},"merge_base_commit":{"sha":merge}}
        with mock.patch.object(cv,"compare_public") as api:
            for status,merge,base,expected in (
                ("ahead",sha,sha,"reachable"),("identical",sha,sha,"reachable"),
                ("diverged","b"*40,sha,"not_reachable"),
                ("behind","b"*40,sha,"not_reachable"),
                ("ahead","b"*40,sha,"unavailable"),
                ("ahead",sha,"b"*40,"unavailable")):
                api.return_value=compare(status,merge,base)
                out=cv.verify_registered_commit(evidence,"r","e")
                self.assertEqual(out["state"],expected)
                self.assertEqual(out["commit_reverified"],expected=="reachable")
                self.assertFalse(out["execution_authorized"])
                self.assertFalse(out["attribution_verified"])
                api.assert_called_with("MeiRR17/Dvir-Core","feature/agent-gateway-subscription-only",sha)
            api.side_effect=OSError("offline")
            self.assertEqual(cv.verify_registered_commit(evidence,"r","e")["state"],"unavailable")
            api.reset_mock()
            for changes,expected in (({"project":"Other"},"not_approved"),
                    ({"link_state":"unresolved"},"not_eligible"),
                    ({"source":"model"},"not_eligible"),
                    ({"commit_sha":None},"no_commit")):
                out=cv.verify_registered_commit({"state":"available","records":[dict(row,**changes)]},"r","e")
                self.assertEqual(out["state"],expected)
            self.assertEqual(cv.verify_registered_commit({"state":"unavailable","records":[]},"r","e")["state"],"ledger_unavailable")
            with self.assertRaises(ValueError):
                cv.verify_registered_commit(evidence,"../r","e")
            api.assert_not_called()

    def test_commit_verification_transport_is_fixed_and_bounded(self):
        import commit_verification as cv
        sha="a"*40
        with mock.patch.object(cv.urllib.request,"build_opener") as build:
            response=build.return_value.open.return_value.__enter__.return_value
            response.read.return_value=b'{"status":"ahead"}'
            self.assertEqual(cv.compare_public("MeiRR17/Dvir-Core","feature/agent-gateway-subscription-only",sha),{"status":"ahead"})
            request=build.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url,"https://api.github.com/repos/MeiRR17/Dvir-Core/compare/"+sha+"...feature%2Fagent-gateway-subscription-only?per_page=1")
            self.assertIsNone(request.get_header("Authorization"))
            self.assertEqual(build.call_args.args[0].proxies,{})
            self.assertIsInstance(build.call_args.args[1],cv.NoRedirect)
            response.read.assert_called_with(cv.MAX_RESPONSE+1)
            response.read.return_value=b"x"*(cv.MAX_RESPONSE+1)
            with self.assertRaises(ValueError):
                cv.compare_public("MeiRR17/Dvir-Core","feature/agent-gateway-subscription-only",sha)
            build.reset_mock()
            with self.assertRaises(ValueError):
                cv.compare_public("Other/Repo","main",sha)
            build.assert_not_called()

    def test_ci_verification_exact_run_attempt_and_required_steps(self):
        import ci_verification as cv
        sha="a"*40
        repo,branch=cv.TARGETS["Dvir-Core"]
        row={"run_id":"r","evidence_id":"e","project":"Dvir-Core","link_state":"matched",
             "source":"controller","commit_sha":sha}
        evidence={"state":"available","records":[row]}
        run={"id":123,"run_attempt":2,"head_sha":sha,"head_branch":branch,
             "workflow_id":cv.WORKFLOW_ID,"event":"push","repository":{"full_name":repo},
             "head_repository":{"full_name":repo},"status":"completed","conclusion":"success"}
        jobs=[{"name":name,"run_id":123,"head_sha":sha,"status":"completed","conclusion":"success",
               "steps":[{"name":cv.EXPECTED_STEPS[name],"status":"completed","conclusion":"success"}]}
               for name in cv.REQUIRED_JOBS]
        artifacts={"total_count":1,"artifacts":[{"id":1,"name":"synthetic","expired":False,"size_in_bytes":10}]}
        def check(run_data,job_data,artifact_data=artifacts):
            with mock.patch.object(cv,"public_get",side_effect=[run_data,job_data,artifact_data]) as api:
                result=cv.verify_registered_ci(evidence,"r","e")
                return result,api
        listing={"total_count":2,"workflow_runs":[run,dict(run,id=999,head_sha="b"*40)]}
        out,api=check(listing,{"total_count":3,"jobs":jobs})
        self.assertEqual(out["state"],"all_required_passed")
        self.assertEqual(out["ci_run_id"],123)
        self.assertEqual(out["run_attempt"],2)
        self.assertEqual(out["artifact_scope"],"run_only_not_attempt")
        self.assertFalse(out["artifacts_reverified"])
        self.assertFalse(out["execution_authorized"])
        self.assertEqual(api.call_args_list[1].args[1],"/actions/runs/123/attempts/2/jobs")
        cancelled=[*jobs[:2],dict(jobs[2],conclusion="cancelled",steps=[])]
        out,_=check(listing,{"total_count":3,"jobs":cancelled})
        self.assertEqual(out["state"],"not_all_required_passed")
        self.assertEqual(out["jobs"][2]["conclusion"],"cancelled")
        skipped=[dict(jobs[0],steps=[]),*jobs[1:]]
        self.assertEqual(check(listing,{"total_count":3,"jobs":skipped})[0]["state"],"not_all_required_passed")
        self.assertEqual(check(listing,{"total_count":4,"jobs":jobs})[0]["state"],"incomplete_job_listing")
        with mock.patch.object(cv,"public_get",return_value={"total_count":1,"workflow_runs":[dict(run,head_sha="b"*40)]}) as api:
            self.assertEqual(cv.verify_registered_ci(evidence,"r","e")["state"],"no_matching_run")
            api.assert_called_once()
        with mock.patch.object(cv,"public_get") as api:
            self.assertEqual(cv.verify_registered_ci({"state":"available","records":[dict(row,project="Other")]},"r","e")["state"],"not_approved")
            api.assert_not_called()

    def test_unified_report_separates_local_evidence_from_github_and_certification(self):
        import verification_report as vr
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with mock.patch.object(dashboard.r,"ROOT",root):
                plan=plans.plan_create({"goal":"PRIVATE GOAL","steps":[
                    {"id":"step","action":"PRIVATE ACTION","dependencies":[],
                     "acceptance_tests":["PRIVATE A","PRIVATE B"],"expected_files":[],"rollback":"None"}]},
                    "fixture-planner","Dvir-Core")
            base={"run_id":"r","evidence_id":"e","project":"Dvir-Core",
                  "plan_id":plan["plan_id"],"step_id":"step","source":"controller",
                  "link_state":"matched","status":"verified","acceptance_criterion":"PRIVATE A",
                  "artifact_registered":True,"commit_sha":"a"*40}
            evidence={"state":"available","records":[base,dict(base,evidence_id="f",status="failed"),
                         dict(base,evidence_id="other",project="Other",acceptance_criterion="PRIVATE B")]}
            with mock.patch.object(vr,"recheck_registered_artifact",return_value={"state":"digest_matches"}) as artifact, \
                 mock.patch.object(vr,"verify_registered_commit",return_value={"state":"reachable"}) as commit, \
                 mock.patch.object(vr,"verify_registered_ci",return_value={"state":"not_all_required_passed"}) as ci:
                report=vr.build_report(root,evidence,"r","e")
                self.assertEqual(report["checks"]["acceptance"]["counts"],
                    {"verified_record":0,"failed_record":0,"mixed_records":1,"no_decisive_record":1})
                self.assertEqual(report["checks"]["artifact"]["state"],"digest_matches")
                self.assertEqual(report["checks"]["commit"]["state"],"not_requested")
                commit.assert_not_called()
                ci.assert_not_called()
                self.assertNotIn("PRIVATE",str(report))
                self.assertFalse(report["overall_certified"])
                self.assertFalse(report["execution_authorized"])
                report=vr.build_report(root,evidence,"r","e",include_github=True)
                self.assertEqual(report["checks"]["commit"]["state"],"reachable")
                self.assertEqual(report["checks"]["ci"]["state"],"not_all_required_passed")
                self.assertFalse(report["overall_certified"])
                commit.assert_called_once_with(evidence,"r","e")
                ci.assert_called_once_with(evidence,"r","e")
                self.assertEqual(artifact.call_count,2)
                self.assertEqual(vr.build_report(root,evidence,"r","missing")["state"],"not_visible")
                with self.assertRaises(ValueError):
                    vr.build_report(root,evidence,"r","e",include_github="true")

    def test_project_verification_aggregates_exact_criteria_and_unknown_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with mock.patch.object(dashboard.r,"ROOT",root):
                plan=plans.plan_create({"goal":"PRIVATE GOAL","steps":[
                    {"id":"step","action":"PRIVATE ACTION","dependencies":[],
                     "acceptance_tests":["PRIVATE A","PRIVATE B","PRIVATE C"],
                     "expected_files":["private/file.txt"],"rollback":"None"}]},
                    "fixture-planner","Dvir-Core")
                pid=plan["plan_id"]
                plans.plan_review(pid,"fixture-reviewer","accepted","Synthetic review")
                plans.plan_approve(pid,plan["plan_hash"],"Synthetic approval")
                plans.plan_claim(pid,"step","fixture-executor")
                plans.plan_finish_step(pid,"step","done",{"PRIVATE A":"reported","PRIVATE B":"reported","PRIVATE C":"reported"})
            store=EvidenceStore(root/"evidence.sqlite")
            base=dict(run_id="r",step_id="step",observed_at_utc="2026-12-11T00:00:00Z",
                      project="Dvir-Core",plan_id=pid,source="controller",claim="PRIVATE CLAIM",
                      status="verified",acceptance_criterion="PRIVATE A")
            for i,changes in enumerate(({},{"acceptance_criterion":"PRIVATE B"},
                    {"acceptance_criterion":"PRIVATE B","status":"failed"},
                    {"acceptance_criterion":"PRIVATE C","project":"Other"})):
                store.append(dict(base,evidence_id="e"+str(i),**changes))
            evidence=dashboard.evidence_snapshot(root/"evidence.sqlite")
            def aggregate(ev):
                visible=dashboard.plan_progress_snapshot(root/"plans",ev)
                overview=dashboard.project_progress_snapshot([],visible,ev["state"])
                return dashboard.project_verification_snapshot(overview,visible,ev)
            report=aggregate(evidence)
            project=report["projects"][0]
            self.assertEqual(project["criterion_counts"],{"verified_record":1,"failed_record":0,
                             "mixed_records":1,"no_decisive_record":1})
            self.assertEqual(project["completed_with_gaps"],1)
            self.assertEqual(project["steps_with_expected_files_no_artifact_record"],1)
            self.assertFalse(project["overall_certified"])
            self.assertFalse(report["ci_reverified"])
            self.assertNotIn("PRIVATE",str(report))
            self.assertNotIn("private/",str(report))
            unknown=aggregate({"state":"unavailable","records":[]})["projects"][0]
            self.assertIsNone(unknown["criterion_counts"])
            self.assertIsNone(unknown["completed_with_gaps"])
            self.assertIsNone(unknown["artifact_records"])
            self.assertEqual(unknown["completed_with_unknown_coverage"],1)

    def test_quality_gates_never_certify_and_distinguish_blockers_gaps_unknowns(self):
        from quality_gates import quality_gates
        step={"plan_id":"p","step_id":"a","step_status":"done","expected_files":2,
              "artifact_records":0,"acceptance":{"required":3,"counts":{
                  "verified_record":1,"failed_record":0,"mixed_records":1,"no_decisive_record":1}}}
        verification={"coverage":{"max_visible_plans":30,"recent_evidence_limit":100},
                      "projects":[{"project":"A","steps":[step]},{"project":"B","steps":[]}]}
        plans=[{"project":"A","id":"p","status":"completed"}]
        def project():
            return quality_gates(verification,plans)["projects"][0]
        report=quality_gates(verification,plans)
        a,b=report["projects"]
        self.assertEqual(a["state"],"blocked")
        self.assertEqual(a["counts"]["blocker"],1)
        self.assertEqual(a["counts"]["gap"],2)
        self.assertEqual(b["state"],"verification_incomplete")
        self.assertFalse(report["delivery_authorized"])
        self.assertFalse(a["delivery_ready"])
        self.assertFalse(a["execution_authorized"])
        self.assertTrue(any(f["code"]=="conflicting_acceptance_records" and f["step_id"]=="a" for f in a["findings"]))
        step["acceptance"]["counts"]=None
        step["artifact_records"]=None
        self.assertEqual(project()["state"],"verification_incomplete")
        self.assertEqual(project()["counts"]["gap"],0)
        self.assertTrue(any(f["code"]=="acceptance_coverage_unknown" for f in project()["findings"]))
        step["acceptance"]["counts"]={"verified_record":3,"failed_record":0,"mixed_records":0,"no_decisive_record":0}
        step["artifact_records"]=2
        a=project()
        self.assertEqual(a["state"],"verification_incomplete")
        self.assertFalse(a["delivery_ready"])
        self.assertTrue(any(f["code"]=="expected_file_mapping_unverified" for f in a["findings"]))
        step["step_status"]="running"
        plans[0]["status"]="executing"
        self.assertEqual(project()["counts"]["blocker"],2)

    def test_remediation_drafts_are_bounded_deterministic_and_review_only(self):
        from remediation import build_remediation
        from plans import validate_plan,digest
        findings=[{"code":"missing_decisive_record","level":"gap","count":1,
                   "plan_id":"p","step_id":"s"+str(i)} for i in range(23)]
        findings.extend([
            {"code":"full_scope_unverified","level":"unknown","count":None,"plan_id":None,"step_id":None},
            {"code":"failed_acceptance_record","level":"blocker","count":2,"plan_id":"p","step_id":"a"},
            {"code":"delivery_authorization_not_checked","level":"unknown","count":None,"plan_id":None,"step_id":None}])
        quality={"policy_version":1,"coverage":{"max_visible_plans":30,"recent_evidence_limit":100},
                 "projects":[{"project":"A","findings":findings}]}
        first=build_remediation(quality,"A")
        self.assertEqual(first,build_remediation(quality,"A"))
        self.assertEqual(first["plan_hash"],digest(validate_plan(first["plan"])))
        self.assertEqual(len(first["plan"]["steps"]),20)
        self.assertEqual(first["next_offset"],20)
        self.assertEqual(first["source_findings"][0]["code"],"full_scope_unverified")
        self.assertEqual(first["source_findings"][1]["code"],"failed_acceptance_record")
        self.assertEqual(first["plan"]["steps"][1]["dependencies"],["rem-0001"])
        self.assertFalse(first["execution_authorized"])
        self.assertFalse(first["delivery_authorized"])
        self.assertFalse(first["persisted"])
        second=build_remediation(quality,"A",20)
        self.assertEqual(second["finding_fingerprint"],first["finding_fingerprint"])
        self.assertEqual(len(second["plan"]["steps"]),6)
        self.assertTrue(second["requires_review_of_earlier_batches"])
        self.assertIsNone(second["next_offset"])
        self.assertEqual(second["source_findings"][-1]["code"],"delivery_authorization_not_checked")
        self.assertEqual(second["plan"]["steps"][0]["dependencies"],[])
        findings.reverse()
        self.assertEqual(first,build_remediation(quality,"A"))
        findings[0]["count"]=9
        self.assertNotEqual(first["finding_fingerprint"],build_remediation(quality,"A")["finding_fingerprint"])
        for project,offset in (("B",0),("A",True),("A",-20),("A",1),("A",40)):
            with self.assertRaises(ValueError):
                build_remediation(quality,project,offset)

    def test_remediation_baseline_persistence_reassessment_and_scope(self):
        import remediation_registry as registry
        from remediation import build_remediation
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            finding={"code":"missing_decisive_record","level":"gap","count":2,"plan_id":"p","step_id":"s"}
            q={"policy_version":1,"coverage":{"max_visible_plans":30,"recent_evidence_limit":100},
               "projects":[{"project":"A","findings":[finding]}]}
            plan={"id":"p","project":"A","resume_metadata":{"plan_hash":"a"*64},"step_details":[{"id":"s"}]}
            snap={"quality_gates":q,"plans":[plan],"evidence":{"state":"available"}}
            draft=build_remediation(q,"A")
            args=(root,snap,"A",0,draft["finding_fingerprint"],draft["plan_hash"])
            self.assertEqual(registry.history(root,snap)["state"],"not_initialized")
            self.assertFalse((root/"remediation.sqlite").exists())
            with self.assertRaises(ValueError):
                registry.register(*args[:-1],"b"*64)
            self.assertFalse((root/"remediation.sqlite").exists())
            record=registry.register(*args)
            self.assertEqual(registry.register(*args),record)
            self.assertEqual((root/"remediation.sqlite").stat().st_mode&0o777,0o600)
            def state():
                h=registry.history(root,snap)
                self.assertEqual(len(h["records"]),1)
                r=h["records"][0]["reassessment"]
                self.assertFalse(r["resolution_verified"])
                self.assertFalse(r["rows"][0]["resolution_verified"])
                return r["rows"][0]["state"]
            self.assertEqual(state(),"still_observed")
            finding["count"]=1
            self.assertEqual(state(),"count_changed")
            q["projects"][0]["findings"]=[]
            self.assertEqual(state(),"not_observed_in_current_window")
            snap["evidence"]["state"]="unavailable"
            self.assertEqual(state(),"coverage_unavailable")
            plan["resume_metadata"]["plan_hash"]="b"*64
            self.assertEqual(state(),"scope_unavailable_or_changed")
            finding["count"]=2
            q["projects"][0]["findings"]=[finding]
            with self.assertRaises(ValueError):
                registry.register(*args)
            (root/"remediation.sqlite").unlink()
            (root/"remediation.sqlite").symlink_to(root/"outside")
            self.assertEqual(registry.history(root,snap)["state"],"unavailable")

    def test_remediation_execution_draft_is_idempotent_and_review_gated(self):
        import remediation_registry as registry
        from remediation import build_remediation
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with mock.patch.object(dashboard.r,"ROOT",root):
                plan=plans.plan_create({"goal":"Synthetic source","steps":[
                    {"id":"source-a","action":"Test","dependencies":[],
                     "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
                    "fixture-planner","Dvir-Core")
                finding={"code":"step_not_completed","level":"blocker","count":None,
                         "plan_id":plan["plan_id"],"step_id":"source-a"}
                q={"policy_version":1,"coverage":{"max_visible_plans":30,"recent_evidence_limit":100},
                   "projects":[{"project":"Dvir-Core","findings":[finding]}]}
                snap={"quality_gates":q,"plans":[{"id":plan["plan_id"],"project":"Dvir-Core",
                      "resume_metadata":{"plan_hash":plan["plan_hash"]},"step_details":[{"id":"source-a"}]}],
                      "evidence":{"state":"available"}}
                draft=build_remediation(q,"Dvir-Core")
                baseline=registry.register(root,snap,"Dvir-Core",0,draft["finding_fingerprint"],draft["plan_hash"])
                bid=baseline["baseline_id"]
                finding["count"]=1
                with self.assertRaises(ValueError):
                    registry.create_execution_draft(root,snap,bid)
                finding["count"]=None
                link=registry.create_execution_draft(root,snap,bid)
                self.assertEqual(link["plan_status"],"draft")
                self.assertFalse(link["execution_authorized"])
                self.assertEqual(registry.create_execution_draft(root,snap,bid),link)
                self.assertEqual(len(list((root/"plans").glob("*.json"))),2)
                pid=link["plan_id"]
                self.assertEqual(plans.plan_get(pid)["plan_hash"],draft["plan_hash"])
                with self.assertRaises(ValueError):
                    plans.plan_claim(pid,"rem-0001","fixture-executor")
                with self.assertRaises(ValueError):
                    plans.plan_review(pid,"gateway-remediation","accepted","Synthetic")
                plans.plan_review(pid,"fixture-reviewer","accepted","Synthetic")
                plans.plan_approve(pid,draft["plan_hash"],"Synthetic ledger approval")
                plans.plan_claim(pid,"rem-0001","fixture-executor")
                updated=registry.history(root,snap)["records"][0]["execution_link"]
                self.assertEqual(updated["steps"][0]["status"],"running")
                self.assertFalse(updated["execution_authorized"])
                self.assertEqual(plans.plan_get(plan["plan_id"])["status"],"draft")

    def test_remediation_resolution_requires_post_completion_exact_criteria(self):
        import remediation_resolution as rr
        import remediation_registry as registry
        from remediation import build_remediation
        from datetime import datetime,timezone,timedelta
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with mock.patch.object(dashboard.r,"ROOT",root):
                original=plans.plan_create({"goal":"Synthetic source","steps":[
                    {"id":"source-a","action":"Test","dependencies":[],
                     "acceptance_tests":["original-test"],"expected_files":[],"rollback":"None"}]},
                    "fixture-planner","Dvir-Core")
                pid=original["plan_id"]
                plans.plan_review(pid,"fixture-reviewer","accepted","Synthetic")
                plans.plan_approve(pid,original["plan_hash"],"Synthetic")
                plans.plan_claim(pid,"source-a","fixture-executor")
                plans.plan_finish_step(pid,"source-a","done",{"original-test":"reported"})
                finding={"code":"missing_decisive_record","level":"gap","count":1,"plan_id":pid,"step_id":"source-a"}
                q={"policy_version":1,"coverage":{"max_visible_plans":30,"recent_evidence_limit":100},
                   "projects":[{"project":"Dvir-Core","findings":[finding]}]}
                visible=[{"id":pid,"project":"Dvir-Core","resume_metadata":{"plan_hash":original["plan_hash"]},
                          "step_details":[{"id":"source-a"}]}]
                evidence={"state":"available","records":[]}
                snap={"quality_gates":q,"plans":visible,"evidence":evidence}
                draft=build_remediation(q,"Dvir-Core")
                baseline=registry.register(root,snap,"Dvir-Core",0,draft["finding_fingerprint"],draft["plan_hash"])
                link=registry.create_execution_draft(root,snap,baseline["baseline_id"])
                def assess():
                    out=rr.assess(root,baseline,snap,link)
                    self.assertFalse(out["resolution_verified"])
                    self.assertFalse(out["attribution_verified"])
                    return out["rows"][0]
                self.assertEqual(assess()["state"],"remediation_not_completed")
                rid=link["plan_id"]
                plans.plan_review(rid,"fixture-reviewer","accepted","Synthetic")
                plans.plan_approve(rid,draft["plan_hash"],"Synthetic")
                spec=plans.plan_claim(rid,"rem-0001","fixture-executor")
                done=plans.plan_finish_step(rid,"rem-0001","done",{c:"reported" for c in spec["acceptance_tests"]})
                finish=datetime.fromtimestamp(done["steps"]["rem-0001"]["finished_at"],timezone.utc)
                def evidence_row(plan_id,step,criterion,when,ident,**extra):
                    return dict({"project":"Dvir-Core","plan_id":plan_id,"step_id":step,
                                 "acceptance_criterion":criterion,"observed_at_utc":when.isoformat().replace("+00:00","Z"),
                                 "source":"controller","link_state":"matched","status":"verified",
                                 "run_id":"r","evidence_id":ident},**extra)
                early=finish-timedelta(seconds=1)
                late=finish+timedelta(microseconds=1)
                future=finish+timedelta(days=1)
                # Freeze observation time beyond the synthetic post-completion timestamps.
                with mock.patch.object(rr,"datetime",wraps=datetime) as clock:
                    clock.now.return_value=finish+timedelta(seconds=1)
                    evidence["records"]=[evidence_row(pid,"source-a","original-test",early,"old"),
                         evidence_row(pid,"source-a","original-test",late,"other",project="Other"),
                         evidence_row(pid,"source-a","original-test",future,"future")]
                    self.assertEqual(assess()["state"],"post_completion_coverage_missing")
                    evidence["records"].append(evidence_row(pid,"source-a","original-test",late,"new"))
                    for i,c in enumerate(spec["acceptance_tests"]):
                        evidence["records"].append(evidence_row(rid,"rem-0001",c,late,"repair"+str(i)))
                    out=assess()
                    self.assertEqual(out["state"],"post_completion_support")
                    self.assertEqual([r["evidence_id"] for r in out["original_acceptance"]["references"]],["new"])
                    evidence["records"].append(evidence_row(pid,"source-a","original-test",late,"failed",status="failed"))
                    self.assertEqual(assess()["state"],"post_completion_conflict_or_failure")
                    visible[0]["resume_metadata"]["plan_hash"]="b"*64
                    self.assertEqual(assess()["state"],"original_scope_changed")

    def test_delivery_manifest_exact_scope_and_integrity(self):
        from delivery_manifest import build_delivery
        import hashlib
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with mock.patch.object(dashboard.r,"ROOT",root):
                plan=plans.plan_create({"goal":"PRIVATE GOAL","steps":[
                    {"id":"delivery-a","action":"PRIVATE ACTION","dependencies":[],
                     "acceptance_tests":["PRIVATE TEST"],"expected_files":["private/file.txt"],"rollback":"None"}]},
                    "fixture-planner","Dvir-Core")
            store=EvidenceStore(root/"evidence.sqlite")
            base=dict(run_id="delivery-run",step_id="delivery-a",evidence_id="e",
                      observed_at_utc="2026-12-11T00:00:00Z",project="Dvir-Core",plan_id=plan["plan_id"],
                      source="controller",claim="PRIVATE CLAIM",status="verified",
                      acceptance_criterion="PRIVATE TEST",commit_sha="a"*40)
            store.append(base)
            store.append(dict(base,evidence_id="wrong",project="Other"))
            store.append(dict(base,evidence_id="wrong-step",step_id="other"))
            evidence=dashboard.evidence_snapshot(root/"evidence.sqlite")
            visible=dashboard.plan_progress_snapshot(root/"plans",evidence)
            overview=dashboard.project_progress_snapshot([],visible,evidence["state"])
            verification=dashboard.project_verification_snapshot(overview,visible,evidence)
            snap={"plans":visible,"project_overview":overview,"project_verification":verification,
                  "quality_gates":dashboard.quality_gates(verification,visible),"evidence":evidence}
            result=build_delivery(snap,"Dvir-Core")
            self.assertEqual(len(result["evidence_references"]),1)
            self.assertEqual(result["evidence_references"][0]["commit_url"],
                             "https://github.com/MeiRR17/Dvir-Core/commit/"+"a"*40)
            self.assertFalse(result["evidence_references"][0]["commit_reverified"])
            self.assertFalse(result["delivery_ready"])
            self.assertFalse(result["files_included"])
            self.assertFalse(result["ci_reverified"])
            self.assertNotIn("PRIVATE",str(result))
            self.assertNotIn("private/",str(result))
            digest=result.pop("manifest_sha256")
            self.assertEqual(digest,hashlib.sha256(json.dumps(result,sort_keys=True,separators=(",",":"),
                ensure_ascii=False,allow_nan=False).encode()).hexdigest())
            with self.assertRaises(ValueError):
                build_delivery(snap,"Unknown")
            snap["evidence"]={"state":"unavailable","records":[]}
            unknown=build_delivery(snap,"Dvir-Core")
            self.assertEqual(unknown["evidence_state"],"unavailable")
            self.assertEqual(unknown["evidence_references"],[])
            self.assertFalse(unknown["delivery_authorized"])

    def test_delivery_archive_exports_only_verified_scoped_bytes(self):
        import hashlib,io,json,zipfile
        from delivery_archive import build_archive
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            archive=root/"evidence-artifacts"
            archive.mkdir(mode=0o700)
            with mock.patch.object(dashboard.r,"ROOT",root):
                plan=plans.plan_create({"goal":"Synthetic archive","steps":[
                    {"id":"archive-a","action":"Test","dependencies":[],
                     "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
                    "fixture-planner","Dvir-Core")
            store=EvidenceStore(root/"evidence.sqlite")
            for name,data,actual,project in (
                    ("good",b"hello",b"hello","Dvir-Core"),
                    ("tampered",b"abc",b"xyz","Dvir-Core"),
                    ("foreign",b"private",b"private","Other"),
                    ("linked",b"hello",None,"Dvir-Core")):
                target=archive/(name+".txt")
                if actual is not None:
                    target.write_bytes(actual)
                    target.chmod(0o600)
                else:
                    target.symlink_to(archive/"good.txt")
                store.append(dict(run_id="r",evidence_id=name,step_id="archive-a",
                    observed_at_utc="2026-12-11T00:00:00Z",project=project,plan_id=plan["plan_id"],
                    source="controller",claim="PRIVATE CLAIM",status="verified",acceptance_criterion="test",
                    artifact={"path":name+".txt","byte_length":len(data),
                              "sha256":hashlib.sha256(data).hexdigest(),"media_type":"text/plain"}))
            ev=dashboard.evidence_snapshot(root/"evidence.sqlite")
            visible=dashboard.plan_progress_snapshot(root/"plans",ev)
            overview=dashboard.project_progress_snapshot([],visible,ev["state"])
            verification=dashboard.project_verification_snapshot(overview,visible,ev)
            snap={"plans":visible,"project_overview":overview,"project_verification":verification,
                  "quality_gates":dashboard.quality_gates(verification,visible),"evidence":ev}
            with zipfile.ZipFile(io.BytesIO(build_archive(root,snap,"Dvir-Core"))) as z:
                idx=json.loads(z.read("artifact-index.json"))
                entries={e["evidence_id"]:e for e in idx["entries"]}
                self.assertEqual(idx["included_files"],1)
                self.assertEqual(entries["good"]["state"],"bytes_verified")
                self.assertEqual(z.read(entries["good"]["archive_path"]),b"hello")
                self.assertTrue(entries["good"]["archive_path"].endswith(".bin"))
                self.assertEqual(entries["tampered"]["state"],"unavailable_or_unsafe")
                self.assertEqual(entries["linked"]["state"],"unavailable_or_unsafe")
                self.assertNotIn("foreign",entries)
                self.assertFalse(idx["delivery_authorized"])
                self.assertNotIn("PRIVATE CLAIM",z.read("manifest.json").decode())
                self.assertIn("index.html",z.namelist())
                self.assertIsNone(z.testzip())
            with mock.patch("delivery_archive.MAX_TOTAL",2):
                with zipfile.ZipFile(io.BytesIO(build_archive(root,snap,"Dvir-Core"))) as z:
                    idx=json.loads(z.read("artifact-index.json"))
                    self.assertEqual(idx["included_files"],0)
                    self.assertTrue(all(e["state"]=="size_limit" for e in idx["entries"]))

    def test_delivery_viewer_escapes_metadata_and_restricts_attachment_paths(self):
        import base64,hashlib
        from delivery_viewer import render_viewer,SCRIPT
        ref={"run_id":"r","evidence_id":"e","plan_id":"p","step_id":"s",
             "status":"verified","observed_at_utc":"2026-12-11T00:00:00Z","commit_sha":None}
        manifest={"project":"<script>alert(1)</script>","overview":{"done":0,"steps":1,"plans":1},
                  "generated_at_utc":"2026-12-11T00:00:00Z","quality":{"counts":{"blocker":1,"gap":0},
                  "findings":[{"level":"blocker","code":"<img src=x onerror=alert(1)>",
                               "plan_id":"p","step_id":"s","count":1}]},
                  "plans":[{"plan_id":"p","remediation":False,"steps":[{"id":"s","status":"pending"}]}],
                  "evidence_references":[ref]}
        index={"included_files":1,"entries":[{"run_id":"r","evidence_id":"e","state":"bytes_verified",
              "archive_path":"../../outside.png","png_signature":True,"sha256":"a"*64}]}
        page=render_viewer(manifest,index)
        self.assertNotIn("<script>alert(1)</script>",page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;",page)
        self.assertNotIn("<img src=x onerror=alert(1)>",page)
        self.assertNotIn("../../outside.png",page)
        self.assertIn("sha256-"+base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode(),page)
        self.assertIn("connect-src &#x27;none&#x27;",page)
        self.assertIn("1 references shown",page)
        self.assertIn("No fresh CI verification",page)

    def test_delivery_validator_rejects_tampering_and_unindexed_members(self):
        import io,json,hashlib,zipfile,warnings
        from delivery_validator import inspect_archive,canonical
        payload=b"synthetic bytes"
        ref={"run_id":"r","evidence_id":"e","plan_id":"p","step_id":"s","artifact_registered":True}
        manifest={"schema_version":1,"kind":"project_delivery_manifest","project":"Dvir-Core",
                  "delivery_authorized":False,"delivery_ready":False,"execution_authorized":False,
                  "files_included":False,"ci_reverified":False,"evidence_references":[ref]}
        manifest["manifest_sha256"]=hashlib.sha256(canonical(manifest)).hexdigest()
        index={"schema_version":1,"project":"Dvir-Core","manifest_sha256":manifest["manifest_sha256"],
               "delivery_authorized":False,"execution_authorized":False,"semantic_validation":False,
               "ci_reverified":False,"included_files":1,"included_bytes":len(payload),
               "entries":[dict(ref,state="bytes_verified",archive_path="artifacts/0001.bin",
                               byte_length=len(payload),sha256=hashlib.sha256(payload).hexdigest(),png_signature=False)]}
        members={"manifest.json":json.dumps(manifest).encode(),"artifact-index.json":json.dumps(index).encode(),
                 "index.html":b"synthetic viewer","artifacts/0001.bin":payload}
        def make(values,duplicate=False,compression=zipfile.ZIP_STORED):
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,"w",compression=compression) as z:
                for k,v in values.items():z.writestr(k,v)
                if duplicate:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        z.writestr("index.html",b"duplicate")
            return buf.getvalue()
        raw=make(members)
        digest=hashlib.sha256(raw).hexdigest()
        good=inspect_archive(io.BytesIO(raw),digest)
        self.assertEqual(good["state"],"consistent_with_recorded_digests")
        self.assertTrue(good["trusted_digest_matched"])
        self.assertFalse(good["authenticity_verified"])
        self.assertFalse(good["viewer_code_authenticated"])
        self.assertEqual(good["included_files_checked"],1)
        self.assertFalse(inspect_archive(io.BytesIO(raw))["trusted_digest_matched"])
        self.assertEqual(inspect_archive(io.BytesIO(raw),"0"*64)["errors"],["external_digest_mismatch"])
        cases=[
            (make(dict(members,**{"artifacts/0001.bin":b"x"*len(payload)})),"artifact_digest_mismatch"),
            (make(dict(members,**{"../outside":b"x"})),"unexpected_member"),
            (make(dict(members,**{"artifacts/0002.bin":b"x"})),"unindexed_member"),
            (make(members,duplicate=True),"member_count_or_duplicate"),
            (make(members,compression=zipfile.ZIP_DEFLATED),"unsupported_encoding"),
            (make({k:v for k,v in members.items() if k!="artifacts/0001.bin"}),"invalid_or_missing_artifact"),
            (make(dict(members,**{"manifest.json":json.dumps(dict(manifest,project="Other")).encode()})),"project_mismatch")]
        for raw_bad,code in cases:
            result=inspect_archive(io.BytesIO(raw_bad))
            self.assertEqual(result["state"],"invalid")
            self.assertIn(code,result["errors"])
        changed=dict(members,**{"index.html":b"changed viewer"})
        self.assertEqual(inspect_archive(io.BytesIO(make(changed)),digest)["state"],"invalid")
        # Internal digests alone cannot authenticate the viewer or sender.
        self.assertFalse(inspect_archive(io.BytesIO(make(changed)))["viewer_code_authenticated"])

    def test_delivery_history_persistence_comparison_and_tamper(self):
        import sqlite3
        import delivery_history as history
        from evidence_screenshots import archive_png
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            archive=root/"evidence-artifacts"
            archive.mkdir(mode=0o700)
            with mock.patch.object(dashboard.r,"ROOT",root):
                plan=plans.plan_create({"goal":"Synthetic history","steps":[
                    {"id":"history-a","action":"Test","dependencies":[],
                     "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
                    "fixture-planner","Dvir-Core")
            store=EvidenceStore(root/"evidence.sqlite")
            def snapshot():
                ev=dashboard.evidence_snapshot(root/"evidence.sqlite")
                visible=dashboard.plan_progress_snapshot(root/"plans",ev)
                overview=dashboard.project_progress_snapshot([],visible,ev["state"])
                verification=dashboard.project_verification_snapshot(overview,visible,ev)
                return {"plans":visible,"project_overview":overview,"project_verification":verification,
                        "quality_gates":dashboard.quality_gates(verification,visible),"evidence":ev}
            self.assertEqual(history.history(root)["state"],"not_initialized")
            one=archive_png(archive,store,"history-one","history-a",PNG,
                            owner_approved=True,project="Dvir-Core",plan_id=plan["plan_id"])
            first=history.save(root,snapshot(),"Dvir-Core")
            archive_png(archive,store,"history-two","history-a",PNG,
                        owner_approved=True,project="Dvir-Core",plan_id=plan["plan_id"])
            second=history.save(root,snapshot(),"Dvir-Core")
            rows=history.history(root)["records"]
            self.assertEqual([r["delivery_id"] for r in rows],[2,1])
            self.assertEqual(history.checked_path(root).stat().st_mode&0o777,0o600)
            self.assertEqual(history.load(root,"Dvir-Core",1)[:2],b"PK")
            diff=history.compare(root,"Dvir-Core",1,2)
            self.assertEqual({r["run_id"]:r["state"] for r in diff["rows"]},
                             {"history-one":"same_digest","history-two":"newly_listed"})
            self.assertFalse(diff["absence_proves_removal"])
            self.assertFalse(diff["delivery_authorized"])
            current=snapshot()
            current["delivery_history"]=history.history(root)
            assessment=history.compare_current(root,current,"Dvir-Core",2)
            self.assertTrue(assessment["saved_archive_reverified"])
            self.assertFalse(assessment["current_artifact_bytes_reverified"])
            self.assertTrue(assessment["cycle_analysis"]["scope_equal"])
            with self.assertRaises(ValueError):history.compare_current(root,current,"Dvir-Core",1)
            with self.assertRaises(ValueError):history.load(root,"Other",1)
            with self.assertRaises(ValueError):history.compare(root,"Dvir-Core",2,1)
            with mock.patch.object(history,"MAX_RECORDS",2):
                with self.assertRaises(ValueError):history.save(root,snapshot(),"Dvir-Core")
            with sqlite3.connect(history.checked_path(root)) as db:
                db.execute("UPDATE deliveries SET payload=zeroblob(length(payload)) WHERE id=1")
            with self.assertRaises(ValueError):history.load(root,"Dvir-Core",1)
            with self.assertRaises(ValueError):history.compare(root,"Dvir-Core",1,2)

    def test_cycle_comparison_distinguishes_scope_and_observation_changes(self):
        from copy import deepcopy
        from development_cycles import compare_cycles
        old={"project":"Dvir-Core","plans":[{"plan_id":"p","plan_hash":"a"*64,
             "steps":[{"id":"s","status":"pending"}]}],
             "overview":{"plans":1,"steps":1,"done":0,"running":0,"failed":0,"pending":1},
             "quality":{"findings":[{"code":"missing_decisive_record","plan_id":"p",
                 "step_id":"s","level":"gap","count":1}]},
             "evidence_state":"available","coverage":{"recent_evidence_limit":100},
             "acceptance_summary":{"required_criteria":1,"completed_with_gaps":0,
                 "artifact_records":0,"screenshot_records":0,"criterion_counts":{
                     "verified_record":0,"failed_record":0,"mixed_records":0,"no_decisive_record":1}}}
        new=deepcopy(old)
        new["plans"][0]["steps"][0]["status"]="done"
        new["overview"].update(done=1,pending=0)
        new["quality"]["findings"]=[]
        new["acceptance_summary"]["criterion_counts"].update(verified_record=1,no_decisive_record=0)
        result=compare_cycles(old,new)
        self.assertTrue(result["scope_equal"])
        self.assertEqual(result["steps"][0]["state"],"ledger_status_changed")
        self.assertEqual(result["findings"][0]["state"],"not_observed_in_newer")
        self.assertEqual(next(m for m in result["metrics"] if m["metric"]=="done")["delta"],1)
        self.assertFalse(result["resolution_verified"])
        self.assertFalse(result["progress_causality_verified"])
        new["evidence_state"]="unavailable"
        self.assertFalse(compare_cycles(old,new)["evidence_scope_comparable"])
        new["plans"][0]["plan_hash"]="b"*64
        changed=compare_cycles(old,new)
        self.assertFalse(changed["scope_equal"])
        self.assertEqual(changed["changed_plan_identities"],["p"])
        self.assertEqual(changed["steps"],[])
        self.assertTrue(all(m["delta"] is None for m in changed["metrics"]))
        self.assertEqual(changed["findings"][0]["state"],"scope_changed")
        new["project"]="Other"
        with self.assertRaises(ValueError):compare_cycles(old,new)

    def test_executive_summary_preserves_project_scope_and_unknowns(self):
        from executive_summary import executive_summary
        base={"gateway_access":"not_in_inventory","steps":1,"done":0,"running":0,
              "failed":0,"completion_percent":0}
        snapshot={"project_overview":[dict(base,project="A"),dict(base,project="B")],
                  "quality_gates":{"projects":[{"project":"A","counts":{"blocker":1,"gap":0,"unknown":2}}]},
                  "project_verification":{"projects":[{"project":"A","required_criteria":2,
                      "criterion_counts":None,"screenshot_records":None,"artifact_records":None}]},
                  "continuity":[{"project":"A","state":"ready","plan_id":"p","step_id":"s",
                                 "ready":1,"running":0,"blocked":0}],
                  "delivery_history":{"state":"available","records":[
                      {"project":"A","delivery_id":1,"saved_at_utc":"old","included_files":1,"omitted_artifacts":0,"sha256":"a"*64},
                      {"project":"B","delivery_id":3,"saved_at_utc":"other","included_files":2,"omitted_artifacts":0,"sha256":"b"*64},
                      {"project":"A","delivery_id":2,"saved_at_utc":"new","included_files":3,"omitted_artifacts":1,"sha256":"c"*64}]},
                  "evidence":{"state":"unavailable"}}
        result=executive_summary(snapshot)
        a,b=result["projects"]
        self.assertEqual(a["attention"],"blockers_observed")
        self.assertEqual(a["last_delivery"]["delivery_id"],2)
        self.assertEqual(b["last_delivery"]["delivery_id"],3)
        self.assertIsNone(b["next_action"])
        self.assertIsNone(a["criterion_counts"])
        self.assertIsNone(a["screenshot_records"])
        self.assertEqual(b["attention"],"unknown")
        self.assertFalse(a["delivery_reverified"])
        self.assertFalse(result["delivery_ready"])
        self.assertFalse(result["progress_since_delivery_measured"])
        snapshot["delivery_history"]["state"]="unavailable"
        self.assertIsNone(executive_summary(snapshot)["projects"][0]["last_delivery"])

    def test_commissioning_preflight_is_read_only_and_rejects_unsafe_state(self):
        import commissioning_preflight as preflight
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"state"
            with mock.patch.dict(preflight.os.environ,{},clear=True):
                report=preflight.assess(root)
                self.assertFalse(root.exists())
                self.assertFalse(report["state_modified"])
                self.assertFalse(report["production_ready"])
                root.mkdir(mode=0o700)
                (root/"tasks").mkdir(mode=0o755)
                (root/"tasks").chmod(0o755)
                (root/"handoffs.sqlite").symlink_to(root/"outside")
                with mock.patch.dict(preflight.os.environ,{"OPENAI_API_KEY":"synthetic-not-a-secret"}):
                    report=preflight.assess(root)
                checks={c["name"]:c["state"] for c in report["checks"]}
                self.assertEqual(checks["state_tasks"],"blocked")
                self.assertEqual(checks["handoffs.sqlite"],"blocked")
                self.assertEqual(checks["credential_overrides"],"blocked")
                self.assertNotIn("synthetic-not-a-secret",str(report))
                self.assertFalse((root/"outside").exists())
                self.assertFalse(report["provider_authentication_verified"])

    def test_isolated_commissioning_smoke_real_server(self):
        from commissioning_smoke import run_smoke
        result=run_smoke()
        self.assertEqual(result["state"],"synthetic_smoke_passed")
        self.assertEqual(len(result["checks"]),10)
        self.assertIn("shared_menu_snapshot", result["checks"])
        self.assertIn("stored_zip_reverified",result["checks"])
        self.assertTrue(result["temporary_home"])
        self.assertFalse(result["actual_owner_mac_commissioned"])
        self.assertFalse(result["provider_calls"])
        self.assertFalse(result["production_ready"])

    def test_managed_workflow_lifecycle_real_private_socket(self):
        import os,socket,subprocess,sys,time
        import workflow_lifecycle as lifecycle
        with tempfile.TemporaryDirectory(prefix="dw-",dir="/tmp") as tmp:
            root=Path(tmp)/".local/share/dvir-agent-gateway"
            with socket.socket() as probe:
                probe.bind(("127.0.0.1",0))
                port=probe.getsockname()[1]
            env={"HOME":tmp,"PATH":os.defpath,"PYTHONNOUSERSITE":"1","PYTHONDONTWRITEBYTECODE":"1"}
            script="import sys,workflow_lifecycle as w;w.PORT=int(sys.argv[1]);w.worker('synthetic-instance')"
            with mock.patch.object(lifecycle.runtime,"ROOT",root),mock.patch.object(lifecycle,"PORT",port):
                self.assertEqual(lifecycle.request(root,"status")["state"],"not_running")
                self.assertFalse(root.exists())
                proc=subprocess.Popen([sys.executable,"-s","-c",script,str(port)],cwd=Path(lifecycle.__file__).parent,
                    env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                try:
                    for _ in range(100):
                        if proc.poll() is not None:self.fail("Managed worker exited early")
                        state=lifecycle.request(root,"status")
                        if state["state"]=="running":break
                        time.sleep(.05)
                    else:self.fail("Managed worker did not start")
                    self.assertEqual(state["instance"],"synthetic-instance")
                    self.assertEqual(lifecycle.control_path(root).lstat().st_mode&0o777,0o600)
                    self.assertTrue(lifecycle.health()["dashboard_responding"])
                    import commissioning_acceptance as acceptance
                    with mock.patch.object(acceptance.commissioning_preflight,"assess",return_value={"blocking_checks":0}):
                        report=acceptance.assess_acceptance()
                    checks={c["name"]:c["state"] for c in report["checks"]}
                    self.assertEqual(checks["managed_instance"],"passed")
                    self.assertEqual(checks["landing_page"],"passed")
                    self.assertEqual(checks["snapshot_contract"],"passed")
                    self.assertEqual(checks["evidence_ledger_readable"],"not_verified")
                    self.assertFalse(report["production_ready"])
                    self.assertNotIn("synthetic-instance",str(report))
                    self.assertEqual(lifecycle.start()["instance"],"synthetic-instance")
                    self.assertEqual(lifecycle.stop()["state"],"not_running")
                    self.assertEqual(proc.wait(timeout=5),0)
                    self.assertFalse(lifecycle.control_path(root).exists())
                    self.assertFalse(lifecycle.health()["dashboard_responding"])
                    lifecycle.control_path(root).write_text("unrelated file")
                    with self.assertRaises(ValueError):lifecycle.request(root,"stop")
                    self.assertEqual(lifecycle.control_path(root).read_text(),"unrelated file")
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        try:proc.wait(timeout=5)
                        except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)

    def test_release_manager_stages_exact_git_commits_and_rolls_back_selection(self):
        import os,subprocess
        import release_manager as releases
        with tempfile.TemporaryDirectory(prefix="release-test-") as tmp:
            root=Path(tmp)/"state"
            root.mkdir(mode=0o700)
            repo=Path(tmp)/"repo"
            repo.mkdir()
            def git(*args):
                return subprocess.run(["/usr/bin/git","-C",str(repo),*args],check=True,
                    capture_output=True,text=True).stdout.strip()
            git("init")
            git("config","user.name","Synthetic fixture")
            git("config","user.email","fixture@example.invalid")
            git("config","commit.gpgsign","false")
            git("remote","add","origin","https://github.com/MeiRR17/Dvir-Core.git")
            gateway=repo/"gateway"
            gateway.mkdir()
            (gateway/"workflow_lifecycle.py").write_text("# synthetic lifecycle")
            (gateway/"commissioning_smoke.py").write_text('print(\'{"state":"synthetic_smoke_passed","provider_calls":false}\')')
            (gateway/"dashboard.py").write_text("# one")
            git("add","gateway")
            git("commit","-m","one")
            first=git("rev-parse","HEAD")
            (gateway/"dashboard.py").write_text("# two")
            git("add","gateway")
            git("commit","-m","two")
            second=git("rev-parse","HEAD")
            git("update-ref",releases.REF,second)
            self.assertEqual(releases.stage(root,repo,first)["state"],"staged")
            self.assertEqual(releases.stage(root,repo,first)["state"],"already_staged")
            self.assertEqual(releases.stage(root,repo,second)["state"],"staged")
            self.assertEqual(releases.switch(root,first)["active"],first)
            self.assertEqual(releases.switch(root,second)["previous"],first)
            with mock.patch.object(releases.lifecycle,"request",return_value={"state":"running"}):
                with self.assertRaises(ValueError):releases.switch(root,rollback=True)
            rollback=releases.switch(root,rollback=True)
            self.assertEqual(rollback["active"],first)
            self.assertFalse(rollback["data_rollback_performed"])
            directory=releases.release_root(root)
            (directory/second/"gateway/dashboard.py").write_text("# tampered")
            with self.assertRaises(ValueError):releases.switch(root,second)
            self.assertEqual(releases.selection(directory)["active"],first)
            (gateway/"unsafe").symlink_to("/etc/passwd")
            git("add","gateway")
            git("commit","-m","unsafe")
            third=git("rev-parse","HEAD")
            git("update-ref",releases.REF,third)
            with self.assertRaises(ValueError):releases.stage(root,repo,third)
            self.assertFalse((directory/third).exists())
            self.assertEqual(git("status","--porcelain"),"")

    def test_workflow_backup_recovers_isolated_and_rejects_tampering(self):
        import os,json,zipfile,sqlite3
        import workflow_backup as backup
        with tempfile.TemporaryDirectory(prefix="backup-test-") as tmp:
            base=Path(tmp)
            root=base/"active"
            root.mkdir(mode=0o700)
            with mock.patch.object(dashboard.r,"ROOT",root):
                plan=plans.plan_create({"goal":"Synthetic backup","steps":[
                    {"id":"backup-a","action":"Test","dependencies":[],
                     "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
                    "fixture-planner","Dvir-Core")
            (root/"evidence-artifacts").mkdir(mode=0o700)
            store=EvidenceStore(root/"evidence.sqlite")
            record=archive_png(root/"evidence-artifacts",store,"backup-run","backup-a",PNG,
                               owner_approved=True,project="Dvir-Core",plan_id=plan["plan_id"])
            (root/"evidence.sqlite").chmod(0o600)
            (root/"billing-attestation.json").write_text("synthetic excluded configuration")
            path=base/"backup.zip"
            result=backup.create(root,path)
            self.assertEqual(result["state"],"consistent")
            self.assertEqual(result["files"],3)
            self.assertEqual(path.stat().st_mode&0o777,0o600)
            with zipfile.ZipFile(path) as z:
                self.assertNotIn("data/billing-attestation.json",z.namelist())
                members={name:z.read(name) for name in z.namelist()}
            restored=base/"recovered"
            self.assertEqual(backup.recover(path,restored,root)["state"],"recovered_isolated")
            self.assertEqual((restored/"evidence-artifacts"/record["artifact"]["path"]).read_bytes(),PNG)
            self.assertEqual(plans.read(restored/"plans"/(plan["plan_id"]+".json"))["status"],"draft")
            self.assertFalse((restored/"billing-attestation.json").exists())
            self.assertTrue((root/"billing-attestation.json").exists())
            with self.assertRaises((ValueError,OSError)):backup.create(root,path)
            with self.assertRaises(ValueError):backup.recover(path,restored,root)
            with self.assertRaises(ValueError):backup.recover(path,root/"inside",root)
            bad=base/"bad.zip"
            member=next(k for k in members if k.startswith("data/evidence-artifacts/"))
            members[member]=b"x"*len(members[member])
            with zipfile.ZipFile(bad,"w") as z:
                for name,data in members.items():z.writestr(name,data)
            bad.chmod(0o600)
            with self.assertRaises(ValueError):backup.recover(bad,base/"bad-recovery",root)
            self.assertFalse((base/"bad-recovery").exists())
            with mock.patch.object(backup.workflow_lifecycle,"request",return_value={"state":"running"}):
                with self.assertRaises(ValueError):backup.create(root,base/"running.zip")
            (root/"evidence.sqlite-wal").touch()
            with self.assertRaises(ValueError):backup.create(root,base/"wal.zip")

    def test_system_diagnostics_observes_metadata_without_mutating_state(self):
        import json
        from system_diagnostics import diagnostics
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"state"
            with mock.patch.dict(dashboard.r.os.environ,{},clear=True):
                first=diagnostics(root,Path(tmp))
                self.assertFalse(root.exists())
                self.assertEqual(first["storage"]["state"],"unavailable")
                root.mkdir(mode=0o700)
                (root/"evidence.sqlite").write_bytes(b"synthetic not a database")
                (root/"evidence.sqlite").chmod(0o600)
                (root/"handoffs.sqlite").symlink_to(root/"outside")
                release=root/"workflow-releases"
                release.mkdir(mode=0o700)
                (release/"selection.json").write_text(json.dumps({"active":"a"*40,"previous":"b"*40}))
                (release/"selection.json").chmod(0o600)
                result=diagnostics(root,release/("a"*40)/"gateway")
                self.assertEqual(result["storage"]["state"],"observed")
                ledgers={item["name"]:item for item in result["ledgers"]}
                self.assertEqual(ledgers["evidence.sqlite"]["state"],"present")
                self.assertFalse(ledgers["evidence.sqlite"]["sqlite_integrity_checked"])
                self.assertEqual(ledgers["handoffs.sqlite"]["state"],"unsafe")
                self.assertEqual(result["release"]["selected"],"a"*40)
                self.assertEqual(result["release"]["loaded_candidate"],"a"*40)
                self.assertFalse(result["release"]["tree_integrity_rechecked"])
                self.assertFalse(result["backup"]["verified"])
                self.assertFalse(result["provider_calls"])
                self.assertFalse(result["state_modified"])
                self.assertNotIn(str(root),json.dumps(result))
                self.assertFalse((root/"outside").exists())

    def test_commissioning_acceptance_distinguishes_missing_and_synthetic_checks(self):
        import commissioning_acceptance as acceptance
        with mock.patch.object(acceptance.commissioning_preflight,"assess",return_value={"blocking_checks":0}), \
             mock.patch.object(acceptance.lifecycle,"request",return_value={"state":"not_running"}), \
             mock.patch.object(acceptance.commissioning_smoke,"run_smoke",return_value={"state":"synthetic_smoke_passed"}) as smoke:
            report=acceptance.assess_acceptance()
            smoke.assert_not_called()
            checks={c["name"]:c["state"] for c in report["checks"]}
            self.assertEqual(checks["isolated_end_to_end"],"not_requested")
            self.assertEqual(checks["managed_instance"],"not_running")
            self.assertFalse(report["local_observations_passed"])
            report=acceptance.assess_acceptance(include_smoke=True)
            smoke.assert_called_once()
            checks={c["name"]:c["state"] for c in report["checks"]}
            self.assertEqual(checks["isolated_end_to_end"],"passed")
            self.assertEqual(checks["snapshot_contract"],"not_verified")
            self.assertFalse(report["production_ready"])
            self.assertFalse(report["actual_owner_identity_verified"])
            self.assertFalse(report["merge_authorized"])
            self.assertFalse(report["owner_data_workflow_executed"])

    def test_release_manager_stages_actual_gateway_and_runs_real_smoke(self):
        import subprocess,shutil,os,socket,sys,json,re
        import release_manager as releases
        source=Path(releases.__file__).resolve().parent
        with tempfile.TemporaryDirectory(prefix="dw-rel-",dir="/tmp") as tmp:
            base=Path(tmp)
            root=base/".local/share/dvir-agent-gateway"
            root.mkdir(mode=0o700,parents=True)
            repo=base/"repo"
            repo.mkdir()
            def git(*args):
                return subprocess.run(["/usr/bin/git","-C",str(repo),*args],check=True,
                    capture_output=True,text=True).stdout.strip()
            git("init")
            git("config","user.name","Synthetic fixture")
            git("config","user.email","fixture@example.invalid")
            git("config","commit.gpgsign","false")
            git("remote","add","origin","https://github.com/MeiRR17/Dvir-Core.git")
            gateway=repo/"gateway"
            gateway.mkdir()
            for path in sorted(source.glob("*.py")):
                if path.is_file() and not path.is_symlink():
                    shutil.copyfile(path,gateway/path.name)
            git("add","gateway")
            git("commit","-m","actual gateway source, isolated test repository")
            commit=git("rev-parse","HEAD")
            git("update-ref",releases.REF,commit)
            staged=releases.stage(root,repo,commit)
            self.assertEqual(staged["state"],"staged")
            self.assertTrue(staged["smoke_passed"])
            self.assertFalse(staged["activated"])
            directory=releases.release_root(root)
            verified=releases.verify(directory,commit)
            self.assertEqual((verified/"gateway/commissioning_smoke.py").read_bytes(),
                             (source/"commissioning_smoke.py").read_bytes())
            self.assertEqual(releases.switch(root,commit)["active"],commit)
            self.assertEqual(releases.selection(directory)["active"],commit)
            self.assertFalse((root/"evidence.sqlite").exists())
            self.assertFalse((root/"plans").exists())
            self.assertEqual(git("status","--porcelain"),"")
            # Test the real selected release, not a substituted smoke script.
            # Never start or stop an unrelated listener occupying the fixed port.
            with socket.socket() as probe:
                try:probe.bind(("127.0.0.1",18766))
                except OSError:self.skipTest("Fixed dashboard port already occupied")
            env={"HOME":tmp,"PATH":os.defpath,"PYTHONDONTWRITEBYTECODE":"1","PYTHONNOUSERSITE":"1"}
            def command(script,*args):
                completed=subprocess.run([sys.executable,"-B","-s",str(source/script),*args],
                    cwd=source,env=env,capture_output=True,text=True,timeout=35,check=True)
                return json.loads(completed.stdout)
            try:
                started=command("release_manager.py","start-selected")
                self.assertEqual(started["commit"],commit)
                self.assertEqual(started["lifecycle"]["state"],"running")
                self.assertTrue(command("workflow_lifecycle.py","health")["dashboard_responding"])
                with closing(http.client.HTTPConnection("127.0.0.1",18766,timeout=5)) as conn:
                    conn.request("GET","/")
                    response=conn.getresponse()
                    self.assertEqual(response.status,200)
                    token=re.search(rb'const token="([A-Za-z0-9_-]+)"',response.read()).group(1).decode()
                    conn.request("GET","/system-diagnostics",headers={"X-CSRF":token})
                    response=conn.getresponse()
                    self.assertEqual(response.status,200)
                    report=json.loads(response.read())
                self.assertEqual(report["release"]["selected"],commit)
                self.assertEqual(report["release"]["loaded_candidate"],commit)
                self.assertFalse(report["production_ready"])
                self.assertFalse((root/"evidence.sqlite").exists())
            finally:
                if (root/"workflow-control.sock").exists():
                    self.assertEqual(command("workflow_lifecycle.py","stop")["state"],"not_running")
            self.assertFalse((root/"workflow-control.sock").exists())
            self.assertEqual(releases.verify(directory,commit),verified)
            self.assertFalse((root/"evidence.sqlite").exists())
            self.assertEqual(git("status","--porcelain"),"")

    def test_candidate_verification_rejects_dirty_and_wrong_checkout(self):
        import subprocess
        import commissioning_candidate as candidate
        with tempfile.TemporaryDirectory(prefix="candidate-test-") as tmp:
            repo=Path(tmp)
            def git(*args):
                return subprocess.run(["/usr/bin/git","-C",str(repo),*args],check=True,
                    capture_output=True,text=True).stdout.strip()
            git("init")
            git("config","user.name","Synthetic fixture")
            git("config","user.email","fixture@example.invalid")
            git("config","commit.gpgsign","false")
            git("remote","add","origin","https://github.com/MeiRR17/Dvir-Core.git")
            gateway=repo/"gateway"
            gateway.mkdir()
            (gateway/"dashboard.py").write_text("# synthetic source")
            (repo/".gitignore").write_text("__pycache__/\n")
            git("add",".")
            git("commit","-m","candidate")
            commit=git("rev-parse","HEAD")
            git("update-ref",candidate.REF,commit)
            with mock.patch.object(candidate.commissioning_preflight,"assess",return_value={"blocking_checks":0}), \
                 mock.patch.object(candidate.commissioning_smoke,"run_smoke",return_value={"state":"synthetic_smoke_passed"}) as smoke:
                report=candidate.candidate_report(repo,commit,run_smoke=True)
                self.assertTrue(report["local_candidate_checks_passed"])
                self.assertFalse(report["production_ready"])
                self.assertFalse(report["ci_verified"])
                self.assertFalse(report["installation_performed"])
                smoke.assert_called_once()
                (gateway/"unexpected.py").write_text("# unexpected")
                self.assertFalse(candidate.candidate_report(repo,commit,run_smoke=True)["local_candidate_checks_passed"])
                (gateway/"unexpected.py").unlink()
                cache=gateway/"__pycache__"
                cache.mkdir()
                (cache/"unexpected.pyc").write_bytes(b"synthetic")
                self.assertFalse(candidate.candidate_report(repo,commit,run_smoke=True)["local_candidate_checks_passed"])
                (cache/"unexpected.pyc").unlink()
                cache.rmdir()
                (gateway/"dashboard.py").write_text("# changed")
                self.assertFalse(candidate.candidate_report(repo,commit,run_smoke=True)["local_candidate_checks_passed"])
                self.assertFalse(candidate.candidate_report(repo,"0"*40,run_smoke=True)["local_candidate_checks_passed"])
                smoke.assert_called_once()

    def test_macos_launcher_syntax_and_review_gate(self):
        import subprocess,sys
        path=Path(dashboard.__file__).with_name("macos_candidate_check.sh")
        if not path.is_file():
            self.skipTest("Launcher absent in staged Python-only synthetic fixture")
        def run(*args):
            return subprocess.run(["/bin/bash",*args],capture_output=True,text=True,timeout=5)
        self.assertEqual(run("-n",str(path)).returncode,0)
        help_result=run(str(path),"--help")
        self.assertEqual(help_result.returncode,0)
        self.assertIn("--full-regression",help_result.stdout)
        self.assertEqual(run(str(path),"--reviewed-sha","wrong","--full-regression").returncode,2)
        self.assertEqual(run(str(path),"--reviewed-sha","cc0cad10ce8b3d4e6e2e1500bcbfbc41223cb691","--unknown").returncode,2)
        if sys.platform!="darwin":
            self.assertEqual(run(str(path),"--reviewed-sha","cc0cad10ce8b3d4e6e2e1500bcbfbc41223cb691","--full-regression").returncode,1)
        # Compile the embedded reporting program without running any network operations.
        embedded=path.read_text().split("<<'PY'\n",1)[1].split("\nPY\n",1)[0]
        compile(embedded,"<macos-regression-report>","exec")

    def test_screenshot_bundle_validates_exact_run_and_rejects_tampering(self):
        import hashlib,json,struct,zipfile
        import screenshot_bundle as bundle
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"screenshots.zip"
            commit="a"*40
            image=b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"+struct.pack(">II",2,3)
            identity={"classification":"synthetic_ci_fixture","owner_data":False,
                      "commit_sha":commit,"workflow_run_id":"123"}
            entries={name:{"filename":name,"width":2,"height":3,"byte_length":len(image),
                           "sha256":hashlib.sha256(image).hexdigest()} for name in bundle.IMAGES}
            def write(*,tamper=False,extra=False,version=2):
                selected=bundle.IMAGES if version==2 else bundle.LEGACY_IMAGES
                with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_DEFLATED) as z:
                    for name in selected:
                        z.writestr(name,image+b"x" if tamper and name=="dashboard-synthetic.png" else image)
                    z.writestr("manifest.json",json.dumps(dict(identity,**entries["dashboard-synthetic.png"])))
                    z.writestr("workspace-previews.json",json.dumps(dict(identity,schema_version=version,images=[
                        entry for name,entry in entries.items() if name in selected and name!="dashboard-synthetic.png"])))
                    if extra:z.writestr("unexpected.txt","synthetic")
            write()
            report=bundle.inspect(path,commit,"123",hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(len(report["images"]),8)
            self.assertEqual(report["bundle_schema_version"],2)
            self.assertTrue(report["expected_archive_digest_matched"])
            self.assertFalse(report["png_decoding_verified"])
            self.assertFalse(report["authenticity_independently_verified"])
            for args in ((commit,"124"),("b"*40,"123"),(commit,"123","0"*64)):
                with self.assertRaises(ValueError):bundle.inspect(path,*args)
            write(tamper=True)
            with self.assertRaises(ValueError):bundle.inspect(path,commit,"123")
            write(extra=True)
            with self.assertRaises(ValueError):bundle.inspect(path,commit,"123")
            write(version=1)
            legacy=bundle.inspect(path,commit,"123")
            self.assertEqual(legacy["bundle_schema_version"],1)
            self.assertEqual(len(legacy["images"]),4)

    def test_visual_history_distinguishes_new_missing_and_changed_captures(self):
        from visual_history import compare
        def image(name,digest,width=1440,height=900):
            return {"filename":name,"sha256":digest*64,"width":width,"height":height}
        def report(run,images):
            return {"state":"consistent","workflow_run_id":str(run),"commit":"a"*40,
                    "archive_sha256":"b"*64,"expected_archive_digest_matched":True,"images":images}
        older=report(123,[image("same.png","a"),image("changed.png","b"),
                          image("resized.png","c"),image("missing.png","d")])
        newer=report(124,[image("same.png","a"),image("changed.png","e"),
                          image("resized.png","f",390),image("new.png","a")])
        result=compare(older,newer)
        states={r["filename"]:r["state"] for r in result["captures"]}
        self.assertEqual(states,{"same.png":"identical_bytes","changed.png":"bytes_changed",
            "resized.png":"dimensions_and_bytes_changed","missing.png":"not_captured_in_newer",
            "new.png":"newly_captured"})
        self.assertEqual(result["shared_captures"],3)
        self.assertTrue(result["both_expected_archive_digests_matched"])
        self.assertFalse(result["improvement_verified"])
        self.assertFalse(result["fixture_equivalence_verified"])
        self.assertFalse(result["absence_proves_feature_removal"])
        with self.assertRaises(ValueError):compare(newer,older)
        with self.assertRaises(ValueError):compare(older,older)
        with self.assertRaises(ValueError):compare(older,dict(newer,state="rejected"))

    def test_visual_comparison_offline_html_from_verified_archives(self):
        import hashlib,json,struct,zipfile
        import screenshot_bundle as bundle
        import visual_comparison as visual
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            commit="a"*40
            image=b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"+struct.pack(">II",2,3)
            def create(run,version):
                path=root/(str(run)+".zip")
                names=bundle.LEGACY_IMAGES if version==1 else bundle.IMAGES
                identity={"classification":"synthetic_ci_fixture","owner_data":False,
                          "commit_sha":commit,"workflow_run_id":str(run)}
                entries={name:{"filename":name,"width":2,"height":3,"byte_length":len(image),
                               "sha256":hashlib.sha256(image).hexdigest()} for name in names}
                with zipfile.ZipFile(path,"w") as z:
                    for name in names:z.writestr(name,image)
                    z.writestr("manifest.json",json.dumps(dict(identity,**entries["dashboard-synthetic.png"])))
                    z.writestr("workspace-previews.json",json.dumps(dict(identity,schema_version=version,images=[
                        entry for name,entry in entries.items() if name!="dashboard-synthetic.png"])))
                return path,bundle.inspect(path,commit,str(run),hashlib.sha256(path.read_bytes()).hexdigest())
            older,a=create(123,1)
            newer,b=create(124,2)
            data=visual.build(older,newer,a,b)
            self.assertEqual(data.count(b"data:image/png;base64,"),12)
            self.assertEqual(data.count(b'class="missing"'),4)
            self.assertIn(b"default-src 'none'",data)
            self.assertNotIn(b"<script",data)
            output=root/"comparison.html"
            visual.save(output,data)
            self.assertEqual(output.read_bytes(),data)
            with self.assertRaises(FileExistsError):visual.save(output,b"replacement")
            with self.assertRaises(ValueError):visual.build(older,newer,dict(a,expected_archive_digest_matched=False),b)
            newer.write_bytes(newer.read_bytes()+b"changed")
            with self.assertRaises(ValueError):visual.build(older,newer,a,b)

    def test_corrupt_ledger_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "evidence.sqlite"
            path.write_text("not a database")
            self.assertEqual(evidence_snapshot(path), {"state":"unavailable","records":[]})


class DashboardGalleryHTTPTests(unittest.TestCase):
    """Real loopback HTTP requests; temporary synthetic evidence only."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        archive = self.root / "evidence-artifacts"
        archive.mkdir(mode=0o700)
        self.db = self.root / "evidence.sqlite"
        self.record = archive_png(archive, EvidenceStore(self.db),
                                  "run", "step", PNG, owner_approved=True)
        self.target = archive / self.record["artifact"]["path"]
        self.path = "/evidence-image?" + urlencode({
            "run": "run", "id": self.record["evidence_id"]})
        patch = mock.patch.object(dashboard.r, "ROOT", self.root)
        patch.start()
        self.addCleanup(patch.stop)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), dashboard.Handler)
        self.addCleanup(server.server_close)
        self.port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)

    def request(self, path=None, token=True, host=None):
        headers = {"Host": host or f"127.0.0.1:{self.port}"}
        if token is True:
            headers["X-CSRF"] = dashboard.TOKEN
        elif isinstance(token, str):
            headers["X-CSRF"] = token
        with closing(http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)) as conn:
            conn.request("GET", self.path if path is None else path, headers=headers)
            res = conn.getresponse()
            return res.status, dict(res.getheaders()), res.read()

    def test_menu_summary_uses_shared_snapshot_and_hides_details(self):
        import json
        data={"project_overview":[{"project":"private-name","running":2,
              "blocked_plans":1,"recent_screenshots":3}],
              "quality_gates":{"projects":[{"counts":{"blocker":4}}]},
              "evidence":{"state":"available"},"secret":"not-public"}
        with mock.patch.object(dashboard,"snapshot",return_value=data):
            status,headers,body=self.request(path="/menu-summary",token=False)
            self.assertEqual(status,200)
            self.assertEqual(headers["Cache-Control"],"no-store")
            summary=json.loads(body)
            self.assertEqual(summary,{"schema_version":1,"service":"dvir-workflow",
                "projects":1,"running_steps":2,"blocked_plans":1,"quality_blockers":4,
                "evidence_state":"available","recent_screenshots":3,
                "coverage":"bounded_snapshot","execution_authorized":False})
            self.assertEqual(self.request(path="/menu-summary",host="other.invalid")[0],403)
            data["evidence"]["state"]="unavailable"
            data["project_overview"][0]["recent_screenshots"]=None
            self.assertIsNone(json.loads(self.request(path="/menu-summary")[2])["recent_screenshots"])
        with mock.patch.object(dashboard,"snapshot",side_effect=OSError("private path")):
            status,_,body=self.request(path="/menu-summary")
            self.assertEqual((status,body),(503,b"Summary unavailable"))

    def test_registered_image_served_through_http(self):
        metadata = evidence_snapshot(self.db)["records"][0]
        self.assertTrue(metadata["screenshot_registered"])
        self.assertEqual(metadata["evidence_id"], self.record["evidence_id"])
        status, headers, body = self.request()
        self.assertEqual((status, body), (200, PNG))
        self.assertEqual(headers["Content-Type"], "image/png")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])

    def test_missing_or_invalid_token_denied(self):
        for token in (False, "wrong"):
            with self.subTest(token=token):
                self.assertEqual(self.request(token=token)[0], 403)

    def test_nonlocal_host_denied(self):
        self.assertEqual(self.request(host="example.invalid")[0], 403)

    def test_invalid_queries_denied(self):
        for path in (self.path + "&id=duplicate", self.path + "&extra=1",
                     "/evidence-image?run=..&id=x", "/evidence-image?run=run",
                     self.path.replace("run=run", "run=other")):
            with self.subTest(path=path):
                self.assertEqual(self.request(path=path)[0], 404)

    def test_tampered_image_not_served(self):
        self.target.write_bytes(PNG[:-1] + bytes([PNG[-1] ^ 1]))
        status, headers, body = self.request()
        self.assertEqual(status, 404)
        self.assertEqual(body, b"Image unavailable")
        self.assertEqual(headers["Content-Type"], "text/plain")

    def test_missing_image_not_served(self):
        self.target.unlink()
        self.assertEqual(self.request()[0], 404)

if __name__ == "__main__":
    unittest.main()
