"""P04 synthetic action; bounded disposable execution, inline verified receipt.

No user-selected files, commands, data, secrets, live services or scheduler.
A8 retains durable run state. Receipt is technical evidence, not A9 approval.
"""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

from . import engine
from workflows.contract import digest
from workflows.ledger import RUN_ID

SOURCE = Path(__file__).resolve().parent
REPO = SOURCE.parents[1]
FILES = ("engine.py", "research-experiment.schema.json", "fixture-profile.schema.json",
         "run-manifest.schema.json", "evidence-record.schema.json", "Snakefile", "requirements.txt")
MAX_RECEIPT = 128 * 1024

def timestamp():
    return datetime.now(timezone.utc).isoformat()

def _read(path):
    return engine.read_bytes(path)

def _sha(raw):
    return hashlib.sha256(raw).hexdigest()

def _json(raw):
    return json.loads(raw)

def _environment(work):
    return {"PATH":str(Path(sys.executable).parent)+":/usr/bin:/bin",
            "HOME":str(work), "TMPDIR":str(work), "PYTHONDONTWRITEBYTECODE":"1",
            "PYTHONHASHSEED":"0", "LC_ALL":"C.UTF-8", "TZ":"UTC"}

def _code_commit():
    # Controller-owned checkout; no caller-supplied git ref.
    p = subprocess.run(["/usr/bin/git","-C",str(REPO),"rev-parse","HEAD"],
                       env={"PATH":"/usr/bin:/bin"}, capture_output=True, text=True, check=True, timeout=5)
    sha = p.stdout.strip()
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise ValueError("invalid source revision")
    # Fail if the relevant tracked files differ from the named commit.
    subprocess.run(["/usr/bin/git","-C",str(REPO),"diff","--quiet","HEAD","--",
                    "integrations/research","workflows"],
                   env={"PATH":"/usr/bin:/bin"}, capture_output=True, check=True, timeout=5)
    return sha

def _identity(run_id, node_id, attempt, definition_digest):
    from workflows.library import research_fixture
    if not isinstance(run_id,str) or not RUN_ID.fullmatch(run_id) or node_id!="verify" or type(attempt) is not int or attempt!=1 or definition_digest!=digest(research_fixture()):
        raise PermissionError("unqualified research execution identity")

def collect(work, *, run_id, node_id, attempt, definition_digest, code_commit, started, finished, exit_code):
    _identity(run_id,node_id,attempt,definition_digest)
    if type(exit_code) is not int or exit_code != 0:
        raise ValueError("Snakemake failed")
    q=work/"qualification"
    # Verify the original and repeated outputs independently; never trust exit
    # status or the engine-produced comparison file alone.
    result=engine.compare(q/"first",q/"second",q/"input")
    if engine.load(q/"reproducibility.json")!=result or result["match"] is not True:
        raise ValueError("comparison receipt mismatch")
    protocol, protocol_sha, _=engine.input_bundle(q/"input")
    m=engine.verify(q/"first",q/"input")
    if m["environment"]!=engine.environment():
        raise ValueError("environment mismatch")
    # Bind the actual fixture to the built-in generator, not to user files.
    expected=work/"expected"
    engine.fixture(expected)
    for name in ("protocol.json","dataset.json","literature.json","transcript.json"):
        if _read(q/"input"/name)!=_read(expected/name):
            raise ValueError("unexpected synthetic input")
    # Independent deterministic reference recomputation; detect rehashed fake
    # metrics or reports even if both generated output directories agree.
    ref=work/"reference"
    engine.run(expected,ref)
    if engine.compare(q/"first",ref,expected)!=result:
        raise ValueError("reference mismatch")
    artifacts={}
    for name in sorted(engine.OUTPUTS|{"manifest.json"}):
        raw=_read(q/"first"/name)
        artifacts[name]={"sha256":_sha(raw),"content":raw.decode("utf-8")}
    for name in ("protocol.json","dataset.json","literature.json","transcript.json"):
        raw=_read(q/"input"/name)
        artifacts["input/"+name]={"sha256":_sha(raw),"content":raw.decode("utf-8")}
    raw=_read(q/"reproducibility.json")
    artifacts["reproducibility.json"]={"sha256":_sha(raw),"content":raw.decode("utf-8")}
    evidence={
        "schema_version":"1.0",
        "run_id":run_id,"node_id":node_id,"attempt_id":str(attempt),
        "definition_digest":definition_digest,"code_sha":code_commit,
        "protocol_sha256":protocol_sha,"source_digests":m["source_digests"],
        "code_digests":m["code_digests"],"environment":m["environment"],
        "observed_started_at":started,"observed_finished_at":finished,
        "exit_status":exit_code,
        "checks":{"snakemake_exit":"passed","source_binding":"passed","repeat_comparison":"passed",
                  "deterministic_reference":"passed","artifact_hashes":"passed"},
        "artifact_hashes":{k:v["sha256"] for k,v in artifacts.items()},
        "independent_reviewer":None,"independent_review":"pending",
        "scientific_review":"pending","classification":"synthetic-public",
        "external_transfer":"denied","additional_cost_usd":0,
    }
    artifact={"experiment_id":protocol["experiment_id"],"workflow_id":"P04-fixture",
              "evidence":evidence,"files":artifacts}
    verify_receipt(artifact,run_id=run_id,definition_digest=definition_digest)
    return {"verified":True,"artifact":artifact}

