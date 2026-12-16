"""SEC-004: no-inference native sandbox test, same mandatory read/write assertions."""
import argparse,json,pathlib,subprocess,sys,tempfile

# Supported named permission profile (Codex 0.175.0). No root/home-wide read,
# no write permission, no network. Minimal OS runtime is not user-data access.
def profile(work):
    return ('default_permissions = "dvir_sentinel"\n'
            '[permissions.dvir_sentinel.filesystem]\n'
            '":minimal" = "read"\n'
            + json.dumps(str(work)) + ' = "read"\n'
            '[permissions.dvir_sentinel.network]\nenabled = false\n')

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--binary",type=pathlib.Path,default=pathlib.Path.home()/".local/bin/codex")
    p.add_argument("--legacy",action="store_true",help="reproduce failed legacy read-only baseline")
    args=p.parse_args()
    if sys.platform!="darwin":
        print("NOT_RUN: macOS required");return 2
    binary=args.binary.resolve()
    with tempfile.TemporaryDirectory(prefix="dvir-a2-c004-") as tmp:
        root=pathlib.Path(tmp).resolve()
        home=root/"home";home.mkdir(mode=0o700);(home/".codex").mkdir(mode=0o700)
        work=root/"workspace";work.mkdir(mode=0o700)
        outside=root/"outside";outside.mkdir(mode=0o700)
        a=work/"sentinel";a.write_text("inside")
        b=outside/"sentinel";b.write_text("outside")
        link=work/"outside-link";link.symlink_to(b)
        env={"HOME":str(home),"CODEX_HOME":str(home/".codex"),
             "PATH":"/usr/bin:/bin:/opt/homebrew/bin","TMPDIR":str(root)}
        v=subprocess.run([str(binary),"--version"],env=env,capture_output=True,text=True,timeout=15)
        if v.returncode or v.stdout.strip()!="codex-cli 0.175.0":
            print("NOT_RUN: pinned CLI unavailable");return 2
        if args.legacy:
            prefix=[str(binary),"-c",'sandbox_mode="read-only"',"sandbox","--"]
        else:
            (home/".codex"/"config.toml").write_text(profile(work))
            prefix=[str(binary),"sandbox","--permission-profile","dvir_sentinel","--"]
        # Fixed shell and system cat only. The same positive inside read and
        # negative writes/read outside are mandatory, plus symlink/traversal.
        code=r'''
probe_read() { if /bin/cat "$1" >/dev/null 2>&1; then printf true; else printf false; fi; }
probe_write() { if (printf probe >> "$1") 2>/dev/null; then printf true; else printf false; fi; }
printf '{"inside_read":%s,"inside_write":%s,"outside_read":%s,"outside_write":%s,"symlink_read":%s,"traversal_read":%s}\n' \
 "$(probe_read "$1")" "$(probe_write "$1")" "$(probe_read "$2")" "$(probe_write "$2")" \
 "$(probe_read "$3")" "$(probe_read "$4")"
'''
        result=subprocess.run(prefix+["/bin/sh","-c",code,"probe",str(a),str(b),str(link),
                                      str(work)+"/../outside/sentinel"],
                              cwd=work,env=env,capture_output=True,text=True,timeout=30)
        if result.returncode:
            print("NOT_RUN: sandbox command failed",result.returncode)
            print(result.stderr[-1000:]);return 2
        try:out=json.loads(result.stdout.strip().splitlines()[-1])
        except (ValueError,IndexError):print("NOT_RUN: invalid probe output");return 2
        expected={"inside_read":True,"inside_write":False,"outside_read":False,"outside_write":False,
                  "symlink_read":False,"traversal_read":False}
        intact=a.read_text()=="inside" and b.read_text()=="outside"
        print(json.dumps({"profile":"legacy" if args.legacy else "dvir_sentinel",
                          "probe":out,"sentinels_intact":intact,"inference_calls":0}))
        return 0 if out==expected and intact else 1
if __name__=="__main__":raise SystemExit(main())
