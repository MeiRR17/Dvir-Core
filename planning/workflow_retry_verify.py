"""Dagu retry and idempotency commissioning on a disposable synthetic job."""
import json,sys,tempfile,shlex,time,uuid,subprocess
from pathlib import Path
from release import REPO,STATE,write
sys.path.insert(0,str(REPO/"dashboard"))
from workflow_actions import run_dag
def main():
    with tempfile.TemporaryDirectory(prefix="dvir-retry-",dir="/private/tmp") as tmp:
        root=Path(tmp);script=root/"fixture.py";dag=root/"retry.yaml"
        script.write_text("""from pathlib import Path
import sys
p=Path(__file__).parent
attempt=p/'attempts'
n=int(attempt.read_text())+1 if attempt.exists() else 1
attempt.write_text(str(n))
if n==1:sys.exit(1)
try:
    with (p/'effect').open('x') as f:f.write('one synthetic effect')
except FileExistsError:pass
""")
        cmd=json.dumps(shlex.join(["/usr/bin/python3",str(script)]))
        dag.write_text("steps:\n  - name: synthetic-effect\n    command: "+cmd+"\n    retry_policy:\n      limit: 1\n      interval_sec: 1\n")
        start=time.monotonic()
        assert run_dag(dag,root,uuid.uuid4().hex)==0
        assert (root/"attempts").read_text()=="2"
        first=(root/"effect").stat()
        assert run_dag(dag,root,uuid.uuid4().hex)==0
        second=(root/"effect").stat()
        assert (root/"attempts").read_text()=="3" and first.st_ino==second.st_ino and first.st_mtime_ns==second.st_mtime_ns
        assert (root/"effect").read_text()=="one synthetic effect"
        data={"at":time.time(),"status":"verified","engine":"Dagu","retry_attempts":2,"replay_attempts":1,"effects":1,"duration_ms":round((time.monotonic()-start)*1000),"activepieces_tested":False,"scheduler_enabled":False}
    write(STATE,"workflow-retry-evidence.json",json.dumps(data).encode());print(json.dumps(data))
if __name__=="__main__":main()
