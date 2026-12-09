"""Local read-only hardware and model probes; unavailable data stays null."""
import re
import subprocess
import os

def run(*args,env=None):
    try:
        p=subprocess.run(args,capture_output=True,text=True,timeout=4,env=env)
        return p.stdout if p.returncode==0 else None
    except (OSError,subprocess.TimeoutExpired):return None

def parse_displays(raw):
    if raw is None:return None
    result=[]
    for block in re.split(r"(?m)^Persistent screen id:",raw)[1:]:
        # Only current mode header, never list of alternative modes.
        header=block.split("Resolutions for rotation",1)[0]
        fields={}
        for k in ("Type","Resolution","Hertz","Rotation","Origin"):
            m=re.search(r"(?m)^"+k+r": (.*)$",header)
            fields[k]=m.group(1) if m else None
        if not fields["Type"]:continue
        def number(key):
            m=re.match(r"\d+",fields[key] or "")
            return int(m.group()) if m else None
        result.append({"name":fields["Type"],"resolution":fields["Resolution"],
                       "hz":number("Hertz"),"rotation":number("Rotation"),
                       "builtin":"built in" in fields["Type"].lower()})
    return result

def parse_vm(raw):
    if raw is None:return None
    m=re.search(r"page size of (\d+) bytes",raw)
    if not m:return None
    size=int(m.group(1))
    def get(name):
        m=re.search(r"(?m)^"+re.escape(name)+r":\s*(\d+)\.",raw)
        return int(m.group(1))*size if m else None
    return {"wired":get("Pages wired down"),"compressed":get("Pages occupied by compressor"),
            "free_pages_bytes":get("Pages free"),"anonymous":get("Anonymous pages"),
            "file_backed":get("File-backed pages")}

def parse_models(raw):
    if raw is None:return None
    rows=[]
    for line in raw.splitlines()[1:]:
        parts=re.split(r"\s{2,}",line.strip())
        if len(parts)>=4:
            rows.append({"name":parts[0],"size":parts[2],"modified":parts[3]})
    return rows

def snapshot():
    env={**os.environ,"OLLAMA_HOST":"127.0.0.1:11434"}
    load=run("/usr/sbin/sysctl","-n","vm.loadavg")
    return {"displays":parse_displays(run("/opt/homebrew/bin/displayplacer","list")),
            "vm":parse_vm(run("/usr/bin/vm_stat")),
            "cpu_load":load.strip() if load else None,
            "models":parse_models(run("/opt/homebrew/bin/ollama","list",env=env)),
            "loaded_models":parse_models(run("/opt/homebrew/bin/ollama","ps",env=env))}

