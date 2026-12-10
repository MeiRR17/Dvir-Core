"""Private context grants: exact selected text, one use, two named providers.
Controller records actual owner approval; this is not cryptographic human identity.
No filesystem traversal, no autonomous reads, no arbitrary model tool access.
"""
import fcntl, hashlib, json, os, pathlib, re, tempfile, time, uuid
import runtime as r
import projects
DENIED=re.compile(r'(^|/)(\.env(?:\.|$)|\.git(?:/|$)|\.ssh(?:/|$)|credentials?(?:\.|$)|secrets?(?:\.|$)|auth\.json$)|\.(?:pem|key|p12|pfx)$',re.I)
SECRET=re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:sk-ant-|sk-proj-|ghp_|github_pat_)[A-Za-z0-9_\-]{12,}|(?i:api[_-]?key|access[_-]?token|password|client[_-]?secret)\s*[:=]\s*["\'][^"\'\n]{8,}["\']')
PROVIDERS=("claude","codex")
def root():
    r.setup();d=r.ROOT/"context-grants";d.mkdir(mode=0o700,exist_ok=True);return d
def path_for(grant_id):return root()/(str(uuid.UUID(grant_id))+".json")
def write(path,data):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".grant-")
    try:
        with os.fdopen(fd,"w") as f:json.dump(data,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def prepare(project,goal,files):
    if project not in {x["name"] for x in projects.project_inventory()["projects"]}:raise ValueError("unknown project")
    if not isinstance(goal,str) or not 0<len(goal.strip())<=2000:raise ValueError("invalid goal")
    if not isinstance(files,dict) or not 1<=len(files)<=12:raise ValueError("select 1..12 explicit files")
    for name,content in files.items():
        if not isinstance(name,str) or not name or len(name)>300 or "\\" in name or pathlib.PurePosixPath(name).is_absolute() or ".." in pathlib.PurePosixPath(name).parts or DENIED.search(name):
            raise ValueError("invalid or sensitive path")
        if not isinstance(content,str) or SECRET.search(content):raise ValueError("invalid content or possible credential")
    if SECRET.search(goal):raise ValueError("possible credential in goal")
    context=json.dumps(files,ensure_ascii=False,sort_keys=True)
    if len(context)>8000:raise ValueError("selected content exceeds 8000 characters; use smaller excerpts")
    payload={"project":project,"goal":goal,"context":context,"providers":list(PROVIDERS)}
    digest=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    g={"grant_id":str(uuid.uuid4()),"digest":digest,"payload":payload,"created_at":time.time(),"state":"pending"}
    write(path_for(g["grant_id"]),g)
    return {"grant_id":g["grant_id"],"digest":digest,"project":project,"goal":goal,"paths":sorted(files),"providers":list(PROVIDERS),"expires_in_seconds":1800,"state":"pending","note":"No provider calls. Controller must obtain explicit owner approval to send exactly this content to both cloud providers."}
def consume(grant_id,digest,owner_approval):
    if not isinstance(owner_approval,str) or not owner_approval.strip() or len(owner_approval)>1000:raise ValueError("explicit owner approval record required")
    path=path_for(grant_id)
    with open(path.with_suffix(".lock"),"a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        data=json.loads(path.read_text())
        if data.get("state")!="pending":
            raise ValueError("grant already consumed or expired")
        if not 0<=time.time()-data["created_at"]<=1800:
            data.pop("payload",None);data["state"]="expired";write(path,data)
            raise ValueError("expired grant")
        actual=hashlib.sha256(json.dumps(data["payload"],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        if digest!=data["digest"] or digest!=actual:
            raise ValueError("mismatched grant digest")
        data.update(state="consumed",consumed_at=time.time(),owner_approval=owner_approval)
        payload=data.pop("payload")
        write(path,data)
        return payload
