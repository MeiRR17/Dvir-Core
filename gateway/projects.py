"""Local project inventory and explicit Gateway scope. Discovery does not grant access."""
import pathlib, subprocess
import runtime as r
BASE=pathlib.Path.home()/"Documents/Projects"
# The only new Gateway audit target explicitly commissioned is Dvir-Core.
APPROVED={"Dvir-Core":BASE/"Dvir-Core"}
def project_inventory():
    rows=[]
    try:
        paths=sorted(BASE.iterdir())
    except FileNotFoundError:
        paths=[]
    for path in paths:
        if path.is_dir() and not path.is_symlink() and (path/".git").exists():
            rows.append({"name":path.name,"gateway_access":"read_only_audit" if path.name in APPROVED else "not_granted"})
    return {"projects":rows,"note":"Existing terminal permissions are separate; no external-model private data access."}
def audit_root(name):
    if name not in APPROVED:raise ValueError("project not approved")
    raw=APPROVED[name];root=raw.resolve(strict=True)
    if raw.is_symlink() or root.parent!=BASE.resolve() or not (root/".git").exists():raise ValueError("invalid project root")
    p=subprocess.run(["/usr/bin/git","-C",str(root),"rev-parse","--show-toplevel"],capture_output=True,text=True,timeout=5)
    if p.returncode or pathlib.Path(p.stdout.strip()).resolve()!=root:raise ValueError("invalid Git checkout")
    return root
