"""One authorized macOS worker sample, using the existing resource sampler."""
import argparse
import json
import re
import time
from resource_sampler import collect,run
from resource_intelligence import VERSION,alias

def probe(worker_id):
    if not alias(worker_id):raise ValueError("worker alias required")
    s,_=collect()
    raw=run("/usr/sbin/sysctl","-n","hw.memsize")
    gpu=run("/usr/sbin/system_profiler","SPDisplaysDataType")
    cores=re.search(r"Total Number of Cores:\s*(\d+)",gpu or "")
    return {"schema_version":VERSION,"worker":{"id":worker_id,"observed_at":time.time(),
            "available":True,"authorized":False,"capabilities":[],"data_classes":[],
            "cpu_busy_percent":s.get("cpu_busy_percent"),"memory_free_percent":s.get("memory_free_percent"),
            "swap_used_bytes":s.get("swap_used_bytes"),"disk_free_bytes":s.get("disk_free"),
            "disk_total_bytes":s.get("disk_total"),"ram_total_bytes":int(raw.strip()) if raw and raw.strip().isdigit() else None,
            "gpu_cores":int(cores[1]) if cores else None,"gpu_busy_percent":None,
            "source":"existing_macos_resource_sampler"}}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--worker",required=True)
    print(json.dumps(probe(p.parse_args().worker),allow_nan=False))
