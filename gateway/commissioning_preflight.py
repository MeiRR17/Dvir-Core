"""Read-only local commissioning checks; no provider calls, installation or state creation."""
import argparse
import json
import os
import pathlib
import stat
import sys
import runtime

def assess(root=None):
    root=pathlib.Path(runtime.ROOT if root is None else root)
    checks=[]
    def add(name,state,detail):
        checks.append({"name":name,"state":state,"detail":detail})
    add("python","pass" if sys.version_info>=(3,11) else "blocked","Python 3.11 or later")
    add("platform","pass" if sys.platform in ("darwin","linux") else "blocked",sys.platform)
    def private_directory(path):
        st=path.lstat()
        return stat.S_ISDIR(st.st_mode) and st.st_uid==os.getuid() and not st.st_mode&0o077
    try:
        if not private_directory(root):add("state_root","blocked","Expected owner-only real directory")
        else:
            add("state_root","pass","Owner-only state directory")
            for name in ("tasks","work","locks","cancel","plans","evidence-artifacts"):
                try:
                    add("state_"+name,"pass" if private_directory(root/name) else "blocked","Private directory required")
                except FileNotFoundError:
                    add("state_"+name,"not_initialized","Directory absent; no changes made")
                except OSError:
                    add("state_"+name,"blocked","Directory inaccessible")
            for name in ("evidence.sqlite","handoff-registry.sqlite","remediation.sqlite","delivery-history.sqlite"):
                try:
                    st=(root/name).lstat()
                    ok=stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and not st.st_mode&0o077 and st.st_nlink==1
                    add(name,"pass" if ok else "blocked","Owner-only regular file required")
                except FileNotFoundError:
                    add(name,"not_initialized","Ledger absent")
                except OSError:
                    add(name,"blocked","Ledger inaccessible")
    except FileNotFoundError:
        add("state_root","not_initialized","State directory absent; no changes made")
    except OSError:
        add("state_root","blocked","State directory inaccessible")
    for provider,path in runtime.BIN.items():
        available=pathlib.Path(path).is_file() and os.access(path,os.X_OK)
        add(provider+"_cli","pass" if available else "not_initialized","Executable presence only; no invocation")
    add("credential_overrides","blocked" if any(os.environ.get(k) for k in runtime.BAD_ENV) else "pass","Override presence only; values not collected")
    return {"schema_version":1,"checks":checks,"blocking_checks":sum(c["state"]=="blocked" for c in checks),
            "host": "127.0.0.1","port":18766,"provider_authentication_verified":False,
            "port_availability_verified":False,"macos_commissioned":False,
            "production_ready":False,"execution_authorized":False,
            "state_modified":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    report=assess()
    print(json.dumps(report,indent=2))
    return 1 if report["blocking_checks"] else 0

if __name__=="__main__":
    raise SystemExit(main())
