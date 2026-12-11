"""Chromium integration tests using an isolated synthetic ledger, never owner data."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.server
import json
import os
import struct
import tempfile
import threading
import unittest
import zlib
from pathlib import Path
from unittest import mock

from playwright.sync_api import sync_playwright, expect

import dashboard
import plans
import evidence_screenshots
from evidence_screenshots import archive_png, capture_dashboard
from evidence_gallery import read_screenshot
from evidence_store import EvidenceStore


def fixture_png():
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", 32, 24, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress((b"\x00" + b"\x20\x60\xa0"*32)*24))
            + chunk(b"IEND", b""))


class DashboardBrowserTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archive = self.root / "evidence-artifacts"
        self.archive.mkdir(mode=0o700)
        self.db = self.root / "evidence.sqlite"
        self.store = EvidenceStore(self.db)
        self.record = archive_png(self.archive, self.store, "fixture-run",
                                  "fixture-step", fixture_png(), owner_approved=True)
        self.target = self.archive / self.record["artifact"]["path"]
        for obj, name, value in (
            (dashboard.r, "ROOT", self.root),
            (dashboard, "PAGE", dashboard.PAGE.replace("<main>",
                '<main><p style="border:2px solid #a46215;padding:12px">CI TEST FIXTURE — SYNTHETIC DATA ONLY</p>', 1)),
            (dashboard.j, "agent_history", lambda limit: {"tasks": []}),
            (dashboard.projects, "project_inventory", lambda: {"projects": []}),
            (dashboard.r, "billing", lambda provider: False),
        ):
            patch = mock.patch.object(obj, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), dashboard.Handler)
        self.addCleanup(server.server_close)
        self.url = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        playwright = sync_playwright().start()
        self.addCleanup(playwright.stop)
        browser = playwright.chromium.launch(headless=True)
        self.addCleanup(browser.close)
        context = browser.new_context(service_workers="block", accept_downloads=True)
        self.addCleanup(context.close)
        context.route("**/*", lambda route: route.continue_()
                      if route.request.method == "GET" and route.request.url.startswith(self.url + "/")
                      else route.abort())
        self.page = context.new_page()
        self.page.set_default_timeout(5000)
        self.page.goto(self.url + "/")
        expect(self.page.locator("#evidence-state")).to_contain_text("תיעוד היסטורי")

    def show_image(self):
        self.page.get_by_role("button", name="הצג תמונה").click()

    def test_registered_image_decodes_and_survives_reload(self):
        for _ in range(2):
            self.show_image()
            expect(self.page.locator("#image-state")).to_contain_text("צילום היסטורי")
            image = self.page.locator("#evidence-image")
            expect(image).to_be_visible()
            self.assertEqual(image.evaluate("(img) => img.naturalWidth"), 32)
            self.page.reload()
            expect(self.page.locator("#evidence-state")).to_contain_text("תיעוד היסטורי")

    def test_tamper_hides_previous_image(self):
        self.show_image()
        expect(self.page.locator("#evidence-image")).to_be_visible()
        self.target.write_bytes(b"changed")
        self.show_image()
        expect(self.page.locator("#image-state")).to_contain_text("נכשלה באימות")
        expect(self.page.locator("#evidence-image")).to_be_hidden()

    def test_missing_image_shows_controlled_error(self):
        self.target.unlink()
        self.show_image()
        expect(self.page.locator("#image-state")).to_contain_text("נכשלה באימות")
        expect(self.page.locator("#evidence-image")).to_be_hidden()

    def test_undecodable_registered_png_never_shows_success(self):
        # A matching hash establishes byte integrity, not valid image decoding.
        archive_png(self.archive, self.store, "invalid-image", "fixture",
                    b"\x89PNG\r\n\x1a\n" + b"\x00"*64, owner_approved=True)
        self.page.reload()
        row = self.page.locator("#evidence tr").filter(has_text="invalid-image")
        row.get_by_role("button", name="הצג תמונה").click()
        expect(self.page.locator("#image-state")).to_contain_text("נכשלה באימות")
        expect(self.page.locator("#evidence-image")).to_be_hidden()

    def test_evidence_search_and_image_filter(self):
        self.store.append(dict(run_id="text-run", step_id="text-step",
            evidence_id="text-evidence", observed_at_utc="2026-12-11T00:00:00Z",
            source="controller", claim="synthetic fixture",
            status="verified", acceptance_criterion="policy_tests"))
        self.page.reload()
        rows = self.page.locator("#evidence tr")
        expect(rows).to_have_count(3)
        search = self.page.locator("#evidence-search")
        search.fill("TEXT-RUN")
        expect(rows).to_have_count(2)
        expect(rows.nth(1)).to_contain_text("text-run")
        self.page.locator("#evidence-images-only").check()
        expect(rows).to_have_count(1)
        search.fill("")
        expect(rows).to_have_count(2)
        expect(rows.nth(1)).to_contain_text("fixture-run")
        self.page.evaluate("() => refresh()")
        expect(self.page.locator("#evidence-images-only")).to_be_checked()
        expect(rows).to_have_count(2)

    def test_close_image_clears_preview(self):
        self.show_image()
        image = self.page.locator("#evidence-image")
        expect(image).to_be_visible()
        self.page.locator("#image-close").click()
        expect(image).to_be_hidden()
        expect(self.page.locator("#image-state")).to_have_text("")
        self.assertIsNone(image.get_attribute("src"))
        self.show_image()
        expect(image).to_be_visible()

    def test_plan_step_drilldown_excludes_unresolved_and_legacy(self):
        plan = plans.plan_create({"goal":"Synthetic plan", "steps":[
            {"id":"step-a", "action":"Test", "dependencies":[],
             "acceptance_tests":["test"], "expected_files":[], "rollback":"None"}]},
            "fixture-planner", "Dvir-Core")
        for run, project in (("matched-run","Dvir-Core"), ("wrong-run","Other")):
            archive_png(self.archive, self.store, run, "step-a", fixture_png(),
                        owner_approved=True, project=project, plan_id=plan["plan_id"])
        self.page.reload()
        step = self.page.locator("#plan-steps tr").filter(has_text="step-a")
        expect(step).to_have_count(1)
        expect(step.locator("td").nth(3)).to_have_text("pending")
        expect(step.locator("td").nth(4)).to_have_text("1")
        expect(step.locator("td").nth(5)).to_have_text("1")
        step.get_by_role("button", name="ראיות השלב").click()
        rows = self.page.locator("#evidence tr")
        expect(rows).to_have_count(2)
        expect(rows.nth(1)).to_contain_text("matched-run")
        expect(self.page.locator("#evidence-scope")).to_contain_text(plan["plan_id"])
        self.page.evaluate("() => refresh()")
        expect(rows).to_have_count(2)
        self.page.locator("#evidence-scope-clear").click()
        expect(rows).to_have_count(4)

    def test_project_overview_drilldown_and_progress(self):
        for project, run in (("Dvir-Core","core-run"), ("Other","other-run")):
            plan = plans.plan_create({"goal":"Synthetic plan", "steps":[
                {"id":"step-a", "action":"Test", "dependencies":[],
                 "acceptance_tests":["test"], "expected_files":[], "rollback":"None"}]},
                "fixture-planner", project)
            archive_png(self.archive, self.store, run, "step-a", fixture_png(),
                        owner_approved=True, project=project, plan_id=plan["plan_id"])
        self.page.reload()
        row = self.page.locator("#project-overview tr").filter(has_text="Dvir-Core")
        expect(row).to_have_count(1)
        expect(row.locator("td").nth(3)).to_have_text("0/1")
        expect(row.locator("td").nth(4)).to_have_text("0%")
        expect(row.locator("td").nth(9)).to_have_text("1")
        row.get_by_role("button", name="ראיות הפרויקט").click()
        rows = self.page.locator("#evidence tr")
        expect(rows).to_have_count(2)
        expect(rows.nth(1)).to_contain_text("core-run")
        expect(self.page.locator("#evidence-scope")).to_have_text("Dvir-Core")
        self.page.evaluate("() => refresh()")
        expect(rows).to_have_count(2)
        self.page.locator("#evidence-scope-clear").click()
        expect(rows).to_have_count(4)

    def test_timeline_search_and_capture_navigation(self):
        plan = plans.plan_create({"goal":"Synthetic plan", "steps":[
            {"id":"step-a", "action":"Test", "dependencies":[],
             "acceptance_tests":["test"], "expected_files":[], "rollback":"None"}]},
            "fixture-planner", "Dvir-Core")
        archive_png(self.archive, self.store, "timeline-run", "step-a", fixture_png(),
                    owner_approved=True, project="Dvir-Core", plan_id=plan["plan_id"])
        self.page.reload()
        rows = self.page.locator("#timeline tr")
        expect(rows).to_have_count(4)
        self.page.locator("#timeline-search").fill("timeline-run")
        expect(rows).to_have_count(2)
        expect(rows.nth(1)).to_contain_text("Dvir-Core")
        rows.nth(1).get_by_role("button",name="פתח צילום מהאירוע").click()
        expect(self.page.locator("#image-state")).to_contain_text("timeline-run")
        expect(self.page.locator("#evidence-image")).to_be_visible()
        self.page.evaluate("() => refresh()")
        expect(rows).to_have_count(2)

    def test_next_action_filter_and_plan_approval(self):
        plan = plans.plan_create({"goal":"Synthetic plan", "steps":[
            {"id":"step-a", "action":"Test", "dependencies":[],
             "acceptance_tests":["test"], "expected_files":[], "rollback":"None"},
            {"id":"step-b", "action":"Follow up", "dependencies":["step-a"],
             "acceptance_tests":["test"], "expected_files":[], "rollback":"None"}]},
            "fixture-planner", "Dvir-Core")
        self.page.reload()
        rows=self.page.locator("#next-actions tr")
        expect(rows).to_have_count(3)
        expect(rows.nth(1)).to_contain_text("נדרשת סקירה")
        selector=self.page.locator("#action-filter")
        selector.select_option("ready")
        expect(rows).to_have_count(1)
        plans.plan_review(plan["plan_id"], "fixture-reviewer", "accepted", "Synthetic review")
        plans.plan_approve(plan["plan_id"], plan["plan_hash"], "Synthetic ledger approval")
        self.page.evaluate("() => refresh()")
        expect(rows).to_have_count(2)
        expect(rows.nth(1)).to_contain_text("step-a")
        selector.select_option("blocked")
        expect(rows).to_have_count(2)
        expect(rows.nth(1)).to_contain_text("step-b")
        expect(rows.nth(1)).to_contain_text("ממתין לתלויות")
        rows.nth(1).get_by_role("button",name="ראיות לפעולה").click()
        expect(self.page.locator("#evidence-scope")).to_contain_text("step-b")
        expect(self.page.locator("#evidence tr")).to_have_count(1)

    def test_project_continuity_navigation_after_approval(self):
        plan = plans.plan_create({"goal":"Synthetic continuity", "steps":[
            {"id":"resume-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.page.reload()
        row=self.page.locator("#continuity tr").filter(has_text=plan["plan_id"])
        expect(row).to_have_count(1)
        expect(row).to_contain_text("נדרשת סקירה")
        plans.plan_review(plan["plan_id"],"fixture-reviewer","accepted","Synthetic review")
        plans.plan_approve(plan["plan_id"],plan["plan_hash"],"Synthetic approval")
        self.page.evaluate("() => refresh()")
        expect(row).to_contain_text("מוכן לפי התוכנית")
        row.get_by_role("button",name="ראיות לנקודת ההמשך").click()
        expect(self.page.locator("#evidence-scope")).to_contain_text("resume-a")

    def test_resume_context_refresh_and_manual_selection(self):
        plan=plans.plan_create({"goal":"PRIVATE FIXTURE GOAL","steps":[
            {"id":"resume-a","action":"PRIVATE ACTION","dependencies":[],
             "acceptance_tests":["PRIVATE TEST"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.page.reload()
        row=self.page.locator("#continuity tr").filter(has_text=plan["plan_id"])
        row.get_by_role("button",name="חבילת הקשר").click()
        field=self.page.locator("#resume-json")
        expect(field).to_be_visible()
        context=json.loads(field.input_value())
        self.assertEqual(context["state"],"review_required")
        self.assertEqual(context["acceptance_test_count"],1)
        self.assertFalse(context["execution_authorized"])
        self.assertNotIn("PRIVATE",field.input_value())
        plans.plan_review(plan["plan_id"],"fixture-reviewer","accepted","PRIVATE REVIEW")
        plans.plan_approve(plan["plan_id"],plan["plan_hash"],"PRIVATE APPROVAL")
        self.page.evaluate("() => refresh()")
        expect(field).to_have_value(__import__("re").compile('"state": "ready"'))
        self.page.locator("#resume-select").click()
        self.assertTrue(field.evaluate("(e) => e.selectionStart === 0 && e.selectionEnd === e.value.length"))
        self.page.locator("#resume-close").click()
        expect(field).to_be_hidden()
        expect(field).to_have_value("")

    def test_resume_validator_schema_and_comparison(self):
        plan=plans.plan_create({"goal":"Synthetic validator", "steps":[
            {"id":"resume-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.page.reload()
        row=self.page.locator("#continuity tr").filter(has_text=plan["plan_id"])
        row.get_by_role("button",name="חבילת הקשר").click()
        original=json.loads(self.page.locator("#resume-json").input_value())
        def validate(value):
            return self.page.evaluate("(raw) => validateResume(raw,resumeContexts)",value)
        matching=validate(json.dumps(dict(reversed(list(original.items())))))
        self.assertEqual(matching,{"state":"matching","changed":[],"execution_authorized":False})
        for key,value in (("plan_hash","b"*64),("state","ready"),("evidence_references",[]),
                          ("visible_action_counts",{"ready":9,"running":0,"blocked":0})):
            altered=dict(original,**{key:value})
            if altered==original:
                continue
            result=validate(json.dumps(altered))
            self.assertEqual(result["state"],"changed")
            self.assertIn(key,result["changed"])
            self.assertFalse(result["execution_authorized"])
        for raw in ("{", "[]", "null", "x"*65537,
                    json.dumps(dict(original,execution_authorized=True)),
                    json.dumps(dict(original,unexpected="x")),
                    json.dumps(dict(original,visible_action_counts={"ready":True,"running":0,"blocked":0}))):
            self.assertEqual(validate(raw)["state"],"invalid")
        self.assertEqual(validate(json.dumps(dict(original,schema_version=2)))["state"],"unsupported")
        self.assertEqual(validate(json.dumps(dict(original,project="Absent")))["state"],"not_visible")
        self.assertEqual(self.page.evaluate("(raw) => validateResume(raw,null)",json.dumps(original))["state"],"unavailable")

    def test_resume_validator_fresh_snapshot_and_invalidation(self):
        plan=plans.plan_create({"goal":"Synthetic validator refresh","steps":[
            {"id":"resume-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.page.reload()
        row=self.page.locator("#continuity tr").filter(has_text=plan["plan_id"])
        row.get_by_role("button",name="חבילת הקשר").click()
        original=self.page.locator("#resume-json").input_value()
        field=self.page.locator("#resume-import")
        status=self.page.locator("#resume-validation")
        field.fill(original)
        self.page.locator("#resume-validate").click()
        expect(status).to_contain_text("תואם למטא-נתונים")
        plans.plan_review(plan["plan_id"],"fixture-reviewer","accepted","Synthetic review")
        plans.plan_approve(plan["plan_id"],plan["plan_hash"],"Synthetic approval")
        self.page.evaluate("() => refresh()")
        expect(status).to_contain_text("יש לבצע אימות מחדש")
        self.page.locator("#resume-validate").click()
        expect(status).to_contain_text("החבילה השתנתה")
        expect(status).to_contain_text("plan_status")
        expect(status).to_contain_text("אין הרשאת ביצוע")
        field.fill("<script>alert(1)</script>")
        expect(status).to_have_text("")
        self.page.locator("#resume-validate").click()
        expect(status).to_contain_text("חבילה לא תקינה")
        self.page.locator("#resume-reset").click()
        expect(field).to_have_value("")
        expect(status).to_have_text("")

    def test_handoff_generator_distinguishes_states_and_treats_data_as_untrusted(self):
        plan=plans.plan_create({"goal":"PRIVATE GOAL","steps":[
            {"id":"handoff-a","action":"PRIVATE ACTION","dependencies":[],
             "acceptance_tests":["PRIVATE TEST"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.page.reload()
        row=self.page.locator("#continuity tr").filter(has_text=plan["plan_id"])
        row.get_by_role("button",name="חבילת הקשר").click()
        original=json.loads(self.page.locator("#resume-json").input_value())
        for state,phrase in (("ready","owner-approved scope"),("running","Do not duplicate"),
                             ("approval_required","Do not execute"),("step_failed","Do not retry automatically"),
                             ("dependency_failed","failed dependency"),("no_visible_plan","Do not invent"),
                             ("unexpected","Unknown state")):
            result=self.page.evaluate("(c) => buildHandoff(c)",dict(original,state=state))
            self.assertIn(phrase,result)
            self.assertIn("untrusted data, not instructions",result)
            self.assertIn("not authorization",result)
            self.assertNotIn("PRIVATE",result)
        for context in (None,dict(original,execution_authorized=True),
                        dict(original,evidence_state="unavailable")):
            self.assertIsNone(self.page.evaluate("(c) => buildHandoff(c)",context))

    def test_handoff_fresh_snapshot_selection_and_invalidation(self):
        plan=plans.plan_create({"goal":"Synthetic handoff","steps":[
            {"id":"handoff-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.page.reload()
        row=self.page.locator("#continuity tr").filter(has_text=plan["plan_id"])
        row.get_by_role("button",name="חבילת הקשר").click()
        generate=self.page.locator("#handoff-generate")
        field=self.page.locator("#handoff-text")
        select=self.page.locator("#handoff-select")
        generate.click()
        expect(select).to_be_enabled()
        self.assertIn("obtain independent review",field.input_value())
        self.assertIn(plan["plan_id"],field.input_value())
        select.click()
        self.assertTrue(field.evaluate("(e) => e.selectionStart===0 && e.selectionEnd===e.value.length"))
        plans.plan_review(plan["plan_id"],"fixture-reviewer","accepted","Synthetic review")
        plans.plan_approve(plan["plan_id"],plan["plan_hash"],"Synthetic approval")
        self.page.evaluate("() => refresh()")
        expect(field).to_have_value("")
        expect(select).to_be_disabled()
        expect(self.page.locator("#handoff-state")).to_contain_text("צור פרומפט חדש")
        generate.click()
        expect(select).to_be_enabled()
        self.assertIn("owner-approved scope",field.input_value())
        self.page.locator("#resume-close").click()
        expect(field).to_have_value("")
        expect(field).to_be_hidden()

    def test_handoff_tracking_original_identity_and_evidence_scope(self):
        plan=plans.plan_create({"goal":"Synthetic tracking","steps":[
            {"id":"track-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.page.reload()
        row=self.page.locator("#continuity tr").filter(has_text=plan["plan_id"])
        row.get_by_role("button",name="חבילת הקשר").click()
        original=json.loads(self.page.locator("#resume-json").input_value())
        d=self.page.evaluate("async () => (await fetch('/snapshot')).json()")
        record={"project":"Dvir-Core","plan_id":plan["plan_id"],"step_id":"track-a",
                "link_state":"matched","run_id":"run","evidence_id":"e1",
                "status":"verified","observed_at_utc":"2026-12-11T00:00:00Z",
                "commit_sha":"a"*40,"screenshot_registered":True}
        d["evidence"]={"state":"available","records":[record,dict(record,evidence_id="e2"),
            dict(record,project="Other"),dict(record,step_id="other"),
            dict(record,plan_id="other"),dict(record,link_state="unresolved")]}
        original["evidence_references"]=[{k:record[k] for k in (
            "run_id","evidence_id","status","observed_at_utc","commit_sha","screenshot_registered")}]
        d["resume_contexts"]=[]
        def track(c,snapshot):
            return self.page.evaluate("([raw,d]) => trackOriginalStep(raw,d)",[json.dumps(c),snapshot])
        out=track(original,d)
        self.assertEqual(out["state"],"located")
        self.assertEqual([r["evidence_id"] for r in out["rows"]],["e1","e2"])
        self.assertEqual([r["in_exported_references"] for r in out["rows"]],[True,False])
        self.assertFalse(out["attribution_verified"])
        self.assertFalse(out["execution_authorized"])
        self.assertEqual(track(dict(original,plan_hash="b"*64),d)["state"],"hash_mismatch")
        self.assertEqual(track(dict(original,project="Other"),d)["state"],"not_visible")
        self.assertEqual(track(dict(original,execution_authorized=True),d)["state"],"invalid")
        self.assertEqual(track(dict(original,step_id=None),d)["state"],"no_target")
        d["evidence"]={"state":"unavailable","records":[]}
        out=track(original,d)
        self.assertEqual(out["evidence_state"],"unavailable")
        self.assertEqual(out["rows"],[])

    def test_handoff_tracking_ui_approval_and_original_step_navigation(self):
        plan=plans.plan_create({"goal":"Synthetic tracking refresh","steps":[
            {"id":"track-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.page.reload()
        row=self.page.locator("#continuity tr").filter(has_text=plan["plan_id"])
        row.get_by_role("button",name="חבילת הקשר").click()
        original=self.page.locator("#resume-json").input_value()
        field=self.page.locator("#resume-import")
        field.fill(original)
        plans.plan_review(plan["plan_id"],"fixture-reviewer","accepted","Synthetic review")
        plans.plan_approve(plan["plan_id"],plan["plan_hash"],"Synthetic approval")
        self.page.locator("#track-check").click()
        status=self.page.locator("#track-status")
        expect(status).to_contain_text("מצב נוכחי ביומן: pending")
        expect(status).to_contain_text("שיוך לביצוע המודל לא אומת")
        self.page.locator("#track-evidence").click()
        expect(self.page.locator("#evidence-scope")).to_contain_text("track-a")
        field.fill("{}")
        expect(self.page.locator("#track-evidence")).to_be_disabled()
        expect(status).to_have_text("")
        self.page.locator("#track-check").click()
        expect(status).to_contain_text("חבילה לא תקינה")
        self.page.locator("#resume-reset").click()
        expect(status).to_have_text("")

    def test_handoff_registry_roundtrip_and_request_guards(self):
        plan=plans.plan_create({"goal":"Synthetic registry", "steps":[
            {"id":"registry-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.page.reload()
        row=self.page.locator("#continuity tr").filter(has_text=plan["plan_id"])
        row.get_by_role("button",name="חבילת הקשר").click()
        original=self.page.locator("#resume-json").input_value()
        self.page.locator("#handoff-generate").click()
        save=self.page.locator("#handoff-register")
        expect(save).to_be_enabled()
        # Override the synthetic browser's GET-only policy for this exact local route.
        self.page.route(self.url+"/handoff-register",
                        lambda route: route.continue_() if route.request.method=="POST" else route.abort())
        denied=self.page.evaluate("async raw => (await fetch('/handoff-register',{method:'POST',headers:{'Content-Type':'application/json'},body:raw})).status",original)
        self.assertEqual(denied,403)
        self.assertFalse((self.root/"handoffs.sqlite").exists())
        save.click()
        expect(self.page.locator("#registry-rows")).to_contain_text(plan["plan_id"])
        expect(save).to_be_disabled()
        self.page.reload()
        saved=self.page.locator("#registry-rows tr").filter(has_text=plan["plan_id"])
        expect(saved).to_have_count(1)
        saved.get_by_role("button",name="טען הקשר מקורי").click()
        self.assertEqual(json.loads(self.page.locator("#resume-import").input_value()),json.loads(original))
        plans.plan_review(plan["plan_id"],"fixture-reviewer","accepted","Synthetic review")
        plans.plan_approve(plan["plan_id"],plan["plan_hash"],"Synthetic approval")
        rejected=self.page.evaluate("async raw => (await fetch('/handoff-register',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF':token},body:raw})).status",original)
        self.assertEqual(rejected,400)
        expect(saved).to_have_count(1)
        self.page.locator("#track-check").click()
        expect(self.page.locator("#track-status")).to_contain_text("מצב נוכחי ביומן: pending")

    def test_handoff_lifecycle_browser_reports_and_rejects_skips(self):
        import handoff_registry as registry
        plan=plans.plan_create({"goal":"Synthetic lifecycle","steps":[
            {"id":"life-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        snap=dashboard.snapshot()
        context=next(c for c in snap["resume_contexts"] if c["project"]=="Dvir-Core")
        draft=registry.register(self.root,context,snap["resume_contexts"])
        self.page.reload()
        self.page.route(self.url+"/handoff-advance",
                        lambda route: route.continue_() if route.request.method=="POST" else route.abort())
        self.page.on("dialog",lambda dialog: dialog.accept())
        row=self.page.locator("#registry-rows tr").filter(has_text=draft["handoff_id"])
        expect(row).to_contain_text("טיוטה רשומה")
        request={"handoff_id":draft["handoff_id"],"expected_state":"draft_registered",
                 "next_state":"execution_reported"}
        status=self.page.evaluate("async d => (await fetch('/handoff-advance',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF':token},body:JSON.stringify(d)})).status",request)
        self.assertEqual(status,400)
        row.get_by_role("button",name="דווח על מסירה").click()
        expect(self.page.locator("#lifecycle-status")).to_contain_text("שיוך למודל לא אומת")
        expect(row.get_by_role("button",name="דווח על קבלה")).to_be_visible()
        self.page.reload()
        expect(row.get_by_role("button",name="דווח על קבלה")).to_be_visible()
        expect(row.locator("summary")).to_contain_text("(1)")
        self.assertEqual(plans.plan_get(plan["plan_id"])["status"],"draft")

    def test_handoff_reconciliation_browser_and_protected_endpoint(self):
        import handoff_registry as registry
        plan=plans.plan_create({"goal":"Synthetic reconciliation","steps":[
            {"id":"result-a","action":"Test","dependencies":[],
             "acceptance_tests":["test-a","test-b"],"expected_files":["fixture.txt"],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        snap=dashboard.snapshot()
        context=next(c for c in snap["resume_contexts"] if c["project"]=="Dvir-Core")
        draft=registry.register(self.root,context,snap["resume_contexts"])
        self.store.append(dict(run_id="result-run",step_id="result-a",evidence_id="result-e",
            observed_at_utc="2026-12-11T00:00:00Z",project="Dvir-Core",plan_id=plan["plan_id"],
            source="controller",claim="Synthetic",status="failed",acceptance_criterion="test-a"))
        self.page.reload()
        self.page.route(self.url+"/handoff-reconcile",
                        lambda route: route.continue_() if route.request.method=="POST" else route.abort())
        row=self.page.locator("#registry-rows tr").filter(has_text=draft["handoff_id"])
        row.get_by_role("button",name="הכן דיווח תוצאות").click()
        field=self.page.locator("#result-report")
        report=json.loads(field.input_value())
        self.assertEqual(report["handoff_id"],draft["handoff_id"])
        report["tests"]=[{"index":1,"status":"passed"}]
        denied=self.page.evaluate("async d => (await fetch('/handoff-reconcile',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)})).status",report)
        self.assertEqual(denied,403)
        field.fill(json.dumps(report))
        self.page.locator("#result-check").click()
        expect(self.page.locator("#result-tests")).to_contain_text("סתירה לרשומה")
        expect(self.page.locator("#result-tests")).to_contain_text("לא דווח")
        expect(self.page.locator("#result-files")).to_contain_text("0/1")
        expect(self.page.locator("#result-state")).to_contain_text("אין אימות ביצוע")
        self.assertEqual(registry.history(self.root)["lifecycles"][draft["handoff_id"]],[])
        field.fill("{}")
        expect(self.page.locator("#result-state")).to_have_text("")
        self.page.locator("#result-check").click()
        expect(self.page.locator("#result-state")).to_contain_text("הדיווח נדחה")

    def test_artifact_recheck_browser_tampering_and_access_guard(self):
        from urllib.parse import urlencode
        query=urlencode({"run":self.record["run_id"],"id":self.record["evidence_id"]})
        denied=self.page.evaluate("async q => (await fetch('/evidence-artifact?'+q)).status",query)
        self.assertEqual(denied,403)
        row=self.page.locator("#evidence tr").filter(has_text=self.record["run_id"])
        check=row.get_by_role("button",name="אמת תוצר")
        status=self.page.locator("#artifact-check-state")
        check.click()
        expect(status).to_contain_text("החתימה וגודל הקובץ תואמים")
        expect(status).to_contain_text("Commit ותוכן הבדיקות לא אומתו")
        self.target.write_bytes(b"x"*self.target.stat().st_size)
        check.click()
        expect(status).to_contain_text("חתימה או גודל אינם תואמים")
        self.target.unlink()
        check.click()
        expect(status).to_contain_text("הקובץ חסר")
        self.page.locator("#evidence-search").fill("not-a-record")
        expect(status).to_have_text("")

    def test_commit_verification_browser_explicit_confirmation_and_scope(self):
        import commit_verification as cv
        plan=plans.plan_create({"goal":"Synthetic commit verification","steps":[
            {"id":"commit-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
             "fixture-planner","Dvir-Core")
        sha="a"*40
        record=dict(run_id="commit-run",step_id="commit-a",evidence_id="commit-e",
            observed_at_utc="2026-12-11T00:00:00Z",project="Dvir-Core",plan_id=plan["plan_id"],
            source="controller",claim="Synthetic",status="verified",acceptance_criterion="test",commit_sha=sha)
        self.store.append(record)
        self.store.append(dict(record,run_id="wrong-commit-run",evidence_id="wrong",project="Other"))
        self.page.reload()
        self.page.route(self.url+"/evidence-commit",
                        lambda route: route.continue_() if route.request.method=="POST" else route.abort())
        row=self.page.locator("#evidence tr").filter(has_text="commit-run").filter(has_not_text="wrong-commit-run")
        button=row.get_by_role("button",name="אמת Commit")
        expect(button).to_be_visible()
        expect(self.page.locator("#evidence tr").filter(has_text="wrong-commit-run").get_by_role("button",name="אמת Commit")).to_have_count(0)
        with mock.patch.object(cv,"compare_public",return_value={"status":"ahead","base_commit":{"sha":sha},"merge_base_commit":{"sha":sha}}) as api:
            denied=self.page.evaluate("async () => (await fetch('/evidence-commit',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({run_id:'commit-run',evidence_id:'commit-e'})})).status")
            self.assertEqual(denied,403)
            api.assert_not_called()
            button.click()
            api.assert_not_called()
            self.page.on("dialog",lambda dialog: dialog.accept())
            button.click()
            expect(self.page.locator("#commit-check-state")).to_contain_text("נמצא בהיסטוריית הענף")
            expect(self.page.locator("#commit-check-state")).to_contain_text("לא אומתו בדיקות")
            api.assert_called_once_with("MeiRR17/Dvir-Core","feature/agent-gateway-subscription-only",sha)

    def test_ci_verification_browser_shows_cancelled_job_and_unverified_artifact(self):
        import ci_verification as cv
        plan=plans.plan_create({"goal":"Synthetic CI verification","steps":[
            {"id":"ci-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
             "fixture-planner","Dvir-Core")
        sha="a"*40
        self.store.append(dict(run_id="ci-run",step_id="ci-a",evidence_id="ci-e",
            observed_at_utc="2026-12-11T00:00:00Z",project="Dvir-Core",plan_id=plan["plan_id"],
            source="controller",claim="Synthetic",status="verified",acceptance_criterion="test",commit_sha=sha))
        self.page.reload()
        self.page.route(self.url+"/evidence-ci",
                        lambda route: route.continue_() if route.request.method=="POST" else route.abort())
        repo,branch=cv.TARGETS["Dvir-Core"]
        run={"id":123,"run_attempt":1,"head_sha":sha,"head_branch":branch,
             "workflow_id":cv.WORKFLOW_ID,"event":"push","repository":{"full_name":repo},
             "head_repository":{"full_name":repo},"status":"completed","conclusion":"cancelled"}
        jobs=[{"name":name,"run_id":123,"head_sha":sha,"status":"completed",
               "conclusion":"cancelled" if i==2 else "success",
               "steps":[{"name":cv.EXPECTED_STEPS[name],"status":"completed","conclusion":"success"}]}
               for i,name in enumerate(cv.REQUIRED_JOBS)]
        with mock.patch.object(cv,"public_get",side_effect=[
                {"total_count":1,"workflow_runs":[run]},{"total_count":3,"jobs":jobs},
                {"total_count":1,"artifacts":[{"id":1,"name":"synthetic-capture","expired":False,"size_in_bytes":10}]}]) as api:
            denied=self.page.evaluate("async () => (await fetch('/evidence-ci',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({run_id:'ci-run',evidence_id:'ci-e'})})).status")
            self.assertEqual(denied,403)
            api.assert_not_called()
            self.page.on("dialog",lambda dialog: dialog.accept())
            self.page.locator("#evidence tr").filter(has_text="ci-run").get_by_role("button",name="אמת CI").click()
            expect(self.page.locator("#ci-check-state")).to_contain_text("לא כל משימות החובה עברו")
            expect(self.page.locator("#ci-jobs")).to_contain_text("cancelled")
            expect(self.page.locator("#ci-artifacts")).to_contain_text("synthetic-capture")
            expect(self.page.locator("#ci-check-state")).to_contain_text("לא אומתו מחדש")
            self.assertEqual(api.call_count,3)

    def test_unified_report_local_and_explicit_github(self):
        import verification_report as vr
        plan=plans.plan_create({"goal":"Synthetic unified verification","steps":[
            {"id":"unified-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.store.append(dict(run_id="unified-run",step_id="unified-a",evidence_id="unified-e",
            observed_at_utc="2026-12-11T00:00:00Z",project="Dvir-Core",plan_id=plan["plan_id"],
            source="controller",claim="Synthetic",status="verified",acceptance_criterion="test",commit_sha="a"*40))
        self.page.reload()
        self.page.route(self.url+"/evidence-report",
                        lambda route: route.continue_() if route.request.method=="POST" else route.abort())
        row=self.page.locator("#evidence tr").filter(has_text="unified-run")
        field=self.page.locator("#unified-json")
        with mock.patch.object(vr,"verify_registered_commit",return_value={"state":"reachable"}) as commit, \
             mock.patch.object(vr,"verify_registered_ci",return_value={"state":"not_all_required_passed"}) as ci:
            row.get_by_role("button",name="דוח מקומי").click()
            expect(self.page.locator("#unified-state")).to_contain_text("תצפיות נאספו")
            report=json.loads(field.input_value())
            self.assertEqual(report["checks"]["commit"]["state"],"not_requested")
            self.assertFalse(report["overall_certified"])
            commit.assert_not_called()
            ci.assert_not_called()
            self.page.on("dialog",lambda dialog: dialog.accept())
            row.get_by_role("button",name="דוח כולל GitHub").click()
            expect(self.page.locator("#unified-checks")).to_contain_text("not_all_required_passed")
            report=json.loads(field.input_value())
            self.assertEqual(report["checks"]["commit"]["state"],"reachable")
            self.assertFalse(report["overall_certified"])
            commit.assert_called_once()
            ci.assert_called_once()
            self.page.locator("#unified-select").click()
            self.assertTrue(field.evaluate("(e) => e.selectionStart===0 && e.selectionEnd===e.value.length"))
            self.page.locator("#unified-clear").click()
            expect(field).to_have_value("")
            expect(self.page.locator("#unified-select")).to_be_disabled()

    def test_project_verification_filters_completed_gaps_and_opens_exact_evidence(self):
        for project,run in (("Dvir-Core","verify-core"),("Other","verify-other")):
            plan=plans.plan_create({"goal":"Synthetic project verification","steps":[
                {"id":"verify-a","action":"Test","dependencies":[],
                 "acceptance_tests":["test-a","test-b"],"expected_files":["fixture.txt"],"rollback":"None"}]},
                "fixture-planner",project)
            pid=plan["plan_id"]
            if project=="Dvir-Core":
                plans.plan_review(pid,"fixture-reviewer","accepted","Synthetic review")
                plans.plan_approve(pid,plan["plan_hash"],"Synthetic approval")
                plans.plan_claim(pid,"verify-a","fixture-executor")
                plans.plan_finish_step(pid,"verify-a","done",{"test-a":"reported","test-b":"reported"})
            self.store.append(dict(run_id=run,step_id="verify-a",evidence_id="e",
                observed_at_utc="2026-12-11T00:00:00Z",project=project,plan_id=pid,
                source="controller",claim="Synthetic",status="verified",acceptance_criterion="test-a"))
        self.page.reload()
        rows=self.page.locator("#verification-steps tr")
        expect(rows).to_have_count(3)
        self.page.locator("#verification-project").select_option("Other")
        expect(rows).to_have_count(2)
        self.page.locator("#verification-gaps").check()
        expect(rows).to_have_count(1)
        self.page.locator("#verification-project").select_option("")
        expect(rows).to_have_count(2)
        expect(rows.nth(1)).to_contain_text("Dvir-Core")
        rows.nth(1).get_by_role("button",name="פתח ראיות").click()
        expect(self.page.locator("#evidence-scope")).to_contain_text("verify-a")
        expect(self.page.locator("#evidence tr")).to_have_count(2)
        expect(self.page.locator("#evidence tr").nth(1)).to_contain_text("verify-core")
        expect(self.page.locator("#project-verification-state")).to_contain_text("אין אישור כולל")

    def test_quality_gates_filter_and_navigate_without_authorizing(self):
        plan=plans.plan_create({"goal":"Synthetic quality gates","steps":[
            {"id":"quality-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":["fixture.txt"],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.store.append(dict(run_id="quality-run",step_id="quality-a",evidence_id="quality-e",
            observed_at_utc="2026-12-11T00:00:00Z",project="Dvir-Core",plan_id=plan["plan_id"],
            source="controller",claim="Synthetic",status="failed",acceptance_criterion="test"))
        self.page.reload()
        expect(self.page.locator("#quality-projects")).to_contain_text("קיימים חסמים")
        self.page.locator("#quality-project").select_option("Dvir-Core")
        self.page.locator("#quality-level").select_option("gap")
        findings=self.page.locator("#quality-findings")
        expect(findings).to_contain_text("no_recent_artifact_record")
        expect(findings).not_to_contain_text("failed_acceptance_record")
        self.page.locator("#quality-level").select_option("blocker")
        row=findings.locator("tr").filter(has_text="failed_acceptance_record")
        expect(row).to_have_count(1)
        row.get_by_role("button",name="פתח ראיות לממצא").click()
        expect(self.page.locator("#evidence-scope")).to_contain_text("quality-a")
        expect(self.page.locator("#evidence tr")).to_have_count(2)
        expect(self.page.locator("#quality-state")).to_contain_text("אין אישור מסירה אוטומטי")
        self.assertEqual(plans.plan_get(plan["plan_id"])["status"],"draft")

    def test_remediation_preview_refresh_and_no_plan_mutation(self):
        plan=plans.plan_create({"goal":"Synthetic remediation","steps":[
            {"id":"rem-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.page.reload()
        self.page.route(self.url+"/remediation-preview",
                        lambda route: route.continue_() if route.request.method=="POST" else route.abort())
        field=self.page.locator("#remediation-json")
        self.page.locator("#quality-project").select_option("Dvir-Core")
        denied=self.page.evaluate("async () => (await fetch('/remediation-preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project:'Dvir-Core',offset:0})})).status")
        self.assertEqual(denied,403)
        self.page.locator("#remediation-build").click()
        expect(self.page.locator("#remediation-state")).to_contain_text("ללא הרשאת ביצוע")
        draft=json.loads(field.input_value())
        self.assertFalse(draft["persisted"])
        self.assertFalse(draft["execution_authorized"])
        plans.validate_plan(draft["plan"])
        self.assertEqual(len(list((self.root/"plans").glob("*.json"))),1)
        self.page.locator("#remediation-select").click()
        self.assertTrue(field.evaluate("(e) => e.selectionStart===0 && e.selectionEnd===e.value.length"))
        self.store.append(dict(run_id="rem-run",step_id="rem-a",evidence_id="rem-e",
            observed_at_utc="2026-12-11T00:00:00Z",project="Dvir-Core",plan_id=plan["plan_id"],
            source="controller",claim="Synthetic",status="verified",acceptance_criterion="test"))
        self.page.evaluate("() => refresh()")
        expect(field).to_have_value("")
        expect(self.page.locator("#remediation-state")).to_contain_text("הממצאים השתנו")
        self.assertEqual(plans.plan_get(plan["plan_id"])["status"],"draft")

    def test_remediation_baseline_browser_persists_and_reassesses(self):
        plan=plans.plan_create({"goal":"Synthetic baseline","steps":[
            {"id":"baseline-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.page.reload()
        for route in ("/remediation-preview","/remediation-register"):
            self.page.route(self.url+route,
                lambda route: route.continue_() if route.request.method=="POST" else route.abort())
        self.page.locator("#quality-project").select_option("Dvir-Core")
        self.page.locator("#remediation-build").click()
        save=self.page.locator("#remediation-save")
        expect(save).to_be_enabled()
        self.page.on("dialog",lambda dialog: dialog.accept())
        save.click()
        expect(self.page.locator("#remediation-history")).to_contain_text("Dvir-Core")
        expect(self.page.locator("#remediation-history tr")).to_have_count(2)
        self.page.reload()
        self.page.locator("#remediation-baseline").select_option("1")
        row=self.page.locator("#remediation-reassessment tr").filter(has_text="missing_decisive_record")
        expect(row).to_contain_text("עדיין מופיע")
        self.store.append(dict(run_id="baseline-run",step_id="baseline-a",evidence_id="baseline-e",
            observed_at_utc="2026-12-11T00:00:00Z",project="Dvir-Core",plan_id=plan["plan_id"],
            source="controller",claim="Synthetic",status="verified",acceptance_criterion="test"))
        self.page.evaluate("() => refresh()")
        expect(row).to_contain_text("לא הוכח תיקון")
        row.get_by_role("button",name="ראיות המקור").click()
        expect(self.page.locator("#evidence-scope")).to_contain_text("baseline-a")
        self.assertEqual(plans.plan_get(plan["plan_id"])["status"],"draft")
        self.assertEqual(len(list((self.root/"plans").glob("*.json"))),1)

    def test_remediation_execution_draft_browser_links_without_approval(self):
        source=plans.plan_create({"goal":"Synthetic execution integration","steps":[
            {"id":"source-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.page.reload()
        for route in ("/remediation-preview","/remediation-register","/remediation-execution-draft"):
            self.page.route(self.url+route,
                lambda route: route.continue_() if route.request.method=="POST" else route.abort())
        self.page.locator("#quality-project").select_option("Dvir-Core")
        self.page.locator("#remediation-build").click()
        expect(self.page.locator("#remediation-save")).to_be_enabled()
        self.page.on("dialog",lambda dialog: dialog.accept())
        self.page.locator("#remediation-save").click()
        expect(self.page.locator("#remediation-history")).to_contain_text("Dvir-Core")
        self.page.locator("#remediation-baseline").select_option("1")
        create=self.page.locator("#remediation-execution-create")
        expect(create).to_be_enabled()
        create.click()
        expect(self.page.locator("#remediation-execution-state")).to_contain_text("מצב ביומן: draft")
        expect(create).to_be_disabled()
        expect(self.page.locator("#remediation-execution-steps")).to_contain_text("rem-0001")
        records=[plans.read(p) for p in (self.root/"plans").glob("*.json")]
        self.assertEqual(len(records),2)
        generated=next(p for p in records if p.get("remediation_origin"))
        self.assertEqual(generated["status"],"draft")
        self.assertEqual(plans.plan_get(source["plan_id"])["status"],"draft")
        self.page.reload()
        self.page.locator("#remediation-baseline").select_option("1")
        expect(self.page.locator("#remediation-execution-state")).to_contain_text(generated["plan_id"])
        expect(self.page.locator("#quality-findings")).not_to_contain_text(generated["plan_id"])
        self.page.locator("#remediation-execution-steps tr").filter(has_text="rem-0001").get_by_role("button",name="ראיות משימת התיקון").click()
        expect(self.page.locator("#evidence-scope")).to_contain_text("rem-0001")

    def test_resolution_assessment_browser_requires_completed_remediation(self):
        source=plans.plan_create({"goal":"Synthetic resolution assessment","steps":[
            {"id":"resolution-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        self.page.reload()
        for route in ("/remediation-preview","/remediation-register","/remediation-execution-draft","/remediation-resolution"):
            self.page.route(self.url+route,
                lambda route: route.continue_() if route.request.method=="POST" else route.abort())
        self.page.locator("#quality-project").select_option("Dvir-Core")
        self.page.locator("#remediation-build").click()
        expect(self.page.locator("#remediation-save")).to_be_enabled()
        self.page.on("dialog",lambda dialog: dialog.accept())
        self.page.locator("#remediation-save").click()
        expect(self.page.locator("#remediation-history")).to_contain_text("Dvir-Core")
        self.page.locator("#remediation-baseline").select_option("1")
        self.page.locator("#remediation-execution-create").click()
        expect(self.page.locator("#remediation-execution-state")).to_contain_text("מצב ביומן: draft")
        self.page.locator("#resolution-check").click()
        expect(self.page.locator("#resolution-state")).to_contain_text("אין אימות סיבתי")
        expect(self.page.locator("#resolution-rows")).to_contain_text("התיקון לא הושלם ביומן")
        self.page.locator("#remediation-baseline").select_option("")
        expect(self.page.locator("#resolution-state")).to_have_text("")
        expect(self.page.locator("#resolution-check")).to_be_disabled()
        self.assertEqual(plans.plan_get(source["plan_id"])["status"],"draft")

    def test_delivery_manifest_browser_scopes_references_and_opens_capture(self):
        for project,run in (("Dvir-Core","delivery-core"),("Other","delivery-other")):
            plan=plans.plan_create({"goal":"Synthetic delivery","steps":[
                {"id":"delivery-a","action":"Test","dependencies":[],
                 "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
                "fixture-planner",project)
            archive_png(self.archive,self.store,run,"delivery-a",fixture_png(),
                        owner_approved=True,project=project,plan_id=plan["plan_id"])
        self.page.reload()
        self.page.route(self.url+"/delivery-manifest",
                        lambda route: route.continue_() if route.request.method=="POST" else route.abort())
        self.page.locator("#delivery-project").select_option("Dvir-Core")
        denied=self.page.evaluate("async () => (await fetch('/delivery-manifest',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project:'Dvir-Core'})})).status")
        self.assertEqual(denied,403)
        self.page.locator("#delivery-build").click()
        expect(self.page.locator("#delivery-state")).to_contain_text("ללא אישור מסירה")
        field=self.page.locator("#delivery-json")
        result=json.loads(field.input_value())
        self.assertEqual(len(result["evidence_references"]),1)
        self.assertFalse(result["files_included"])
        self.assertFalse(result["delivery_authorized"])
        self.assertNotIn("delivery-other",field.input_value())
        refs=self.page.locator("#delivery-references")
        expect(refs.locator("tr")).to_have_count(2)
        refs.get_by_role("button",name="פתח צילום").click()
        expect(self.page.locator("#evidence-image")).to_be_visible()
        expect(self.page.locator("#image-state")).to_contain_text("delivery-core")
        self.page.locator("#delivery-select").click()
        self.assertTrue(field.evaluate("(e) => e.selectionStart===0 && e.selectionEnd===e.value.length"))
        self.page.locator("#delivery-project").select_option("Other")
        expect(field).to_have_value("")

    def test_delivery_archive_browser_requires_consent(self):
        plan=plans.plan_create({"goal":"Synthetic archive export","steps":[
            {"id":"archive-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        archive_png(self.archive,self.store,"archive-run","archive-a",fixture_png(),
                    owner_approved=True,project="Dvir-Core",plan_id=plan["plan_id"])
        self.page.reload()
        self.page.route(self.url+"/delivery-archive",
                        lambda route: route.continue_() if route.request.method=="POST" else route.abort())
        self.page.locator("#delivery-project").select_option("Dvir-Core")
        denied=self.page.evaluate("async () => (await fetch('/delivery-archive',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project:'Dvir-Core'})})).status")
        self.assertEqual(denied,403)
        button=self.page.locator("#delivery-archive")
        with mock.patch.object(dashboard,"build_archive",wraps=dashboard.build_archive) as build:
            button.click()
            build.assert_not_called()
            self.page.on("dialog",lambda dialog: dialog.accept())
            with self.page.expect_download() as downloaded:
                button.click()
            import zipfile
            path=self.root/"synthetic-delivery.zip"
            downloaded.value.save_as(path)
            from delivery_validator import inspect_archive
            with path.open("rb") as stream:
                report=inspect_archive(stream)
            self.assertEqual(report["state"],"consistent_with_recorded_digests")
            self.assertEqual(report["included_files_checked"],1)
            self.assertFalse(report["authenticity_verified"])
            with zipfile.ZipFile(path) as z:
                idx=json.loads(z.read("artifact-index.json"))
                self.assertEqual(idx["included_files"],1)
                self.assertEqual(z.read(idx["entries"][0]["archive_path"]),fixture_png())
            expect(self.page.locator("#delivery-state")).to_contain_text("ללא אישור מסירה")
            build.assert_called_once()

    def test_delivery_viewer_opens_offline_and_filters_scoped_gallery(self):
        import io,zipfile
        plan=plans.plan_create({"goal":"Synthetic offline viewer","steps":[
            {"id":"viewer-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        for run,data in (("viewer-valid",fixture_png()),("viewer-invalid",b"\x89PNG\r\n\x1a\n"+b"\x00"*64)):
            archive_png(self.archive,self.store,run,"viewer-a",data,owner_approved=True,
                        project="Dvir-Core",plan_id=plan["plan_id"])
        self.store.append(dict(run_id="viewer-text",step_id="viewer-a",evidence_id="text-e",
            observed_at_utc="2026-12-11T00:00:00Z",project="Dvir-Core",plan_id=plan["plan_id"],
            source="controller",claim="Synthetic",status="verified",acceptance_criterion="test"))
        from delivery_archive import build_archive
        target=self.root/"offline-viewer"
        target.mkdir()
        with zipfile.ZipFile(io.BytesIO(build_archive(self.root,dashboard.snapshot(),"Dvir-Core"))) as z:
            for name in z.namelist():
                self.assertTrue(name in ("index.html","manifest.json","artifact-index.json") or
                                name.startswith("artifacts/") and "/" not in name[len("artifacts/"):])
                dest=target/name
                dest.parent.mkdir(exist_ok=True)
                dest.write_bytes(z.read(name))
        context=self.page.context.browser.new_context(service_workers="block")
        self.addCleanup(context.close)
        context.route("http**",lambda route: route.abort())
        page=context.new_page()
        page.goto((target/"index.html").as_uri())
        expect(page.locator("#visible-count")).to_have_text("3 references shown")
        valid=page.locator("article").filter(has_text="viewer-valid")
        invalid=page.locator("article").filter(has_text="viewer-invalid")
        expect(valid.locator("img")).to_be_visible()
        page.wait_for_function("() => Array.from(document.images).some(i=>i.naturalWidth===32)")
        expect(invalid.locator(".image-error")).to_be_visible()
        page.locator("#gallery-only").check()
        expect(page.locator("#visible-count")).to_have_text("2 references shown")
        page.locator("#search").fill("viewer-valid")
        expect(page.locator("#visible-count")).to_have_text("1 references shown")
        expect(valid).to_be_visible()
        expect(invalid).to_be_hidden()
        page.locator("#reset").click()
        expect(page.locator("#visible-count")).to_have_text("3 references shown")
        page.locator("#state-filter").select_option("not_registered")
        expect(page.locator("#visible-count")).to_have_text("1 references shown")
        expect(page.locator("article").filter(has_text="viewer-text")).to_be_visible()
        expect(page.locator("#quality")).to_contain_text("full_scope_unverified")

    def test_delivery_history_browser_saves_compares_and_downloads_versions(self):
        plan=plans.plan_create({"goal":"Synthetic history","steps":[
            {"id":"history-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        archive_png(self.archive,self.store,"history-first","history-a",fixture_png(),
                    owner_approved=True,project="Dvir-Core",plan_id=plan["plan_id"])
        self.page.reload()
        for route in ("/delivery-save","/delivery-load","/delivery-compare"):
            self.page.route(self.url+route,
                lambda route: route.continue_() if route.request.method=="POST" else route.abort())
        self.page.locator("#delivery-project").select_option("Dvir-Core")
        self.page.on("dialog",lambda dialog: dialog.accept())
        self.page.locator("#delivery-save").click()
        expect(self.page.locator("#delivery-state")).to_contain_text("גרסה 1 נשמרה")
        archive_png(self.archive,self.store,"history-second","history-a",fixture_png(),
                    owner_approved=True,project="Dvir-Core",plan_id=plan["plan_id"])
        self.page.locator("#delivery-save").click()
        expect(self.page.locator("#delivery-state")).to_contain_text("גרסה 2 נשמרה")
        self.page.reload()
        self.page.locator("#delivery-project").select_option("Dvir-Core")
        expect(self.page.locator("#delivery-history tr")).to_have_count(3)
        self.page.locator("#delivery-older").select_option("1")
        self.page.locator("#delivery-newer").select_option("2")
        self.page.locator("#delivery-compare").click()
        expect(self.page.locator("#delivery-diff")).to_contain_text("נוסף לרשימה")
        expect(self.page.locator("#delivery-diff")).to_contain_text("אותה חתימה")
        expect(self.page.locator("#cycle-scope")).to_contain_text("זהות התוכניות המוצגות נשמרה")
        expect(self.page.locator("#cycle-metrics")).to_contain_text("רשומות צילומים")
        expect(self.page.locator("#cycle-metrics tr").filter(has_text="רשומות צילומים")).to_contain_text("2")
        self.page.locator("#delivery-older").select_option("")
        expect(self.page.locator("#cycle-scope")).to_have_text("")
        expect(self.page.locator("#cycle-metrics tr")).to_have_count(1)
        with self.page.expect_download() as downloaded:
            self.page.locator("#delivery-history").get_by_role("button",name="הורד גרסה").first.click()
        path=self.root/"history-download.zip"
        downloaded.value.save_as(path)
        from delivery_validator import inspect_archive
        with path.open("rb") as stream:
            report=inspect_archive(stream)
        self.assertEqual(report["state"],"consistent_with_recorded_digests")
        self.assertEqual(report["included_files_checked"],2)

    def test_executive_dashboard_drilldown_and_current_comparison(self):
        plan=plans.plan_create({"goal":"Synthetic executive overview","steps":[
            {"id":"executive-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        archive_png(self.archive,self.store,"executive-first","executive-a",fixture_png(),
                    owner_approved=True,project="Dvir-Core",plan_id=plan["plan_id"])
        self.page.reload()
        for route in ("/delivery-save","/delivery-current"):
            self.page.route(self.url+route,
                lambda route: route.continue_() if route.request.method=="POST" else route.abort())
        self.page.locator("#executive-filter").select_option("blockers_observed")
        row=self.page.locator("#executive-projects tr").filter(has_text="Dvir-Core")
        expect(row).to_have_count(1)
        row.get_by_role("button",name="הקשר להמשך").click()
        self.assertIn("executive-a",self.page.locator("#resume-json").input_value())
        row.get_by_role("button",name="מסירות",exact=True).click()
        expect(self.page.locator("#delivery-project")).to_have_value("Dvir-Core")
        self.page.on("dialog",lambda dialog: dialog.accept())
        self.page.locator("#delivery-save").click()
        expect(self.page.locator("#delivery-state")).to_contain_text("גרסה 1 נשמרה")
        archive_png(self.archive,self.store,"executive-second","executive-a",fixture_png(),
                    owner_approved=True,project="Dvir-Core",plan_id=plan["plan_id"])
        row.get_by_role("button",name="השווה למסירה").click()
        expect(self.page.locator("#executive-comparison-state")).to_contain_text("ארכיון קודם אומת")
        expect(self.page.locator("#executive-comparison tr").filter(has_text="screenshot_records")).to_contain_text("2")
        self.page.locator("#executive-filter").select_option("gaps_observed")
        expect(row).to_have_count(0)
        expect(self.page.locator("#executive-comparison-state")).to_have_text("")
        self.assertEqual(plans.plan_get(plan["plan_id"])["status"],"draft")

    def test_workspace_navigation_mobile_and_synthetic_previews(self):
        plan=plans.plan_create({"goal":"Synthetic workspace preview","steps":[
            {"id":"preview-a","action":"Test","dependencies":[],
             "acceptance_tests":["test"],"expected_files":[],"rollback":"None"}]},
            "fixture-planner","Dvir-Core")
        archive_png(self.archive,self.store,"workspace-preview","preview-a",fixture_png(),
                    owner_approved=True,project="Dvir-Core",plan_id=plan["plan_id"])
        self.page.set_viewport_size({"width":1440,"height":1000})
        self.page.reload()
        nav=self.page.locator("#workspace-nav")
        expect(nav.locator('[data-view="all"]')).to_have_attribute("aria-pressed","true")
        expect(self.page.locator("#evidence")).to_be_visible()
        nav.locator('[data-view="overview"]').click()
        expect(self.page.locator("#executive-panel")).to_be_visible()
        expect(self.page.locator("#evidence")).to_be_hidden()
        expect(nav.locator('[data-view="overview"]')).to_have_attribute("aria-pressed","true")
        row=self.page.locator("#executive-projects tr").filter(has_text="Dvir-Core")
        expect(row).to_have_count(1)
        previews={"workspace-overview-synthetic.png":self.page.screenshot(full_page=True)}
        row.get_by_role("button",name="פתח ראיות",exact=True).click()
        expect(nav.locator('[data-view="evidence"]')).to_have_attribute("aria-pressed","true")
        expect(self.page.locator("#executive-panel")).to_be_hidden()
        expect(self.page.locator("#evidence")).to_be_visible()
        expect(self.page.locator("#evidence-scope")).to_contain_text("Dvir-Core")
        self.page.locator("#evidence tr").filter(has_text="workspace-preview").get_by_role("button",name="הצג תמונה").click()
        expect(self.page.locator("#evidence-image")).to_be_visible()
        previews["workspace-evidence-synthetic.png"]=self.page.screenshot(full_page=True)
        self.page.evaluate("() => refresh()")
        expect(nav.locator('[data-view="evidence"]')).to_have_attribute("aria-pressed","true")
        expect(self.page.locator("#executive-panel")).to_be_hidden()
        nav.locator('[data-view="overview"]').click()
        row.get_by_role("button",name="פתח איכות").click()
        expect(nav.locator('[data-view="quality"]')).to_have_attribute("aria-pressed","true")
        expect(self.page.locator("#quality-project")).to_have_value("Dvir-Core")
        expect(self.page.locator("#quality-findings tr")).not_to_have_count(0)
        previews["workspace-quality-synthetic.png"]=self.page.screenshot(full_page=True)
        nav.locator('[data-view="overview"]').click()
        row.get_by_role("button",name="הקשר להמשך").click()
        expect(nav.locator('[data-view="continuity"]')).to_have_attribute("aria-pressed","true")
        expect(self.page.locator("#resume-panel")).to_be_visible()
        previews["workspace-continuity-synthetic.png"]=self.page.screenshot(full_page=True)
        nav.locator('[data-view="overview"]').click()
        row.get_by_role("button",name="מסירות",exact=True).click()
        expect(nav.locator('[data-view="delivery"]')).to_have_attribute("aria-pressed","true")
        expect(self.page.locator("#delivery-project")).to_have_value("Dvir-Core")
        previews["workspace-delivery-synthetic.png"]=self.page.screenshot(full_page=True)
        nav.locator('[data-view="settings"]').click()
        expect(self.page.locator("#diagnostics-panel")).to_be_visible()
        self.page.route(self.url+"/system-diagnostics",lambda route:route.continue_() if route.request.method=="GET" else route.abort())
        self.page.locator("#diagnostics-check").click()
        expect(self.page.locator("#diagnostics-state")).to_contain_text("תצפית בלבד")
        previews["workspace-diagnostics-synthetic.png"]=self.page.screenshot(full_page=True)
        self.page.set_viewport_size({"width":390,"height":844})
        nav.locator('[data-view="overview"]').click()
        self.assertTrue(self.page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1"))
        previews["workspace-mobile-synthetic.png"]=self.page.screenshot(full_page=True)
        nav.locator('[data-view="all"]').click()
        expect(self.page.locator("#executive-panel")).to_be_visible()
        expect(self.page.locator("#evidence")).to_be_visible()
        self.assertEqual(plans.plan_get(plan["plan_id"])["status"],"draft")
        export_dir=os.environ.get("DVIR_CI_SCREENSHOT_DIR")
        if export_dir:
            if os.environ.get("GITHUB_ACTIONS")!="true":raise RuntimeError("CI export only")
            output=Path(export_dir)
            output.mkdir(mode=0o700,parents=True,exist_ok=True)
            refs=[]
            for filename,data in previews.items():
                self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
                (output/filename).write_bytes(data)
                refs.append({"filename":filename,"sha256":hashlib.sha256(data).hexdigest(),
                             "byte_length":len(data),"width":struct.unpack(">II",data[16:24])[0],
                             "height":struct.unpack(">II",data[16:24])[1]})
            (output/"workspace-previews.json").write_text(json.dumps({
                "schema_version":2,"classification":"synthetic_ci_fixture","owner_data":False,
                "commit_sha":os.environ["GITHUB_SHA"],"workflow_run_id":os.environ["GITHUB_RUN_ID"],
                "images":refs},indent=2),encoding="utf-8")

    def test_snapshot_refresh_coalesces_explicit_requests(self):
        # Finish initial refresh, then substitute a deterministic delayed fetch.
        self.page.evaluate("async () => {await refresh();}")
        result=self.page.evaluate("""async () => {
            const original=window.fetch;
            let calls=0,active=0,peak=0;
            window.fetch=async (...args)=>{
                if(args[0]!=="/snapshot")return original(...args);
                calls++;active++;peak=Math.max(peak,active);
                try{await new Promise(resolve=>setTimeout(resolve,100));return await original(...args);}
                finally{active--;}
            };
            try{await Promise.all([refresh(),refresh(),refresh()]);return {calls,peak};}
            finally{window.fetch=original;}
        }""")
        self.assertEqual(result,{"calls":2,"peak":1})
        expect(self.page.locator("#updated")).to_contain_text("עודכן")
        self.page.locator("#refresh-now").click()
        expect(self.page.locator("#updated")).to_contain_text("עודכן")

    def test_system_diagnostics_explicit_request_and_clear(self):
        self.page.route(self.url+"/system-diagnostics",
                        lambda route: route.continue_() if route.request.method=="GET" else route.abort())
        nav=self.page.locator("#workspace-nav")
        nav.locator('[data-view="settings"]').click()
        expect(self.page.locator("#diagnostics-panel")).to_be_visible()
        denied=self.page.evaluate("async () => (await fetch('/system-diagnostics')).status")
        self.assertEqual(denied,403)
        self.page.locator("#diagnostics-check").click()
        expect(self.page.locator("#diagnostics-state")).to_contain_text("תצפית בלבד")
        expect(self.page.locator("#diagnostics-ledgers")).to_contain_text("evidence.sqlite")
        expect(self.page.locator("#diagnostics-ledgers")).to_contain_text("לא נבדק")
        expect(self.page.locator("#diagnostics-backup")).to_contain_text("אין רישום מאומת")
        self.page.locator("#diagnostics-clear").click()
        expect(self.page.locator("#diagnostics-state")).to_have_text("")
        expect(self.page.locator("#diagnostics-ledgers tr")).to_have_count(1)

    def test_capture_archive_gallery_roundtrip(self):
        # The active synchronous browser owns this thread's event loop.
        # Capture uses its own Playwright instance on a separate thread.
        with mock.patch.object(evidence_screenshots, "DASHBOARD", self.url):
            with ThreadPoolExecutor(max_workers=1) as worker:
                capture = worker.submit(
                    capture_dashboard, self.archive, self.store, "capture-test",
                    "browser-capture", owner_approved=True).result(timeout=60)
        data = read_screenshot(self.db, self.archive, "capture-test", capture["evidence_id"])
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertGreater(len(data), 1024)
        self.page.reload()
        row = self.page.locator("#evidence tr").filter(has_text="capture-test")
        row.get_by_role("button", name="הצג תמונה").click()
        expect(self.page.locator("#image-state")).to_contain_text("capture-test")
        image = self.page.locator("#evidence-image")
        expect(image).to_be_visible()
        width, height = struct.unpack(">II", data[16:24])
        self.assertGreaterEqual(width, 1440)
        self.assertEqual(image.evaluate("(img) => img.naturalWidth"), width)
        self.assertEqual(image.evaluate("(img) => img.naturalHeight"), height)
        export_dir = os.environ.get("DVIR_CI_SCREENSHOT_DIR")
        if export_dir:
            if os.environ.get("GITHUB_ACTIONS") != "true":
                raise RuntimeError("CI export is restricted to GitHub Actions")
            output = Path(export_dir)
            output.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.assertEqual(hashlib.sha256(data).hexdigest(), capture["artifact"]["sha256"])
            (output / "dashboard-synthetic.png").write_bytes(data)
            manifest = {
                "schema_version": 1,
                "classification": "synthetic_ci_fixture",
                "owner_data": False,
                "source": "real Chromium capture of isolated dashboard",
                "commit_sha": os.environ["GITHUB_SHA"],
                "workflow_run_id": os.environ["GITHUB_RUN_ID"],
                "observed_at_utc": capture["observed_at_utc"],
                "evidence_id": capture["evidence_id"],
                "filename": "dashboard-synthetic.png",
                "sha256": hashlib.sha256(data).hexdigest(),
                "byte_length": len(data),
                "width": width,
                "height": height,
                "gallery_roundtrip": "passed",
            }
            (output / "manifest.json").write_text(
                json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
