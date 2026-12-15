"""Offline scientific fixture runner. No scheduler, network, credentials or private-data access."""
import argparse
import hashlib
import importlib.metadata
import json
import math
import platform
import re
import sys
from pathlib import Path
from statistics import mean

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent
SCHEMA = ROOT / "research-experiment.schema.json"
PROFILE = ROOT / "fixture-profile.schema.json"
MANIFEST_SCHEMA = ROOT / "run-manifest.schema.json"
EVIDENCE_SCHEMA = ROOT / "evidence-record.schema.json"
MAX_BYTES = 2_000_000
ALLOWED_FILES = {"dataset.json", "literature.json", "transcript.json"}
OUTPUTS = {"literature.json", "statistics.json", "learning.json", "evidence.json", "report.md"}

def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def write_json(path, value):
    path.write_bytes(canonical(value))

def read_bytes(path):
    if any(p.is_symlink() for p in (path, *path.parents)) or not path.is_file():
        raise ValueError("Expected regular non-symlink input")
    with path.open("rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Input exceeds fixture byte budget")
    return data

def load(path):
    return json.loads(read_bytes(path))

def schema_validate(path, value):
    Draft202012Validator(load(path)).validate(value)

def validate(protocol):
    schema_validate(SCHEMA, protocol)
    schema_validate(PROFILE, protocol)
    if sorted(x["name"] for x in protocol["outputs"]) != sorted(OUTPUTS) or not all(x["required"] for x in protocol["outputs"]):
        raise ValueError("Fixture output contract mismatch")
    ids = [s["id"] for s in protocol["sources"]]
    roles = [s["role"] for s in protocol["sources"]]
    if len(set(ids)) != len(ids) or sorted(roles) != ["dataset", "literature", "transcript"]:
        raise ValueError("Duplicate IDs or incomplete fixture source roles")
    for s in protocol["sources"]:
        if s["file"] != s["role"] + ".json" or s["file"] not in ALLOWED_FILES:
            raise ValueError("Unexpected source path")
        if s["catalog_ref"] is not None:
            raise ValueError("Live catalog access not commissioned in fixture profile")
    if protocol["workflow"] != "P04":
        raise ValueError("Composite fixture entrypoint is P04; P05/P06/P07 are substeps")
    return protocol

def catalog_reference(record, *, approved, catalog_version):
    """Pure projection of an existing normalized catalog record; never reads a path."""
    if approved is not True or record.get("decision") not in {"LOCAL_ONLY", "DRIVE_ARCHIVE", "GIT_TRACKED", "UPSTREAM_REFERENCE"}:
        raise ValueError("Catalog use requires separately approved scope and rights")
    if record.get("kind") != "file" or record.get("privacy") not in {"private", "restricted"} or not isinstance(record.get("rights"), str) or not record["rights"].strip():
        raise ValueError("Unrecognized catalog record")
    if not re.fullmatch(r"[a-f0-9]{64}", str(record.get("sha256", ""))):
        raise ValueError("Catalog content must have a verified digest")
    if not re.fullmatch(r"[a-f0-9]{32}", str(record.get("id", ""))) or not re.fullmatch(r"[a-f0-9]{32}", str(record.get("source_id", ""))):
        raise ValueError("Invalid catalog identity")
    if not re.fullmatch(r"[a-f0-9]{40,64}", catalog_version):
        raise ValueError("Catalog revision must be pinned")
    return {"catalog_ref": record["id"], "source_ref": record["source_id"],
            "catalog_version": catalog_version, "sha256": record["sha256"],
            "classification": record["privacy"], "external_transfer": "denied"}
 
