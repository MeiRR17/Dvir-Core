import copy
import json
import tempfile
import unittest
from pathlib import Path
from jsonschema import ValidationError
import engine

class TestFixture(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name).resolve()
        self.inputs=self.root/"inputs"
        engine.fixture(self.inputs)
        self.protocol,_,self.data=engine.input_bundle(self.inputs)
    def tearDown(self):
        self.tmp.cleanup()
    def test_repeated_outputs(self):
        a,b=self.root/"a",self.root/"b"
        engine.run(self.inputs,a);engine.run(self.inputs,b)
        self.assertEqual(engine.compare(a,b,self.inputs)["artifact_count"],5)
    def test_reference_metrics(self):
        s=engine.statistical(self.data["dataset"],self.protocol["parameters"],1000)
        self.assertEqual(s["selection"]["threshold"],4)
        self.assertEqual(s["eda"]["holdout"]["n"],20)
        h=s["holdout"]["selected"]
        self.assertEqual((h["tp"],h["tn"],h["fp"],h["fn"]),(12,8,0,0))
        self.assertEqual(h["recall"],1.0)
        self.assertEqual(s["holdout"]["constant_negative"]["f1"],0.0)
        self.assertLess(h["recall_wilson95"][0],1.0)
    def test_tampered_input(self):
        (self.inputs/"dataset.json").write_text("[]")
        with self.assertRaises(ValueError): engine.run(self.inputs,self.root/"a")
        self.assertFalse((self.root/"a").exists())
    def test_private_or_paid_denied(self):
        for key,value in (("external_transfer","allowed"),("additional_cost_usd",1),("publication_allowed",True)):
            p=copy.deepcopy(self.protocol);p["policy"][key]=value
            with self.assertRaises(ValidationError): engine.validate(p)
        p=copy.deepcopy(self.protocol);p["sources"][0]["classification"]="private"
        with self.assertRaises(ValidationError): engine.validate(p)
    def test_path_traversal(self):
        p=copy.deepcopy(self.protocol);p["sources"][0]["file"]="../outside"
        with self.assertRaises(ValidationError): engine.validate(p)
    def test_symlink_denied(self):
        f=self.inputs/"dataset.json";f.rename(self.root/"outside")
        f.symlink_to(self.root/"outside")
        with self.assertRaises(ValueError): engine.input_bundle(self.inputs)
    def test_duplicate_ids(self):
        p=copy.deepcopy(self.protocol);p["sources"][1]["id"]=p["sources"][0]["id"]
        with self.assertRaises(ValueError): engine.validate(p)
    def test_leakage(self):
        rows=copy.deepcopy(self.data["dataset"]);rows[0]["risk_available_days_before"]=1
        with self.assertRaises(ValueError): engine.statistical(rows,self.protocol["parameters"],1000)
    def test_duplicate_row(self):
        rows=copy.deepcopy(self.data["dataset"]);rows[1]["row_id"]=rows[0]["row_id"]
        with self.assertRaises(ValueError): engine.statistical(rows,self.protocol["parameters"],1000)
    def test_holdout_does_not_select(self):
        rows=copy.deepcopy(self.data["dataset"])
        for r in rows:
            if r["day"]>=60:r["label"]=1-r["label"]
        s=engine.statistical(rows,self.protocol["parameters"],1000)
        self.assertEqual(s["selection"]["threshold"],4)
        self.assertEqual(s["holdout"]["selected"]["f1"],0.0)
    def test_literature_provenance(self):
        s=self.protocol["sources"][1]
        lit,e=engine.literature(self.data["literature"],s)
        self.assertEqual((lit["identified"],len(lit["included"]),len(lit["excluded"])),(3,2,1))
        for claim in e:
            self.assertEqual(claim["source_sha256"],s["sha256"])
            self.assertEqual(claim["quotation"],next(r["text"] for r in self.data["literature"] if r["id"]==claim["anchor"]))
    def test_learning_provenance(self):
        out=engine.learning(self.data["transcript"],self.protocol["sources"][2])
        self.assertEqual(len(out["exam"]["questions"]),3)
        self.assertEqual(out["exercises"][1]["anchor"],"s2")
        self.assertEqual(out["exam"]["answer_key"][1]["answer"],"Holdout results must not select a threshold.")
    def test_artifact_tamper(self):
        a,b=self.root/"a",self.root/"b";engine.run(self.inputs,a);engine.run(self.inputs,b)
        (a/"report.md").write_text("changed")
        with self.assertRaises(ValueError):engine.compare(a,b)
    def test_no_overwrite(self):
        a=self.root/"a";engine.run(self.inputs,a)
        with self.assertRaises(FileExistsError):engine.run(self.inputs,a)
    def test_catalog_projection(self):
        r={"id":"a"*32,"source_id":"b"*32,"kind":"file","decision":"LOCAL_ONLY","privacy":"private","rights":"fixture grant","sha256":"c"*64,"path":"/not-a-real-path"}
        out=engine.catalog_reference(r,approved=True,catalog_version="d"*40)
        self.assertEqual(out["external_transfer"],"denied")
        self.assertNotIn("path",out)
        with self.assertRaises(ValueError):engine.catalog_reference(r,approved=False,catalog_version="d"*40)
        r["decision"]="REQUIRES_REVIEW"
        with self.assertRaises(ValueError):engine.catalog_reference(r,approved=True,catalog_version="d"*40)


    def test_general_schema_and_fixture_profile_are_distinct(self):
        p=copy.deepcopy(self.protocol);p["mode"]="confirmatory";p["workflow"]="P05"
        p["sources"][0]["classification"]="private"
        engine.schema_validate(engine.SCHEMA,p)
        with self.assertRaises(ValidationError):engine.validate(p)
    def test_required_outputs_are_enforced(self):
        p=copy.deepcopy(self.protocol);p["outputs"].pop()
        with self.assertRaises(ValueError):engine.validate(p)
    def test_manifest_cannot_claim_approval(self):
        a=self.root/"a";engine.run(self.inputs,a)
        m=engine.load(a/"manifest.json");m["scientific_review"]="approved"
        engine.write_json(a/"manifest.json",m)
        with self.assertRaises(ValidationError):engine.verify(a)
    def test_manifest_input_binding(self):
        a=self.root/"a";engine.run(self.inputs,a)
        m=engine.load(a/"manifest.json");m["protocol_sha256"]="0"*64
        engine.write_json(a/"manifest.json",m)
        with self.assertRaises(ValueError):engine.verify(a,self.inputs)
    def test_manifest_code_binding(self):
        a=self.root/"a";engine.run(self.inputs,a)
        m=engine.load(a/"manifest.json");m["code_digests"]["engine.py"]="0"*64
        engine.write_json(a/"manifest.json",m)
        with self.assertRaises(ValueError):engine.verify(a)
    def test_unexpected_artifact_and_engine_marker(self):
        a=self.root/"a";engine.run(self.inputs,a)
        (a/".snakemake_timestamp").touch()
        engine.verify(a,self.inputs)
        (a/"extra.txt").write_text("unexpected")
        with self.assertRaises(ValueError):engine.verify(a,self.inputs)
    def test_rehashed_fabricated_evidence_rejected(self):
        a=self.root/"a";engine.run(self.inputs,a)
        claims=engine.load(a/"evidence.json");claims[0]["quotation"]="not the source"
        engine.write_json(a/"evidence.json",claims)
        m=engine.load(a/"manifest.json");m["artifacts"]["evidence.json"]=engine.digest(engine.read_bytes(a/"evidence.json"))
        engine.write_json(a/"manifest.json",m)
        with self.assertRaises(ValueError):engine.verify(a,self.inputs)
    def test_catalog_unknown_decision_or_rights(self):
        r={"id":"a"*32,"source_id":"b"*32,"kind":"file","decision":"unknown","privacy":"private","rights":"fixture grant","sha256":"c"*64}
        with self.assertRaises(ValueError):engine.catalog_reference(r,approved=True,catalog_version="d"*40)
        r["decision"]="LOCAL_ONLY";r["rights"]=""
        with self.assertRaises(ValueError):engine.catalog_reference(r,approved=True,catalog_version="d"*40)

if __name__=="__main__": unittest.main()
