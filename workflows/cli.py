"""Local qualification CLI. No HTTP listener or installed daemon."""
import argparse
import json
from .ledger import Ledger
from .library import fixture, library
from .runtime import Dispatcher, execute_step, drain

def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="cmd",required=True)
    for name in ("submit","state","pause","resume","cancel","dispatch","drain","step"):
        p=sub.add_parser(name)
        p.add_argument("root")
        if name=="submit":
            p.add_argument("key");p.add_argument("goal")
        elif name in ("dispatch","drain"):
            p.add_argument("--dagu",default="/opt/homebrew/bin/dagu")
            if name=="drain":p.add_argument("--max-runs",type=int,default=8)
        else:
            p.add_argument("run")
            if name=="step":
                p.add_argument("token");p.add_argument("node")
            if name=="state":
                p.add_argument("--after",type=int,default=0)
    sub.add_parser("library")
    a=parser.parse_args()
    if a.cmd=="library":
        print(json.dumps(library(),indent=2));return 0
    ledger=Ledger(a.root)
    if a.cmd=="step":
        return execute_step(ledger,a.run,a.token,a.node)
    if a.cmd=="submit":
        out={"run_id":ledger.submit("fixture-owner","fixture",a.key,a.goal,fixture())}
    elif a.cmd=="dispatch":
        out={"run_id":Dispatcher(ledger,a.dagu).run_next()}
    elif a.cmd=="drain":
        out={"run_ids":drain(Dispatcher(ledger,a.dagu),a.max_runs)}
    elif a.cmd=="state":
        out=ledger.state(a.run,after=a.after)
    else:
        out={"state":ledger.control(a.run,a.cmd)}
    print(json.dumps(out,ensure_ascii=True,sort_keys=True))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