def fixture(root):
    root.mkdir(mode=0o700, parents=False, exist_ok=False)
    # 80 invented rows. No historical, real hotel or personal data.
    rows = []
    for day in range(80):
        score = day % 8
        rows.append({"day": day, "row_id": "row-%03d" % day, "risk": score,
                     "risk_available_days_before": 7, "label": int(score >= 4)})
    texts = [
        {"id":"fixture-note-1","title":"Synthetic decision rule","text":"Risk is available seven days before the decision. The synthetic outcome is one when risk is at least four.",
         "screen":"include","reason":"Directly describes the invented fixture"},
        {"id":"fixture-note-2","title":"Synthetic limitation","text":"A retrospective prediction is not evidence that an intervention causes benefit.",
         "screen":"include","reason":"Relevant interpretation limitation"},
        {"id":"fixture-note-3","title":"Irrelevant synthetic note","text":"A triangle has three sides.",
         "screen":"exclude","reason":"Outside review question"}]
    transcript = {"kind":"provided_fixture_transcript","language":"en","segments":[
        {"id":"s1","start":0,"end":5,"text":"Training precedes validation."},
        {"id":"s2","start":5,"end":10,"text":"Holdout results must not select a threshold."},
        {"id":"s3","start":10,"end":15,"text":"Prediction does not establish causation."}]}
    sources = []
    for role, value in [("dataset",rows),("literature",texts),("transcript",transcript)]:
        name = role + ".json"
        write_json(root / name, value)
        sources.append({"id":"fixture-"+role,"role":role,"classification":"synthetic-public",
                        "rights":"fixture-only","sha256":digest(read_bytes(root/name)),
                        "file":name,"catalog_ref":None})
    protocol = {"schema_version":"1.0","experiment_id":"synthetic-temporal-v1",
                "protocol_version":"1.0","project_ref":"public-fixture","workflow":"P04","mode":"fixture",
                "question":"Can a frozen threshold predict an invented binary outcome?",
                "hypotheses":["A validation-selected threshold will beat a constant-negative baseline."],
                "sources":sources,
                "methodology":{"design":"Deterministic synthetic binary outcome fixture","unit_of_analysis":"Synthetic booking row","primary_endpoint":"F1","validation_strategy":"Disjoint chronological train, validation, holdout; threshold selection only on validation","uncertainty_method":"Illustrative Wilson interval for recall","sensitivity_analyses":["Adjacent thresholds on validation"],"limitations":["Artificial label; no causal or empirical conclusion"]},
                "outputs":[{"name":n,"media_type":"text/markdown" if n.endswith(".md") else "application/json","required":True} for n in sorted(OUTPUTS)],
                "parameters":{"seed":42,"decision_day":7,"train_before":40,"validation_before":60,
                              "thresholds":[2,4,6],"primary_metric":"validation_f1",
                              "unit":"synthetic_booking_row"},
                "policy":{"external_transfer":"denied","additional_cost_usd":0,
                          "publication_allowed":False,"max_rows":1000}}
    write_json(root/"protocol.json", validate(protocol))

def input_bundle(root):
    protocol_raw = read_bytes(root/"protocol.json")
    protocol = validate(json.loads(protocol_raw))
    data = {}
    for source in protocol["sources"]:
        raw = read_bytes(root/source["file"])
        if digest(raw) != source["sha256"]:
            raise ValueError("Source digest mismatch")
        data[source["role"]] = json.loads(raw)
    return protocol, digest(protocol_raw), data

def literature(records, source):
    if not isinstance(records,list) or not records or len(records)>100:
        raise ValueError("Invalid literature fixture")
    ids = set()
    selected, rejected, evidence = [], [], []
    for r in records:
        if set(r) != {"id","title","text","screen","reason"} or r["id"] in ids or not all(isinstance(v,str) and v for v in r.values()):
            raise ValueError("Duplicate or malformed literature record")
        ids.add(r["id"])
        entry = {"record_id":r["id"],"title":r["title"],"reason":r["reason"]}
        if r["screen"] == "include":
            selected.append(entry)
            evidence.append({"claim_id":"claim-"+r["id"],"source_id":source["id"],
                             "source_sha256":source["sha256"],"anchor":r["id"],
                             "quotation":r["text"],"verification":"exact-fixture-text"})
        elif r["screen"] == "exclude":
            rejected.append(entry)
        else:
            raise ValueError("Missing explicit screening decision")
    for item in evidence:
        schema_validate(EVIDENCE_SCHEMA, item)
    return {"search_mode":"provided synthetic corpus; no live discovery",
            "criteria":"decision rules and interpretation of prediction",
            "identified":len(records),"included":selected,"excluded":rejected,
            "review_status":"human_review_required"}, evidence

def binary_metrics(rows, threshold):
    pairs = [(r["label"], int(threshold is not None and r["risk"]>=threshold)) for r in rows]
    tp = sum(y==p==1 for y,p in pairs)
    tn = sum(y==p==0 for y,p in pairs)
    fp = sum(y==0 and p==1 for y,p in pairs)
    fn = sum(y==1 and p==0 for y,p in pairs)
    def ratio(a,b): return a/b if b else None
    def wilson(k,n):
        if not n: return None
        z=1.959963984540054
        p=k/n; den=1+z*z/n
        mid=(p+z*z/(2*n))/den
        half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
        return [max(0,mid-half),min(1,mid+half)]
    return {"n":len(rows),"tp":tp,"tn":tn,"fp":fp,"fn":fn,
            "accuracy":ratio(tp+tn,len(rows)), "precision":ratio(tp,tp+fp),
            "recall":ratio(tp,tp+fn),"f1":ratio(2*tp,2*tp+fp+fn),
            "recall_wilson95":wilson(tp,tp+fn)}

