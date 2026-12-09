"""Fixed read-only productivity operations for the authenticated local terminal.
No raw MCP forwarding, caller paths, commands, URLs, credentials, or prompts.
"""
import json,math,urllib.request,urllib.error
URL="http://127.0.0.1:8766/api/status"
MAX_BYTES=4*1024*1024
SERVICES={"uptime-kuma","activepieces","paperless","searxng","open-webui"}
STATUSES={"running","dependent-running","prepared","not prepared","engine unavailable","unknown"}
EVIDENCE={"mcp-handshake-passed","functional-test-passed","smoke-passed","http-verified","signature-verified","installed","existing-verified","verified","probe-failed","not-detected"}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise urllib.error.URLError("Redirect refused")
def snapshot():
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with op.open(URL,timeout=25) as r:
        raw=r.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError("Snapshot exceeds budget")
    d=json.loads(raw)
    if not isinstance(d,dict) or d.get("schema_version")!="1.0":raise ValueError("Unsupported contract")
    return d
def number(n):
    return n if type(n) in (int,float) and math.isfinite(n) and n>=0 else None
def get_overview(d):
    tasks=(d.get("roadmap") or {}).get("tasks",[])
    counts={s:sum(t.get("status")==s for t in tasks) for s in ("accepted","partial","planned","blocked")}
    return {"snapshot_at":d.get("at"),"task_counts":counts,"tool_candidates":len(d["registry"]),
            "workspace_last_exit":d.get("workspace",{}).get("last_exit"),
            "project_checkouts":len(d.get("projects",{}).get("projects",[])),
            "project_snapshot_at":d.get("projects",{}).get("at")}
def get_services(d):
    return {"snapshot_at":d.get("at"),"services":[{"key":s["key"],"state":s["status"] if s.get("status") in STATUSES else "unknown",
             "previous_http_verification":s.get("verified_at")} for s in d["local_services"] if s.get("key") in SERVICES]}
def get_resources(d):
    disk=d["disk"]; samples=d.get("resource_history",[])
    latest=next((x for x in reversed(samples) if x.get("source")=="launchd-sampler-v1"),{})
    return {"snapshot_at":d.get("at"),"disk_free_bytes":number(disk.get("free")),"disk_total_bytes":number(disk.get("total")),
            "sample_epoch":number(latest.get("epoch")),"cpu_busy_percent":number(latest.get("cpu_busy_percent")),
            "swap_used_bytes":number(latest.get("swap_used_bytes")),"memory_free_diagnostic_percent":number(latest.get("memory_free_percent"))}
def get_tool(d,rank):
    if type(rank) is not int or not 1<=rank<=50:raise ValueError("Rank must be 1–50")
    row=next((x for x in d["registry"] if x.get("rank")==rank),None)
    if row is None:raise ValueError("Candidate unavailable")
    e=row.get("evidence") or {};status=e.get("status")
    return {"rank":rank,"detected":row.get("detected") if type(row.get("detected")) is bool else None,
            "evidence_recorded":bool(e),"evidence_status":status if status in EVIDENCE else "other" if e else None,
            "evidence_at":row.get("evidence_at"),"full_integration_attested":False}
def dispatch(name,args,loader=snapshot):
    if not isinstance(args,dict):raise ValueError("Object arguments required")
    if name=="productivity_tool_status":
        if set(args)!={"rank"} or type(args["rank"]) is not int or not 1<=args["rank"]<=50:raise ValueError("Rank must be 1–50")
        return get_tool(loader(),args["rank"])
    readers={"productivity_overview":get_overview,"productivity_services":get_services,"productivity_resources":get_resources}
    if name not in readers or args:raise ValueError("Unknown tool or arguments")
    return readers[name](loader())
