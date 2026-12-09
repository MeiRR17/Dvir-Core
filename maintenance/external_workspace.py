"""External Chrome workspace: preserve laptop windows and manage overflow pages."""
import argparse
import fcntl
import json
import os
import time
from pathlib import Path
import workspace as w
from macos import ROOT, audit

STATE=ROOT/"external-workspace.json"
JS_DISPLAY='''ObjC.import("AppKit"); ObjC.import("CoreGraphics");
var a=$.NSScreen.screens; var o=[]; var top=a.objectAtIndex(0).frame.size.height;
for(var i=0;i<a.count;i++){var s=a.objectAtIndex(i),v=s.visibleFrame;
var d=ObjC.unwrap(s.deviceDescription.objectForKey("NSScreenNumber"));
o.push({id:d,builtin:!!$.CGDisplayIsBuiltin(d),rect:[Math.round(v.origin.x),Math.round(top-v.origin.y-v.size.height),Math.round(v.size.width),Math.round(v.size.height)]});}
JSON.stringify(o)'''
JS_WINDOWS='''var c=Application("Google Chrome");
JSON.stringify(c.running()?c.windows().map(x=>{var b=x.bounds();return {id:Number(x.id()),minimized:x.minimized(),bounds:[b.x,b.y,b.x+b.width,b.y+b.height]}}):[])'''
def jxa(s): return json.loads(w.command(["/usr/bin/osascript","-l","JavaScript","-e",s]))
def displays(): return jxa(JS_DISPLAY)
def windows(): return jxa(JS_WINDOWS)
def external(ds): return next((d for d in ds if not d["builtin"]),None)
def contains(rect,b):
    x,y,a,h=rect
    return x <= (b[0]+b[2])/2 < x+a and y <= (b[1]+b[3])/2 < y+h
def layout(rect,n):
    x,y,width,height=rect
    if not 1<=n<=8: raise ValueError("1–8 windows per page")
    rows=1 if n<=3 else 2
    counts=[n] if rows==1 else [(n+1)//2,n//2]
    return [[x+round(width*j/c),y+round(height*i/rows),x+round(width*(j+1)/c),y+round(height*(i+1)/rows)] for i,c in enumerate(counts) for j in range(c)]
def minimize(wid,value):
    w.apple('tell application "Google Chrome" to set minimized of window id '+str(int(wid))+' to '+str(bool(value)).lower())
def load():
    return json.loads(STATE.read_text()) if STATE.exists() else {"ids":[],"page":0,"connected":None,"hidden":[]}
def save(s):
    tmp=ROOT/("external-workspace."+str(os.getpid())+".tmp")
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w") as f: json.dump(s,f)
    os.replace(tmp,STATE)
def membership(s,ws,d):
    by={a["id"]:a for a in ws}
    # Reclassify visible windows by position. Remember minimized overflow only.
    ids=[i for i in s["ids"] if i in by and (by[i]["minimized"] or contains(d["rect"],by[i]["bounds"]))]
    ids.extend(a["id"] for a in ws if a["id"] not in ids and not a["minimized"] and contains(d["rect"],a["bounds"]))
    return ids
def apply(s,ws,d,page):
    by={a["id"]:a for a in ws}
    ids=[i for i in s["ids"] if i in by]
    s["ids"]=ids
    pages=(len(ids)+7)//8
    if not pages:
        s["page"]=0; return {"count":0,"pages":0}
    if not 0<=page<pages: raise ValueError("Page out of range")
    active=ids[page*8:(page+1)*8]
    targets=[{"id":i,"bounds":b} for i,b in zip(active,layout(d["rect"],len(active)))]
    saved=[by[i] for i in ids]
    hidden=set(s.get("hidden",[]))
    try:
        for i in ids:
            if i not in active and not by[i]["minimized"]:
                minimize(i,True); hidden.add(i)
        for t in targets:
            if by[t["id"]]["minimized"]: minimize(t["id"],False)
            hidden.discard(t["id"])
            w.set_bounds(t); time.sleep(.2)
        time.sleep(.8)
        actual={a["id"]:a for a in windows()}
        if not w.verify_layout(targets,[actual[i] for i in active]) or any(actual[i]["minimized"] for i in active) or any(not actual[i]["minimized"] for i in ids if i not in active):
            raise RuntimeError("Layout verification failed")
        protected=[a for a in ws if a["id"] not in ids]
        if any(actual.get(a["id"])!=a for a in protected):
            raise RuntimeError("Unmanaged window changed")
    except Exception:
        for a in saved:
            try:
                minimize(a["id"],False); w.set_bounds(a); minimize(a["id"],a["minimized"])
            except Exception: pass
        raise
    s.update(page=page,hidden=list(hidden),connected=True)
    return {"count":len(active),"pages":pages,"page":page+1,"verified":True,"protected":len(ws)-len(ids),"windows":[actual[i] for i in active]}
def tick(s,ds):
    d=external(ds)
    if not d:
        if s["connected"] is True:
            ws=windows(); by={a["id"]:a for a in ws}
            for i in s["ids"]:
                if i in by and not by[i]["minimized"]:
                    minimize(i,True); s["hidden"].append(i); save(s)
            s["connected"]=False
            return {"event":"disconnected","hidden":len(s["hidden"])}
        return {"event":"unchanged"}
    ws=windows()
    if s["connected"] is False:
        # Geometry may have been moved by macOS. Restore by remembered IDs.
        s["ids"]=[i for i in s["ids"] if any(a["id"]==i for a in ws)]
        if s["ids"]:
            return {"event":"reconnected",**apply(s,ws,d,min(s["page"],(len(s["ids"])-1)//8))}
    old=s["ids"]
    s["ids"]=membership(s,ws,d)
    if s["connected"] is True and s["ids"] != old and s["ids"]:
        return {"event":"membership-changed",**apply(s,ws,d,min(s["page"],(len(s["ids"])-1)//8))}
    s["connected"]=True
    return {"event":"observed","count":len(s["ids"])}
def main():
    p=argparse.ArgumentParser();p.add_argument("action",choices=["tile","page","tick","status"]);p.add_argument("--page",type=int,default=1);a=p.parse_args()
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    with open(ROOT/"external-workspace.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        s=load(); ds=displays();d=external(ds)
        if a.action=="status": result={"state":s,"displays":ds}
        elif a.action=="tick": result=tick(s,ds);save(s)
        else:
            if not d: raise RuntimeError("No external display")
            ws=windows()
            s["ids"]=membership(s,ws,d)
            result=apply(s,ws,d,a.page-1);save(s)
        if a.action!="tick" or result.get("event") in ("disconnected","reconnected","membership-changed"): audit("external:"+a.action,None,True)
        print(json.dumps(result,indent=2))
if __name__=="__main__": main()