def statistical(rows, params, max_rows):
    if not isinstance(rows,list) or not 0<len(rows)<=max_rows:
        raise ValueError("Invalid row count")
    ids=set(); days=set()
    for r in rows:
        if not isinstance(r,dict) or set(r)!={"day","row_id","risk","risk_available_days_before","label"}:
            raise ValueError("Unexpected feature or missing data")
        if any(type(r[k]) is not int for k in ("day","risk","label","risk_available_days_before")) or not isinstance(r["row_id"],str):
            raise ValueError("Invalid row type")
        if r["row_id"] in ids or r["day"] in days or r["label"] not in (0,1) or not 0<=r["risk"]<=7:
            raise ValueError("Duplicate row/day or invalid value")
        if r["risk_available_days_before"] < params["decision_day"]:
            raise ValueError("Feature unavailable at decision time")
        ids.add(r["row_id"]); days.add(r["day"])
    train=[r for r in rows if r["day"]<params["train_before"]]
    val=[r for r in rows if params["train_before"]<=r["day"]<params["validation_before"]]
    test=[r for r in rows if r["day"]>=params["validation_before"]]
    if any(set(r["label"] for r in split)!={0,1} for split in (train,val,test)):
        raise ValueError("Each split must contain both classes")
    # Candidate thresholds are predeclared, no holdout-dependent selection.
    grid=[{"threshold":t,"metrics":binary_metrics(val,t)} for t in params["thresholds"]]
    selected=max(grid,key=lambda x:(x["metrics"]["f1"],-x["threshold"]))["threshold"]
    def eda(split):
        return {"n":len(split),"positives":sum(r["label"] for r in split),
                "risk_mean":mean(r["risk"] for r in split),
                "day_min":min(r["day"] for r in split),"day_max":max(r["day"] for r in split)}
    return {"eda":{"train":eda(train),"validation":eda(val),"holdout":eda(test)},
            "selection":{"metric":"validation_f1","grid":grid,"threshold":selected},
            "holdout":{"selected":binary_metrics(test,selected),"constant_negative":binary_metrics(test,None)},
            "sensitivity":[{"threshold":t,"validation":binary_metrics(val,t)} for t in (selected-1,selected+1)],
            "method_review":{"status":"human_review_required",
                "checks":["unique rows/days","strict temporal split","both classes","decision-time availability","validation-only selection"],
                "limitations":["invented deterministic label; no empirical generalization",
                    "Wilson interval is illustrative and assumes independent Bernoulli observations",
                    "no causal intervention or economic benefit inferred","threshold is predeclared, not a fitted model"]}}

def learning(transcript, source):
    if transcript.get("kind")!="provided_fixture_transcript" or transcript.get("language")!="en":
        raise ValueError("Only supplied transcript fixture is commissioned")
    segs=transcript.get("segments",[])
    if not isinstance(segs,list) or not 0<len(segs)<=100:
        raise ValueError("Invalid transcript")
    last=0; ids=set()
    for s in segs:
        if set(s)!={"id","start","end","text"} or s["id"] in ids or not isinstance(s["text"],str) or not s["text"] or type(s["start"]) is not int or type(s["end"]) is not int or not last<=s["start"]<s["end"]:
            raise ValueError("Invalid segment")
        last=s["end"];ids.add(s["id"])
    # Extractive, source-bound exercise generation; no AI or fabricated ASR.
    cards=[]
    for s in segs:
        cards.append({"question":"State the rule in segment "+s["id"]+".",
                      "answer":s["text"],"source_id":source["id"],"source_sha256":source["sha256"],
                      "anchor":s["id"],"start":s["start"],"end":s["end"]})
    return {"transcription_status":"provided fixture; actual ASR not executed",
            "summary":[{"text":s["text"],"anchor":s["id"]} for s in segs],
            "exercises":cards,"exam":{"questions":[{"id":i+1,"question":c["question"]} for i,c in enumerate(cards)],
            "answer_key":cards},"review_status":"human_review_required"}

def code_digests():
    paths = (Path(__file__), SCHEMA, PROFILE, MANIFEST_SCHEMA, EVIDENCE_SCHEMA, ROOT/"Snakefile", ROOT/"requirements.txt")
    return {p.name:digest(read_bytes(p)) for p in paths}

def environment():
    packages=sorted((d.metadata["Name"].lower(),d.version) for d in importlib.metadata.distributions() if d.metadata["Name"])
    return {"python":platform.python_version(),"implementation":platform.python_implementation(),
            "jsonschema":importlib.metadata.version("jsonschema"),"packages_sha256":digest(canonical(packages))}

