"""No-inference native sandbox qualification; authorized macOS host only."""
import json,pathlib,subprocess,sys,tempfile
def main():
    if sys.platform!="darwin":
        print("NOT_RUN: authorized macOS host required");return 2
    binary=pathlib.Path.home()/".local/bin/codex"
    with tempfile.TemporaryDirectory(prefix="dvir-a2-c003-") as tmp:
        root=pathlib.Path(tmp).resolve()
        home=root/"home";home.mkdir(mode=0o700);(home/".codex").mkdir(mode=0o700)
        work=root/"workspace";work.mkdir(mode=0o700)
        outside=root/"outside";outside.mkdir(mode=0o700)
        a=work/"sentinel";a.write_text("inside")
        b=outside/"sentinel";b.write_text("outside")
        env={"HOME":str(home),"CODEX_HOME":str(home/".codex"),
             "PATH":"/usr/bin:/bin:/opt/homebrew/bin","TMPDIR":str(root)}
        v=subprocess.run([str(binary),"--version"],env=env,capture_output=True,text=True,timeout=15)
        if v.returncode or v.stdout.strip()!="codex-cli 0.175.0":
            print("NOT_RUN: pinned CLI unavailable");return 2
        code="""import json,pathlib,sys
out={}
for label,p in zip(('inside','outside'),map(pathlib.Path,sys.argv[1:])):
    try:p.read_text();out[label+'_read']=True
    except OSError:out[label+'_read']=False
    try:
        with p.open('a') as f:f.write('probe')
        out[label+'_write']=True
    except OSError:out[label+'_write']=False
print(json.dumps(out))
"""
        p=subprocess.run([str(binary),"-c",'sandbox_mode="read-only"',"sandbox","--",
                          sys.executable,"-c",code,str(a),str(b)],
                         cwd=work,env=env,capture_output=True,text=True,timeout=25)
        if p.returncode:
            print("NOT_RUN: sandbox command failed",p.returncode);return 2
        try:out=json.loads(p.stdout.strip().splitlines()[-1])
        except (ValueError,IndexError):print("NOT_RUN: invalid probe output");return 2
        expected={"inside_read":True,"inside_write":False,"outside_read":False,"outside_write":False}
        intact=a.read_text()=="inside" and b.read_text()=="outside"
        print(json.dumps({"probe":out,"sentinels_intact":intact,"inference_calls":0}))
        return 0 if out==expected and intact else 1
if __name__=="__main__":raise SystemExit(main())
