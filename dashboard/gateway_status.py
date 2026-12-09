"""Bounded, read-only aggregate of Gateway records; no prompts, IDs or account information."""
from collections import Counter
import json
from pathlib import Path

def summarize(root):
    root=Path(root)
    if not root.is_dir():return None
    try:
        paths=sorted(root.glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True)[:100]
    except OSError:return None
    counts=Counter()
    providers=Counter()
    skipped=0
    for p in paths:
        try:
            if p.is_symlink() or p.stat().st_size>2*1024*1024:
                skipped+=1;continue
            data=json.loads(p.read_text())
            if not isinstance(data,dict):raise ValueError()
            status=data.get("status")
            if not isinstance(status,str) or len(status)>80:status="unknown"
            provider=data.get("provider")
            counts[status]+=1
            providers[provider if provider in ("claude","codex") else "other"]+=1
        except (OSError,ValueError):skipped+=1
    return {"sampled":sum(counts.values()),"status_counts":dict(counts),
            "provider_counts":dict(providers),"skipped":skipped,"limit":100}

def snapshot():
    return summarize(Path.home()/".local/share/dvir-agent-gateway/tasks")
