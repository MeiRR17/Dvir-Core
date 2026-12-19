import argparse
import json
import os
from pathlib import Path
import subprocess
import time

MODELS = (
    "ollama/hf.co/dicta-il/DictaLM-3.0-Nemotron-12B-Instruct-GGUF:latest",
    "ollama/hf.co/dicta-il/DictaLM-3.0-24B-Thinking-GGUF:latest",
    "ollama/qwen3.5:27b",
)

def validate(raw, expected):
    def unique(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError("duplicate key")
            obj[k] = v
        return obj
    try:
        obj = json.loads(raw, object_pairs_hook=unique)
    except (ValueError, TypeError):
        return False
    return obj == expected

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--node", required=True)
    p.add_argument("--entrypoint", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--repeats", type=int, choices=(1, 2, 3), default=1)
    a = p.parse_args()
    fixtures = json.loads(Path(__file__).with_name("openclaw_evidence_fixtures.json").read_text())
    assert fixtures["synthetic"] is True
    with open(a.output, "x", encoding="utf-8") as out:
        for model in MODELS:
            for case in fixtures["cases"]:
                for repeat in range(a.repeats):
                    prompt = ("טקסט סינתטי בלבד. החזר JSON גולמי בלבד עם source_ids (מערך מזהי מקורות לפי סדר הופעה) ו-status: unknown, partial, conflict, completed. טענה ללא רשומה אינה ביצוע. " + case["text"])
                    start = time.monotonic()
                    row = {"model": model, "case": case["id"], "repeat": repeat, "ok": False}
                    try:
                        r = subprocess.run([a.node, a.entrypoint, "infer", "model", "run", "--gateway", "--model", model, "--prompt", prompt, "--json"], capture_output=True, text=True, timeout=180)
                        data = json.loads(r.stdout)
                        raw = data["outputs"][0]["text"]
                        row.update(output=raw, usage=data.get("usage"), ok=(r.returncode == 0 and data.get("ok") is True and data.get("provider") == "ollama" and data.get("model") == model.split("/", 1)[1] and validate(raw, case["expected"])))
                    except (ValueError, KeyError, IndexError, TypeError, OSError, subprocess.TimeoutExpired) as exc:
                        row["error"] = type(exc).__name__
                    row["seconds"] = round(time.monotonic()-start, 3)
                    out.write(json.dumps(row, ensure_ascii=False)+"\n")
                    out.flush()
                    print(model, case["id"], repeat, row["ok"], flush=True)
if __name__ == "__main__":
    main()
