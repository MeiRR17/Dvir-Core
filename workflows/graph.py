"""Pure React Flow projection. Layout is presentation only, never execution state."""
from .contract import validate,digest
from .library import qualified_fixture

def graph(definition):
    order=validate(definition)
    by_id={n["id"]:n for n in definition["nodes"]}
    depth,counts,nodes,edges={},{},[],[]
    for id in order:
        n=by_id[id]
        level=max((depth[p]+1 for p in n["depends_on"]),default=0)
        depth[id]=level
        row=counts.get(level,0)
        counts[level]=row+1
        nodes.append({"id":id,"position":{"x":level*220,"y":row*110},
                      "data":{"label":id,"action":n["action"],"timeout_s":n["timeout_s"],
                              "max_attempts":n["max_attempts"],"approval_required":n["approval_required"]}})
        for dep in n["depends_on"]:
            edges.append({"id":dep+"->"+id,"source":dep,"target":id})
    return {"schema_version":"1.0","definition_digest":digest(definition),
            "nodes":nodes,"edges":edges,"executable":qualified_fixture(definition)}
