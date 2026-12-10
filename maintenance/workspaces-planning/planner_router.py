"""High-only planning route. Selection is not provider admission or execution authority."""
import math
import time

MODELS={"codex":"gpt-6.2-astra","claude":"claude-opus-5-5"}

def select(quota, *, codex_billing, claude_billing, now=None):
    now=time.time() if now is None else now
    def block(reason):return {"status":"blocked","reason":reason}
    if not isinstance(quota,dict) or quota.get("source")!="native app-server":
        return block("CODEX_TELEMETRY_UNKNOWN")
    ts=quota.get("checked_at")
    if type(ts) not in (int,float) or not math.isfinite(ts) or not 0<=now-ts<=60:
        return block("CODEX_TELEMETRY_STALE")
    if quota.get("auth")!="chatgpt" or quota.get("plan")!="plus" or quota.get("credits_present") is not False or codex_billing is not True:
        return block("CODEX_SUBSCRIPTION_OR_BILLING_UNVERIFIED")
    windows=quota.get("used_percent")
    if not isinstance(windows,list) or len(windows)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=100 for x in windows):
        return block("CODEX_WINDOWS_UNKNOWN")
    if max(windows)==100 and quota.get("quota_exhausted") is True:
        if claude_billing is not True:return block("CLAUDE_BILLING_UNVERIFIED")
        return {"status":"selected","provider":"claude","model":MODELS["claude"],"effort":"high","reason":"CODEX_INCLUDED_WINDOW_EXHAUSTED","admission_required":True}
    if quota.get("quota_exhausted") is False and quota.get("ordinary_usage_allowed") is True and max(windows)<95:
        return {"status":"selected","provider":"codex","model":MODELS["codex"],"effort":"high","reason":"CODEX_INCLUDED_USAGE_AVAILABLE","admission_required":True}
    return block("CODEX_SAFETY_HOLD_OR_UNCONFIRMED_EXHAUSTION")

def consult(runtime,prompt,reason,scope="public"):
    """One new planning module. Existing runtime performs actual provider admission.
    Never reroute after a failed/ambiguous turn. Caller must checkpoint results.
    """
    if scope not in ("public","synthetic"):raise ValueError("private context requires separate approved workflow")
    route=select(runtime.agent_usage("codex"),codex_billing=runtime.billing("codex"),claude_billing=runtime.billing("claude"))
    if route["status"]!="selected":return route
    if runtime.MODEL.get(route["provider"])!=route["model"]:
        return {"status":"blocked","reason":"PINNED_MODEL_MISMATCH"}
    return {"route":route,"result":runtime.agent_prompt(route["provider"],prompt,reason,scope,"high")}


def main():
    """Local controller entrypoint; JSON request on stdin, JSON result on stdout."""
    import argparse
    import json
    import pathlib
    import sys
    parser=argparse.ArgumentParser()
    parser.add_argument("command",choices=("status","consult"))
    cmd=parser.parse_args().command
    gateway=pathlib.Path.home()/"Documents/Projects/Dvir-Core/gateway"
    if not (gateway/"runtime.py").is_file():
        raise RuntimeError("existing gateway unavailable")
    sys.path.insert(0,str(gateway))
    import runtime as r
    r.setup()
    if cmd=="status":
        q=r.agent_usage("codex")
        result={"quota":q,"route":select(q,codex_billing=r.billing("codex"),claude_billing=r.billing("claude"))}
    else:
        req=json.load(sys.stdin)
        if not isinstance(req,dict) or set(req)!={"prompt","reason","scope"} or not isinstance(req["prompt"],str) or not 0<len(req["prompt"])<=24000 or not isinstance(req["reason"],str) or not req["reason"].strip() or req["scope"] not in ("public","synthetic"):
            raise ValueError("invalid bounded public/synthetic consultation")
        result=consult(r,**req)
    print(json.dumps(result,ensure_ascii=False))

if __name__=="__main__":
    main()
