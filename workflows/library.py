"""Versioned template library; only the separately registered synthetic fixture is executable."""
from .contract import definition, node, digest

import json
from pathlib import Path
from .contract import validate

def library():
    root=Path(__file__).with_name("templates")
    result={}
    for i in range(1,15):
        key="P%02d" % i
        d=json.loads((root/(key+".v1.json")).read_text())
        validate(d)
        if d["id"]!=key or d["kind"]!="template":
            raise ValueError("template identity mismatch")
        result[key]=d
    return result

def fixture():
    return definition("P01-fixture", [
        node("plan", "fixture.plan@1"),
        node("execute", "fixture.execute@1", ["plan"], attempts=3),
        node("review", "fixture.review@1", ["execute"]),
        node("fix", "fixture.fix@1", ["review"]),
        node("verify", "fixture.verify@1", ["fix"]),
        node("deliver", "fixture.deliver@1", ["verify"]),
    ], kind="fixture", rounds=1)


RESEARCH_GOAL = "Reproduce the synthetic research fixture"

def research_fixture():
    return definition("P04-fixture", [
        node("verify", "research.synthetic@1", timeout=120),
        node("deliver", "fixture.deliver@1", ["verify"]),
    ], kind="fixture", rounds=0)

def registered_fixture(workflow_id):
    if workflow_id == "P01-fixture":
        return fixture()
    if workflow_id == "P04-fixture":
        return research_fixture()
    return None

def qualified_fixture(d):
    if not isinstance(d, dict):
        return False
    expected = registered_fixture(d.get("id"))
    return expected is not None and digest(d) == digest(expected)

def fixture_goal_allowed(d, goal):
    return qualified_fixture(d) and (d["id"] != "P04-fixture" or goal == RESEARCH_GOAL)
