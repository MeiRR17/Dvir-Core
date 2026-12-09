"""Chrome workspace automation: bounded layouts, verified geometry, local screenshots."""
import argparse
import json
import math
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import uuid
from macos import ROOT, audit

def command(args, timeout=20):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError(p.stderr.strip() or p.stdout.strip())
    return p.stdout.strip()

def apple(script):
    return command(["/usr/bin/osascript", "-e", script])

def windows():
    if apple('application "Google Chrome" is running') != "true":
        return []
    raw = apple('''tell application "Google Chrome"
set out to {}
repeat with i from 1 to count windows
set wid to id of window i
set bb to bounds of window i
set end of out to {wid, bb}
end repeat
return out
end tell''')
    if not raw:
        return []
    if not re.fullmatch(r"[0-9, -]+", raw):
        raise ValueError("Unexpected Chrome window response")
    values = [int(x.strip()) for x in raw.split(",")]
    if len(values) % 5:
        raise ValueError("Invalid Chrome window geometry")
    return [{"id": values[i], "bounds": values[i+1:i+5]} for i in range(0,len(values),5)]

def screens():
    js = '''ObjC.import("AppKit"); var a=$.NSScreen.screens; var o=[];
var top=a.objectAtIndex(0).frame.size.height;
for(var i=0;i<a.count;i++){var v=a.objectAtIndex(i).visibleFrame;
o.push([Math.round(v.origin.x),Math.round(top-v.origin.y-v.size.height),
Math.round(v.size.width),Math.round(v.size.height)]);}
JSON.stringify(o)'''
    return json.loads(command(["/usr/bin/osascript","-l","JavaScript","-e",js]))

def grid(rect, n):
    x,y,w,h = rect
    if n == 0: return []
    cols = min(n, 3 if n > 4 else 2)
    if n <= 3 and w >= 2500: cols=n
    rows = math.ceil(n/cols)
    result=[]
    for row in range(rows):
        c=min(cols,n-row*cols)
        for j in range(c):
            result.append([x+round(w*j/c), y+round(h*row/rows),
                           x+round(w*(j+1)/c), y+round(h*(row+1)/rows)])
    return result

def plan(ws, displays):
    if not displays or not 1 <= len(ws) <= 8:
        raise ValueError("Supports 1 to 8 Chrome windows on available displays")
    if len(displays)==1:
        targets=grid(displays[0],len(ws))
        ordered=ws
    else:
        # Preserve windows already on the secondary display where feasible.
        sec_count=0 if len(ws)==1 else (1 if len(ws)<=5 else 2)
        sec=displays[1]
        def on_secondary(w):
            a,b,c,d=w["bounds"]
            return sec[0] <= (a+c)/2 < sec[0]+sec[2] and sec[1] <= (b+d)/2 < sec[1]+sec[3]
        secondary=sorted(ws,key=lambda w:not on_secondary(w))[:sec_count]
        ids={w["id"] for w in secondary}
        ordered=[w for w in ws if w["id"] not in ids]+secondary
        targets=grid(displays[0],len(ws)-sec_count)+grid(sec,sec_count)
    if any(r[2]-r[0]<500 or r[3]-r[1]<300 for r in targets):
        raise ValueError("Display too small for this layout")
    return [{"id":w["id"],"bounds":b} for w,b in zip(ordered,targets)]

def set_bounds(w):
    wid=w["id"]
    b=w["bounds"]
    if type(wid) is not int or len(b)!=4 or any(type(x) is not int for x in b):
        raise ValueError("Invalid geometry")
    apple('tell application "Google Chrome" to set bounds of window id '+str(wid)+' to {'+",".join(map(str,b))+'}')

def save_snapshot(ws):
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    sid=uuid.uuid4().hex
    fd=os.open(ROOT / ("windows-"+sid+".json"),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w") as f: json.dump(ws,f)
    return sid

def restore(ws):
    current={w["id"] for w in windows()}
    errors=[]
    for w in ws:
        if w["id"] in current:
            try: set_bounds(w)
            except Exception as e: errors.append(str(e))
    return errors

def verify_layout(targets, actual):
    lookup={w["id"]:w["bounds"] for w in actual}
    if set(lookup) != {w["id"] for w in targets}:
        return False
    if not all(all(abs(a-b)<=8 for a,b in zip(w["bounds"],lookup[w["id"]])) for w in targets):
        return False
    cells=list(lookup.values())
    return all(a[2]<=b[0] or b[2]<=a[0] or a[3]<=b[1] or b[3]<=a[1]
               for i,a in enumerate(cells) for b in cells[i+1:])

def tile():
    before=windows()
    target=plan(before,screens())
    sid=save_snapshot(before)
    try:
        for w in target:
            set_bounds(w)
            time.sleep(0.25)
        time.sleep(1)
        actual=windows()
        if not verify_layout(target,actual):
            raise RuntimeError("Geometry verification failed: " + json.dumps(actual))
    except Exception as e:
        errors=restore(before)
        raise RuntimeError(str(e)+"; rollback errors: "+str(errors)+"; snapshot: "+sid)
    return {"snapshot":sid,"count":len(actual),"verified":True,"windows":actual}

def capture(keep=False):
    # Explicitly invoked only. Never prints or uploads image contents.
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,path=tempfile.mkstemp(prefix="screen-",suffix=".png",dir=ROOT)
    os.close(fd)
    try:
        command(["/usr/sbin/screencapture","-x","-m",path])
        if os.stat(path).st_size<1000: raise RuntimeError("Empty screenshot")
        meta=command(["/usr/bin/sips","-g","pixelWidth","-g","pixelHeight",path])
        result={"bytes":os.stat(path).st_size,"dimensions":meta.splitlines()[1:],"retained":keep}
        if keep: result["path"]=path
        return result
    finally:
        if not keep and os.path.exists(path): os.unlink(path)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["inspect","plan","tile","rollback","capture"])
    p.add_argument("--snapshot")
    p.add_argument("--keep",action="store_true")
    a=p.parse_args()
    try:
        if a.action=="inspect": result={"windows":windows(),"displays":screens()}
        elif a.action=="plan": result=plan(windows(),screens())
        elif a.action=="tile": result=tile()
        elif a.action=="capture": result=capture(a.keep)
        else:
            if not a.snapshot or uuid.UUID(hex=a.snapshot).hex!=a.snapshot: raise ValueError("Invalid snapshot ID")
            with open(ROOT/("windows-"+a.snapshot+".json")) as f: errors=restore(json.load(f))
            if errors: raise RuntimeError(str(errors))
            result={"restored":a.snapshot}
        audit("workspace:"+a.action,None,True)
        print(json.dumps(result,indent=2))
    except Exception as e:
        audit("workspace:"+a.action,None,False)
        print(json.dumps({"error":str(e)}),file=sys.stderr)
        return 1
    return 0

if __name__=="__main__": sys.exit(main())

