import json
from pathlib import Path
from evidence import check_record

def validate(data):
    groups={g["id"] for g in data["workstreams"]}
    tasks=data["tasks"]
    by_id={t["id"]:t for t in tasks}
    assert len(by_id)==len(tasks)
    for t in tasks:
        assert t["workstream"] in groups
        assert t["id"].startswith(t["workstream"]+"-")
        assert t["priority"] in {"P0","P1","P2"}
        assert t["status"] in {"accepted","partial","planned","blocked"}
        assert t["acceptance"].strip()
        if t["status"]=="accepted":check_record(t)
        assert set(t["depends_on"])<=set(by_id)
    done=set()
    def visit(i,active):
        assert i not in active, "Dependency cycle at "+i
        if i in done:return
        for dep in by_id[i]["depends_on"]:visit(dep,active|{i})
        done.add(i)
    for i in by_id:visit(i,set())
    return len(tasks)

if __name__=="__main__":
    d=json.loads((Path(__file__).parent/"backlog.json").read_text())
    print("Validated",validate(d),"tasks: unique IDs, valid dependencies, acyclic graph")
