"""One bounded macOS measurement per invocation. No network, process control or personal data."""
import json,math,os,re,shutil,subprocess,tempfile,time
from pathlib import Path
from hardware import parse_vm
from resource_history import append
ROOT=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
def run(*args):
    try:
        p=subprocess.run(args,capture_output=True,text=True,timeout=6,env={"PATH":"/usr/bin:/usr/sbin:/bin","LC_ALL":"C"})
        return p.stdout if p.returncode==0 else None
    except (OSError,subprocess.TimeoutExpired):return None
def finite(v,lo=0,hi=100):
    try:
        n=float(v)
        return n if math.isfinite(n) and lo<=n<=hi else None
    except (ValueError,TypeError):return None
def cpu_busy(raw):
    matches=re.findall(r"CPU usage:.*?([0-9.]+)% idle",raw or "")
    idle=finite(matches[-1]) if len(matches)>=2 else None
    return round(100-idle,2) if idle is not None else None
def memory_free(raw):
    m=re.search(r"System-wide memory free percentage:\s*([0-9.]+)%",raw or "")
    return finite(m[1]) if m else None
def swap_bytes(raw):
    m=re.search(r"\bused\s*=\s*([0-9.]+)\s*([KMGTP])\b",raw or "")
    if not m:return None
    value=finite(m[1],hi=10**12)
    return round(value*1024**("KMGTP".index(m[2])+1)) if value is not None else None
def load1(raw):
    try:return finite(raw.strip("{} ").split()[0],hi=10**6)
    except (AttributeError,IndexError):return None
def collect():
    start=time.monotonic()
    disk=shutil.disk_usage("/System/Volumes/Data")
    vm=parse_vm(run("/usr/bin/vm_stat")) or {}
    sample={"source":"launchd-sampler-v1","disk_free":disk.free,"disk_total":disk.total,
            "wired":vm.get("wired"),"compressed":vm.get("compressed"),
            "load1":load1(run("/usr/sbin/sysctl","-n","vm.loadavg")),
            "cpu_busy_percent":cpu_busy(run("/usr/bin/top","-l","2","-s","1","-n","0")),
            "memory_free_percent":memory_free(run("/usr/bin/memory_pressure","-Q")),
            "swap_used_bytes":swap_bytes(run("/usr/sbin/sysctl","-n","vm.swapusage"))}
    sample["elapsed_ms"]=round((time.monotonic()-start)*1000)
    return sample
def main():
    sample=collect()
    data=append(ROOT/"resource-history.json",sample)
    print(json.dumps({"samples":len(data),"latest":data[-1]},allow_nan=False))
if __name__=="__main__":main()
