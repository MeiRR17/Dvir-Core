import os
import tempfile
import unittest
from pathlib import Path
from integrations.portfolio.registry import validate, project_projection, load_private, from_apex, corpora_links
from integrations.portfolio.upstream import discover, prepare, review_plan, git

def row(i):
    return {"schema_version":1,"project_id":"gh:"+str(i),"repository":{"id":str(i),"full_name":"example/repo"+str(i),"visibility":"private","default_branch":"main","archived":False,"size_kib":1},"division":"software","tags":[],"status":"unverified","maturity":"unknown","priority":None,"workflow_refs":[{"id":"P01","version":None}],"resources":{"additional_spend_limit":0,"max_concurrency":1},"data_classification":"private","allowed_tools":[],"allowed_workers":[],"policy":{"execution":"deny","external_publication":"approval_required"},"evidence":[]}
def catalog():
    return {"schema_version":1,"classification":"private","count":2,"projects":[row(1),row(2)],"edges":[{"from":"gh:1","to":"gh:2","type":"service","verification":"proposed","evidence":"fixture"}]}
class RegistryTests(unittest.TestCase):
    def test_projection(self):
        self.assertEqual(project_projection(catalog(),set())["count"],0)
        p=project_projection(catalog(),{"gh:1"})
        self.assertEqual(p["count"],1)
        self.assertEqual(p["edges"],[])
        self.assertEqual(len(project_projection(catalog(),{"gh:1","gh:2"})["edges"]),1)
    def test_invalid(self):
        for mutate in [lambda c:c.update(count=1),lambda c:c["projects"].append(row(1)),lambda c:c["edges"][0].update(to="gh:9"),lambda c:c["projects"][0].update(allowed_tools=["shell"]),lambda c:c["projects"][0]["workflow_refs"][0].update(id="P99")]:
            c=catalog();mutate(c)
            with self.assertRaises(ValueError):validate(c)
    def test_file(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"catalog.json";p.write_text(json.dumps(catalog()));p.chmod(0o600)
            self.assertEqual(load_private(p)["count"],2)
            p.chmod(0o644)
            with self.assertRaises(ValueError):load_private(p)
    def test_adapters(self):
        class Apex:
            def repositories(self):
                return [{"id":1,"full_name":"example/a"},{"id":2,"full_name":"other/b"}]
        self.assertEqual(len(from_apex(Apex(),"example")),1)
        self.assertEqual(corpora_links({"schema_version":1,"repositories":[{"name":"a","collections":["fixture"]}]}),{"a":["fixture"]})
class UpstreamTests(unittest.TestCase):
    def test_disposable_git(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);git(p,"init");git(p,"config","user.email","fixture@example.invalid");git(p,"config","user.name","Fixture")
            (p/"LICENSE").write_text("fixture");git(p,"add","LICENSE");git(p,"commit","-m","base");old=git(p,"rev-parse","HEAD")
            (p/"source").write_text("new");git(p,"add","source");git(p,"commit","-m","new");new=git(p,"rev-parse","HEAD");git(p,"tag","v2")
            self.assertEqual(discover(p,old),[{"tag":"v2","commit":new}])
            with self.assertRaises(ValueError):prepare(p,pinned=old,tag="v2",expected_commit=new,license_paths=["LICENSE"])
            r=prepare(p,pinned=old,tag="v2",expected_commit=new,license_paths=["LICENSE"],approved=True)
            self.assertEqual(r["head"],new)
            with self.assertRaises(ValueError):review_plan(r,{"build":0},expected_head=new)
            codes={k:0 for k in ["build","unit","contract","security","rollback"]}
            self.assertTrue(review_plan(r,codes,expected_head=new)["draft_pr_only"])
if __name__=="__main__":unittest.main()
