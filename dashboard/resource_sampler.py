"""One bounded macOS measurement per invocation. No network, process control or personal data."""
import json,math,os,re,shutil,subprocess,tempfile,time,ctypes,resource
from process_metrics import parse as parse_processes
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
def cpu_ticks():
    lib=ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    lib.mach_host_self.restype=ctypes.c_uint
    lib.host_statistics.argtypes=[ctypes.c_uint,ctypes.c_int,ctypes.POINTER(ctypes.c_int),ctypes.POINTER(ctypes.c_uint)]
    lib.host_statistics.restype=ctypes.c_int
    values=(ctypes.c_uint*4)()
    count=ctypes.c_uint(4)
    result=lib.host_statistics(lib.mach_host_self(),3,ctypes.cast(values,ctypes.POINTER(ctypes.c_int)),ctypes.byref(count))
    if result!=0 or count.value!=4:raise OSError("host_statistics failed")
    return tuple(values)
def cpu_delta(before,after):
    if len(before)!=4 or len(after)!=4:return None
    delta=[(b-a)%(2**32) for a,b in zip(before,after)]
    total=sum(delta)
    return round(100*(total-delta[2])/total,2) if total else None
def native_cpu_busy():
    try:
        before=cpu_ticks()
        time.sleep(1)
        return cpu_delta(before,cpu_ticks())
    except (OSError,AttributeError):return None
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
    def cpu_time():
        a=resource.getrusage(resource.RUSAGE_SELF);b=resource.getrusage(resource.RUSAGE_CHILDREN)
        return a.ru_utime+a.ru_stime+b.ru_utime+b.ru_stime
    cpu_start=cpu_time()
    disk=shutil.disk_usage("/System/Volumes/Data")
    vm=parse_vm(run("/usr/bin/vm_stat")) or {}
    sample={"source":"launchd-sampler-v1","disk_free":disk.free,"disk_total":disk.total,
            "wired":vm.get("wired"),"compressed":vm.get("compressed"),
            "load1":load1(run("/usr/sbin/sysctl","-n","vm.loadavg")),
            "cpu_busy_percent":native_cpu_busy(),
            "memory_free_percent":memory_free(run("/usr/bin/memory_pressure","-Q")),
            "swap_used_bytes":swap_bytes(run("/usr/sbin/sysctl","-n","vm.swapusage"))}
    processes=parse_processes(run("/bin/ps","-axo","pid=,uid=,pcpu=,rss=,comm="),os.getuid())
    sample["collector_cpu_ms"]=round((cpu_time()-cpu_start)*1000,1)
    sample["elapsed_ms"]=round((time.monotonic()-start)*1000)
    return sample,processes
def main():
    sample,processes=collect()
    data=append(ROOT/"resource-history.json",sample)
    if data[-1].get("source")=="launchd-sampler-v1":
        fd,tmp=tempfile.mkstemp(prefix=".process-metrics-",dir=ROOT)
        with os.fdopen(fd,"w") as f:json.dump({"at":time.time(),"processes":processes},f,allow_nan=False)
        os.replace(tmp,ROOT/"process-metrics.json")
    print(json.dumps({"samples":len(data),"latest":data[-1]},allow_nan=False))
if __name__=="__main__":main()