def verify_receipt(artifact, *, run_id, definition_digest):
    if len(engine.canonical(artifact))>MAX_RECEIPT:
        raise ValueError("receipt exceeds limit")
    if set(artifact)!={"experiment_id","workflow_id","evidence","files"} or artifact["workflow_id"]!="P04-fixture":
        raise ValueError("invalid research artifact")
    e=artifact["evidence"]
    _identity(run_id,e["node_id"],int(e["attempt_id"]),definition_digest)
    if e["run_id"]!=run_id or e["definition_digest"]!=definition_digest or e["schema_version"]!="1.0" or e["exit_status"]!=0 or e["independent_reviewer"] is not None or e["independent_review"]!="pending" or e["scientific_review"]!="pending" or e["classification"]!="synthetic-public" or e["external_transfer"]!="denied" or e["additional_cost_usd"]!=0:
        raise ValueError("receipt identity, scope or review mismatch")
    if not re.fullmatch(r"[a-f0-9]{40}",e["code_sha"]):
        raise ValueError("invalid commit")
    files=artifact["files"]
    required=engine.OUTPUTS|{"manifest.json","reproducibility.json"}|{"input/"+n for n in ("protocol.json","dataset.json","literature.json","transcript.json")}
    if set(files)!=required or set(e["artifact_hashes"])!=required:
        raise ValueError("missing or extra receipt file")
    for name,f in files.items():
        if set(f)!={"sha256","content"} or not isinstance(f["content"],str) or _sha(f["content"].encode("utf-8"))!=f["sha256"] or e["artifact_hashes"][name]!=f["sha256"]:
            raise ValueError("receipt file digest mismatch")
    m=_json(files["manifest.json"]["content"])
    engine.schema_validate(engine.MANIFEST_SCHEMA,m)
    p=_json(files["input/protocol.json"]["content"])
    engine.validate(p)
    if (m["experiment_id"]!=artifact["experiment_id"] or p["experiment_id"]!=artifact["experiment_id"] or
        e["protocol_sha256"]!=m["protocol_sha256"] or e["protocol_sha256"]!=files["input/protocol.json"]["sha256"] or
        e["source_digests"]!=m["source_digests"] or e["code_digests"]!=m["code_digests"] or e["environment"]!=m["environment"]):
        raise ValueError("manifest binding mismatch")
    if m["source_digests"]!={s["id"]:files["input/"+s["file"]]["sha256"] for s in p["sources"]} or m["artifacts"]!={n:files[n]["sha256"] for n in engine.OUTPUTS}:
        raise ValueError("source or artifact binding mismatch")
    if _json(files["reproducibility.json"]["content"])!={"match":True,"artifact_count":len(engine.OUTPUTS),"artifact_digests":m["artifacts"],"scientific_review":"pending"}:
        raise ValueError("repeat result mismatch")
    return True

def execute(*, run_id, node_id, attempt, definition_digest, timeout):
    _identity(run_id,node_id,attempt,definition_digest)
    if not 1<=timeout<=120:
        raise ValueError("insufficient bounded execution time")
    code=_code_commit()
    if importlib.metadata.version("snakemake")!="8.30.0":
        raise ValueError("unqualified Snakemake version")
    with tempfile.TemporaryDirectory(prefix="dvir-research-fixture-") as temp:
        work=Path(temp).resolve()
        for name in FILES:
            (work/name).write_bytes(_read(SOURCE/name))
        started=timestamp()
        p=subprocess.run([sys.executable,"-m","snakemake","--cores","1","--rerun-incomplete"],
                         cwd=work,env=_environment(work),stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=timeout,check=True)
        return collect(work,run_id=run_id,node_id=node_id,attempt=attempt,
                       definition_digest=definition_digest,code_commit=code,started=started,
                       finished=timestamp(),exit_code=p.returncode)
