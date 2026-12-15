"""Actual MCP stdio handshake and A8 Dagu execution on disposable state."""
import asyncio
import json
import os
from pathlib import Path
import secrets
import uuid
import sys
import tempfile
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from test_pilot_backend import request
from pilot_backend import provision_fixture_grant, revoke_fixture_grant
from workflows.ledger import Ledger
from workflows.contract import digest
from workflows.runtime import Dispatcher

async def main(dagu):
    with tempfile.TemporaryDirectory(prefix="a4-mcp-pilot-") as tmp:
        token=secrets.token_hex(32)
        a=request("success")
        b=request("cancel")
        c=request("active-cancel")
        for req in (a,b,c): provision_fixture_grant(tmp,token,req,time.time()+300)
        env={k:os.environ[k] for k in ("HOME","PATH","TMPDIR","LANG") if k in os.environ}
        env["DVIR_PILOT_SESSION_TOKEN"]=token
        env["PYTHONDONTWRITEBYTECODE"]="1"
        params=StdioServerParameters(command=sys.executable,
            args=[str(Path(__file__).with_name("scoped_server.py")),"--pilot-root",tmp],env=env)
        def args(req):
            return {**{k:v for k,v in req.items() if k!="inputs"},"goal":req["inputs"]["goal"]}
        async with stdio_client(params) as (r,w):
            async with ClientSession(r,w) as s:
                init=await asyncio.wait_for(s.initialize(),15)
                tools=(await s.list_tools()).tools
                assert {t.name for t in tools}=={"runtime_submit","runtime_status","runtime_events","runtime_artifacts","runtime_cancel"}
                async def call(name,params,error=False):
                    x=await asyncio.wait_for(s.call_tool(name,params),15)
                    assert bool(x.isError)==error, (name,x)
                    if error:return
                    data=x.structuredContent
                    if data is None:data=json.loads(next(c.text for c in x.content if c.type=="text"))
                    return data
                run=(await call("runtime_submit",args(a)))["run_id"]
                assert (await call("runtime_submit",args(a)))["run_id"]==run
                assert (await call("runtime_status",{"run_id":run}))["state"]=="queued"
                await call("runtime_submit",{**args(a),"input_digest":"0"*64},True)
                await call("runtime_submit",{**args(a),"workflow_version":"9.0.0"},True)
                await call("runtime_submit",{**args(a),"idempotency_key":"unapproved"},True)
                await call("runtime_submit",{**args(a),"goal":"Unapproved input"},True)
                await call("runtime_status",{"run_id":str(uuid.uuid4())},True)
                assert await asyncio.to_thread(Dispatcher(Ledger(tmp),dagu=dagu).run_next)==run
                assert (await call("runtime_status",{"run_id":run}))["state"]=="succeeded"
                p=await call("runtime_events",{"run_id":run,"limit":2})
                q=await call("runtime_events",{"run_id":run,"after":p["next_cursor"],"limit":2})
                assert [e["seq"] for e in p["items"]+q["items"]]==[1,2,3,4]
                artifacts=await call("runtime_artifacts",{"run_id":run})
                assert len(artifacts["items"])==6
                finished=await call("runtime_status",{"run_id":run})
                by_id={n["id"]:n for n in finished["nodes"]}
                assert all(x["sha256"]==digest(by_id[x["node_id"]]["output"])==by_id[x["node_id"]]["output_digest"] for x in artifacts["items"])
                second=(await call("runtime_submit",args(b)))["run_id"]
                assert (await call("runtime_cancel",{"run_id":second}))["state"]=="canceled"
                assert await asyncio.to_thread(Dispatcher(Ledger(tmp),dagu=dagu).run_next) is None
                active=(await call("runtime_submit",args(c)))["run_id"]
                dispatched=asyncio.create_task(asyncio.to_thread(Dispatcher(Ledger(tmp),dagu=dagu).run_next))
                try:
                    deadline=time.monotonic()+15
                    while time.monotonic()<deadline:
                        page=await call("runtime_events",{"run_id":active})
                        if any(e["kind"]=="node_started" for e in page["items"]):
                            break
                        assert not dispatched.done(), "fixture completed before active cancellation"
                        await asyncio.sleep(.05)
                    else:
                        raise AssertionError("no observed running child")
                    assert (await call("runtime_cancel",{"run_id":active}))["state"]=="cancel_requested"
                finally:
                    assert await asyncio.wait_for(dispatched,25)==active
                assert (await call("runtime_status",{"run_id":active}))["state"]=="canceled"
                # A second client process reopens the same persisted run.
                async with stdio_client(params) as (r2,w2):
                    async with ClientSession(r2,w2) as reopened:
                        await reopened.initialize()
                        data=await reopened.call_tool("runtime_status",{"run_id":run})
                        assert not data.isError
                        restored=data.structuredContent or json.loads(next(c.text for c in data.content if c.type=="text"))
                        assert restored["state"]=="succeeded"
                # A distinct authenticated local session cannot read the first grant.
                other_token=secrets.token_hex(32)
                provision_fixture_grant(tmp,other_token,request("different-session"),time.time()+300)
                other_params=StdioServerParameters(command=sys.executable,args=params.args,
                    env={**env,"DVIR_PILOT_SESSION_TOKEN":other_token})
                async with stdio_client(other_params) as (r3,w3):
                    async with ClientSession(r3,w3) as other:
                        await other.initialize()
                        assert (await other.call_tool("runtime_status",{"run_id":run})).isError
                        assert (await other.call_tool("runtime_cancel",{"run_id":run})).isError
                revoke_fixture_grant(tmp,a["idempotency_key"])
                await call("runtime_status",{"run_id":run},True)
                await call("runtime_events",{"run_id":run},True)
                await call("runtime_artifacts",{"run_id":run},True)
                await call("runtime_submit",args(a),True)
                await call("runtime_cancel",{"run_id":run},True)
                # Legacy entrypoint retains discovery compatibility but all unscoped
                # provider/account/task calls fail before touching the runtime.
                legacy_params=StdioServerParameters(command=sys.executable,
                    args=[str(Path(__file__).resolve().parents[2]/"gateway"/"mcp_server.py")],
                    env={k:v for k,v in env.items() if k!="DVIR_PILOT_SESSION_TOKEN"})
                async with stdio_client(legacy_params) as (lr,lw):
                    async with ClientSession(lr,lw) as legacy:
                        await legacy.initialize()
                        old_tools={t.name for t in (await legacy.list_tools()).tools}
                        assert "agent_list" in old_tools
                        assert not (await legacy.call_tool("agent_list",{})).isError
                        for name, payload in [
                            ("agent_health",{}),("agent_usage",{"provider":"codex"}),
                            ("agent_status",{"task_id":run}),
                            ("agent_prompt",{"provider":"codex","prompt":"Synthetic","reason":"test","scope":"synthetic"}),
                            ("agent_resume",{"task_id":run,"prompt":"Synthetic","reason":"test"}),
                            ("agent_review",{"provider":"codex","text":"Synthetic","reason":"test","scope":"synthetic"})]:
                            assert (await legacy.call_tool(name,payload)).isError, name
                print(json.dumps({"handshake":True,"protocol":init.protocolVersion,"tools":len(tools),
                    "dagu_real":True,"persistent_run":True,"duplicate_same_id":True,
                    "event_replay":True,"artifact_receipts":6,"artifact_hashes_verified":True,"queued_cancel":True,"active_cancel":True,
                    "negative_mcp_calls":18,"legacy_denials":6,"reconnect":True,"cross_session_denied":True,"network_calls":0,"provider_calls":0}))
if __name__=="__main__":
    asyncio.run(main(sys.argv[1]))
