"""Versioned snapshot envelope and defensive shape validation, standard library only."""
from datetime import datetime
VERSION="1.0"
REQUIRED={
    "at":str,"disk":dict,"local_services":list,"container_engine":(str,type(None)),
    "knowledge":(dict,type(None)),"workflow":(dict,type(None)),"gateway":(dict,type(None)),
    "agent_deck":(dict,type(None)),"hardware":dict,"projects":dict,"resource_history":list,
    "roadmap":(dict,type(None)),"memory_bytes":(int,type(None)),"swap":(str,type(None)),
    "workspace":dict,"cleanup_review":list,"storage":dict,"modules":list,"registry":list,
}
SOURCES={
    "disk":{"kind":"observed","source":"macOS disk_usage","units":"bytes"},
    "memory_bytes":{"kind":"observed","source":"sysctl hw.memsize","units":"bytes"},
    "swap":{"kind":"observed","source":"sysctl vm.swapusage","units":"source-formatted"},
    "hardware":{"kind":"observed","source":"displayplacer, vm_stat, sysctl, local Ollama"},
    "workspace":{"kind":"mixed","source":"launchctl and saved workspace state"},
    "local_services":{"kind":"mixed","source":"Docker app state and saved HTTP commissioning evidence"},
    "container_engine":{"kind":"observed","source":"dedicated Docker context"},
    "registry":{"kind":"mixed","source":"candidate inventory and saved verification records"},
    "projects":{"kind":"saved","source":"explicit local Git inventory refresh; verified Dvir-Core worktree mapping","timestamp_field":"at"},
    "resource_history":{"kind":"history","source":"periodic local macOS samples and earlier API observations","timestamp_field":"epoch"},
    "gateway":{"kind":"saved","source":"bounded local Gateway task records"},
    "agent_deck":{"kind":"observed","source":"Agent Deck managed sessions only"},
    "knowledge":{"kind":"saved","source":"local index count"},
    "workflow":{"kind":"saved","source":"last Dagu workflow result"},
    "storage":{"kind":"saved","source":"bounded storage scan reports","timestamp_field":"at"},
    "cleanup_review":{"kind":"derived","source":"storage reports; not reclaimable byte estimates"},
    "modules":{"kind":"mixed","source":"capability evidence; not full integration"},
    "roadmap":{"kind":"plan","source":"versioned repository backlog; proposed owners"},
}
def validate(data):
    for k,kind in REQUIRED.items():
        if k not in data or not isinstance(data[k],kind):raise ValueError("Invalid snapshot field: "+k)
    if data.get("schema_version")!=VERSION:raise ValueError("Unsupported snapshot version")
    datetime.fromisoformat(data["at"].replace("Z","+00:00"))
    d=data["disk"]
    if any(type(d.get(k)) is not int or d[k]<0 for k in ("total","used","free")):raise ValueError("Invalid disk units")
    if not d["total"] or d["used"]+d["free"]!=d["total"]:raise ValueError("Inconsistent disk totals")
    for key in ("targets",):
        if not isinstance(data["storage"].get(key),list):raise ValueError("Invalid storage shape")
    if not isinstance(data["projects"].get("projects"),list):raise ValueError("Invalid project inventory")
    ranks=[r.get("rank") for r in data["registry"]]
    if any(type(r) is not int for r in ranks) or len(set(ranks))!=len(ranks):raise ValueError("Invalid tool IDs")
    keys=[r.get("key") for r in data["local_services"]]
    if any(not isinstance(k,str) for k in keys) or len(set(keys))!=len(keys):raise ValueError("Invalid service IDs")
    for s in data["local_services"]:
        if type(s.get("port")) is not int or not 1<=s["port"]<=65535:raise ValueError("Invalid service port")
        if s.get("status") not in ("running","prepared","not prepared","engine unavailable","unknown","dependent-running"):raise ValueError("Invalid service status")
    return data

def envelope(data):
    data={**data,"schema_version":VERSION,"provenance":SOURCES}
    return validate(data)
