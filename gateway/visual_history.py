"""Compare verified synthetic CI screenshot bundles; byte changes are not UX judgments."""
import argparse
import json
from screenshot_bundle import inspect

def compare(older,newer):
    if older["state"]!="consistent" or newer["state"]!="consistent":
        raise ValueError("Verify both bundles first")
    if int(older["workflow_run_id"])>=int(newer["workflow_run_id"]):
        raise ValueError("Expected strictly ordered distinct run IDs")
    before={entry["filename"]:entry for entry in older["images"]}
    after={entry["filename"]:entry for entry in newer["images"]}
    rows=[]
    for name in sorted(before.keys()|after.keys()):
        a,b=before.get(name),after.get(name)
        if a is None:state="newly_captured"
        elif b is None:state="not_captured_in_newer"
        elif a["sha256"]==b["sha256"]:state="identical_bytes"
        elif (a["width"],a["height"])!=(b["width"],b["height"]):state="dimensions_and_bytes_changed"
        else:state="bytes_changed"
        rows.append({"filename":name,"state":state,
                     "older_dimensions":[a["width"],a["height"]] if a else None,
                     "newer_dimensions":[b["width"],b["height"]] if b else None,
                     "older_sha256":a["sha256"] if a else None,
                     "newer_sha256":b["sha256"] if b else None})
    return {"schema_version":1,"kind":"synthetic_visual_history",
            "older":{"commit":older["commit"],"run_id":older["workflow_run_id"],"archive_sha256":older["archive_sha256"]},
            "newer":{"commit":newer["commit"],"run_id":newer["workflow_run_id"],"archive_sha256":newer["archive_sha256"]},
            "captures":rows,"shared_captures":len(before.keys()&after.keys()),
            "both_expected_archive_digests_matched":older["expected_archive_digest_matched"] and newer["expected_archive_digest_matched"],
            "pixel_comparison_performed":False,"fixture_equivalence_verified":False,
            "improvement_verified":False,"absence_proves_feature_removal":False,
            "owner_mac_commissioned":False,"production_ready":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for side in ("older","newer"):
        parser.add_argument("--"+side,required=True)
        parser.add_argument("--"+side+"-commit",required=True)
        parser.add_argument("--"+side+"-run",required=True)
        parser.add_argument("--"+side+"-sha256",required=True)
    args=parser.parse_args()
    try:
        reports=[inspect(getattr(args,side),getattr(args,side+"_commit"),getattr(args,side+"_run"),getattr(args,side+"_sha256")) for side in ("older","newer")]
        print(json.dumps(compare(*reports),indent=2))
        return 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        print(json.dumps({"state":"rejected"}))
        return 1

if __name__=="__main__":raise SystemExit(main())