def run(input_root, out):
    protocol, protocol_sha, data = input_bundle(input_root)
    source={s["role"]:s for s in protocol["sources"]}
    lit,evidence=literature(data["literature"],source["literature"])
    stats=statistical(data["dataset"],protocol["parameters"],protocol["policy"]["max_rows"])
    learn=learning(data["transcript"],source["transcript"])
    # All computations succeed before creating an exclusive output directory.
    out.mkdir(mode=0o700, parents=False, exist_ok=False)
    for name,value in [("literature.json",lit),("statistics.json",stats),("learning.json",learn),("evidence.json",evidence)]:
        write_json(out/name,value)
    h=stats["holdout"]["selected"]
    report=("# Reproducible synthetic research fixture\n\n"
            "No real research data or causal intervention; scientific approval pending.\n\n"
            f"Protocol SHA-256: {protocol_sha}\n\n"
            f"Threshold selected on validation: {stats['selection']['threshold']}\n\n"
            f"Holdout rows: {h['n']}; TP: {h['tp']}; TN: {h['tn']}; FP: {h['fp']}; FN: {h['fn']}.\n\n"
            f"Recall: {h['recall']}; F1: {h['f1']}; baseline F1: {stats['holdout']['constant_negative']['f1']}.\n\n"
            f"Literature screened: {lit['identified']}; included: {len(lit['included'])}. "
            f"Learning exercises: {len(learn['exercises'])}.\n\n"
            "See statistics.json for EDA, sensitivity, uncertainty and assumptions; "
            "evidence.json for exact source anchors; learning.json for transcript and answer keys.\n")
    (out/"report.md").write_text(report,encoding="utf-8")
    manifest={"schema_version":"1.0","experiment_id":protocol["experiment_id"],
              "protocol_sha256":protocol_sha,"source_digests":{s["id"]:s["sha256"] for s in protocol["sources"]},
              "code_digests":code_digests(),
              "environment":environment(),
              "parameters":protocol["parameters"],"artifacts":{n:digest(read_bytes(out/n)) for n in sorted(OUTPUTS)},
              "scientific_review":"pending","publication_allowed":False,"external_transfer":"denied"}
    schema_validate(MANIFEST_SCHEMA, manifest)
    write_json(out/"manifest.json",manifest)

def verify(out, inputs=None):
    m=load(out/"manifest.json")
    schema_validate(MANIFEST_SCHEMA, m)
    if m["code_digests"] != code_digests():
        raise ValueError("Code digest mismatch")
    if inputs is not None:
        p, h, data = input_bundle(inputs)
        if m["protocol_sha256"] != h or m["experiment_id"] != p["experiment_id"] or m["parameters"] != p["parameters"] or m["source_digests"] != {s["id"]:s["sha256"] for s in p["sources"]}:
            raise ValueError("Manifest is not bound to input protocol")
        source = next(s for s in p["sources"] if s["role"] == "literature")
        _, expected = literature(data["literature"], source)
        if load(out/"evidence.json") != expected:
            raise ValueError("Evidence is not bound to source text")
    actual = {p.name for p in out.iterdir()}
    # Snakemake directory outputs carry an engine-owned timestamp marker.
    marker = out / ".snakemake_timestamp"
    if marker.exists() and marker.is_file() and not marker.is_symlink() and marker.stat().st_size == 0:
        actual.discard(marker.name)
    if set(m["artifacts"])!=OUTPUTS or actual!=OUTPUTS|{"manifest.json"}:
        raise ValueError("Missing or unexpected artifacts")
    for n,h in m["artifacts"].items():
        if digest(read_bytes(out/n))!=h:
            raise ValueError("Artifact hash mismatch")
    return m

def compare(a,b,inputs=None):
    x,y=verify(a,inputs),verify(b,inputs)
    if canonical(x)!=canonical(y):
        raise ValueError("Repeat manifests differ")
    return {"match":True,"artifact_count":len(x["artifacts"]),"artifact_digests":x["artifacts"],
            "scientific_review":"pending"}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    f=sub.add_parser("fixture");f.add_argument("root",type=Path)
    r=sub.add_parser("run");r.add_argument("root",type=Path);r.add_argument("out",type=Path)
    c=sub.add_parser("compare");c.add_argument("a",type=Path);c.add_argument("b",type=Path);c.add_argument("--inputs",type=Path)
    args=parser.parse_args()
    if args.action=="fixture": fixture(args.root)
    elif args.action=="run": run(args.root,args.out)
    else: print(canonical(compare(args.a,args.b,args.inputs)).decode(),end="")

if __name__=="__main__":
    main()
