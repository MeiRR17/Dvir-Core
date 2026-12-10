"""Extend the existing Dvir Local Terminal stdio server without editing its source.

The original terminal handlers and security checks are retained. The Gateway
uses its own budget and scope admission. This module adds no network listener.
"""
import importlib.util
import pathlib
import sys

import runtime as r
import jobs as j
import plans as p
import workflow as w
import productivity as productivity

STR={"type":"string"}
PROVIDER={"type":"string","enum":["claude","codex"]}
SCOPE={"type":"string","enum":["public","synthetic"]}
EFFORT={"type":"string","enum":["low","medium","high","xhigh","max"]}
LIMIT={"type":"integer","minimum":1,"maximum":100}
OFFSET={"type":"integer","minimum":0}
COMMON={"provider":PROVIDER,"prompt":STR,"reason":STR,"scope":SCOPE,"effort":EFFORT}
REQ=["provider","prompt","reason","scope"]

REGISTRY=[
 ("agent_list",r.agent_list,"List the pinned external models.",{},[]),
 ("agent_health",r.agent_health,"Check native CLI and subscription authentication; no inference.",{},[]),
 ("agent_usage",r.agent_usage,"Check official quota data. Unknown blocks execution.",{"provider":PROVIDER},["provider"]),
 ("agent_status",r.agent_status,"Read a local Gateway task.",{"task_id":STR},["task_id"]),
 ("agent_prompt",r.agent_prompt,"Consult a pinned model on approved public or synthetic text only.",COMMON,REQ),
 ("agent_resume",r.agent_resume,"Continue an existing Gateway session.",{"task_id":STR,"prompt":STR,"reason":STR,"effort":EFFORT},["task_id","prompt","reason"]),
 ("agent_review",r.agent_review,"Review approved public or synthetic text.",{"provider":PROVIDER,"text":STR,"reason":STR,"scope":SCOPE,"effort":EFFORT},["provider","text","reason","scope"]),
 ("agent_submit",j.agent_submit,"Submit a bounded task and return its persistent ID.",{**COMMON,"resume_task":STR},REQ),
 ("agent_task_status",j.agent_task_status,"Poll persistent task state.",{"task_id":STR},["task_id"]),
 ("agent_task_output",j.agent_task_output,"Read bounded output using a character offset.",{"task_id":STR,"offset":OFFSET},["task_id"]),
 ("agent_cancel",j.agent_cancel,"Request cancellation of an active Gateway-owned task.",{"task_id":STR},["task_id"]),
 ("agent_history",j.agent_history,"List local task metadata, excluding prompts and output.",{"limit":LIMIT},[]),
 ("plan_create",p.plan_create,"Create a validated immutable plan; no execution authorization.",{"plan":{"type":"object"},"planner":STR,"project":STR},["plan","planner","project"]),
 ("plan_get",p.plan_get,"Read plan and execution state.",{"plan_id":STR},["plan_id"]),
 ("plan_review",p.plan_review,"Record independent review; does not run a model.",{"plan_id":STR,"reviewer":STR,"decision":{"type":"string","enum":["accepted","changes_required"]},"findings":STR},["plan_id","reviewer","decision","findings"]),
 ("plan_approve",p.plan_approve,"Record trusted controller authorization for the reviewed plan hash. Does not grant action permissions.",{"plan_id":STR,"plan_hash":STR,"authorization":STR},["plan_id","plan_hash","authorization"]),
 ("plan_next",p.plan_next,"List dependency-ready approved steps.",{"plan_id":STR},["plan_id"]),
 ("plan_claim",p.plan_claim,"Claim a ready step; no command execution.",{"plan_id":STR,"step_id":STR,"executor":STR},["plan_id","step_id","executor"]),
 ("plan_finish_step",p.plan_finish_step,"Record actual test evidence and outcome for a claimed step.",{"plan_id":STR,"step_id":STR,"outcome":{"type":"string","enum":["done","failed"]},"evidence":{"type":"object"}},["plan_id","step_id","outcome","evidence"]),
 ("workflow_status",w.workflow_status,"Read gateway readiness, project inventory and task history.",{},[]),
 ("workflow_plan",w.workflow_plan,"Explicit escalation: detailed plan, independent review and one revision. Public or synthetic context only.",{"project":STR,"goal":STR,"context":STR,"scope":SCOPE,"effort":{"type":"string","enum":["high","xhigh"]}},["project","goal","context","scope"]),
 ("workflow_audit",w.workflow_audit,"Run predefined Dvir-Core regression workflow with bounded review and sandboxed checks.",{"effort":{"type":"string","enum":["high","xhigh"]}},[]),
 ("productivity_overview",lambda:productivity.dispatch("productivity_overview",{}),"Read aggregate local roadmap and workspace status.",{},[]),
 ("productivity_services",lambda:productivity.dispatch("productivity_services",{}),"Read fixed local service status.",{},[]),
 ("productivity_resources",lambda:productivity.dispatch("productivity_resources",{}),"Read aggregate resource observations.",{},[]),
 ("productivity_tool_status",lambda rank:productivity.dispatch("productivity_tool_status",{"rank":rank}),"Read fixed candidate verification status.",{"rank":{"type":"integer","minimum":1,"maximum":50}},["rank"]),

 ("context_prepare",w.context_prepare,"Prepare exact selected project text locally for explicit owner consent; no provider calls.",{"project":STR,"goal":STR,"files":{"type":"object"}},["project","goal","files"]),
 ("workflow_private_plan",w.workflow_private_plan,"Use a one-time context grant after explicit owner approval to share the exact selected text with Claude and Codex.",{"grant_id":STR,"digest":STR,"owner_approval":STR,"effort":{"type":"string","enum":["high","xhigh"]}},["grant_id","digest","owner_approval"]),
]
 
def handler(fn,props,required):
    def invoke(args):
        if not isinstance(args,dict) or set(args)-set(props) or not set(required)<=set(args):
            raise ValueError("invalid arguments")
        for k,v in args.items():
            spec=props[k]
            if spec["type"]=="string" and not isinstance(v,str):
                raise ValueError("invalid string argument")
            if spec["type"]=="integer" and (type(v) is not int or v<spec.get("minimum",0) or v>spec.get("maximum",2**31-1)):
                raise ValueError("invalid integer argument")
            if spec["type"]=="object" and not isinstance(v,dict):raise ValueError("invalid object argument")
            if "enum" in spec and v not in spec["enum"]:
                raise ValueError("unsupported argument")
        return fn(**args)
    return invoke

def main():
    r.setup()
    original=pathlib.Path.home()/".local/share/dvir-local-terminal/terminal_server.py"
    spec=importlib.util.spec_from_file_location("dvir_original_terminal",original)
    if spec is None or spec.loader is None:raise RuntimeError("original server missing")
    base=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    if not isinstance(base.TOOLS,list) or not isinstance(base.HANDLERS,dict):
        raise RuntimeError("unsupported original server registry")
    existing={t["name"] for t in base.TOOLS}
    for name,fn,desc,props,required in REGISTRY:
        if name in existing or name in base.HANDLERS:raise RuntimeError("tool collision")
        base.TOOLS.append({"name":name,"description":desc,"inputSchema":{"type":"object","properties":props,"required":required,"additionalProperties":False}})
        base.HANDLERS[name]=handler(fn,props,required)
    base.main()

if __name__=="__main__":main()
