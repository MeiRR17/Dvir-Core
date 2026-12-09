"""Explicit browser-selected files only; separate bounded local semantic corpus."""
import base64,binascii,fcntl,hashlib,json,math,os,re,sqlite3,stat,struct,tempfile,unicodedata
from pathlib import Path
import model_lifecycle as model
from service_actions import strict_json
ROOT=Path.home()/"Library/Application Support/Dvir-Core/knowledge/web-corpus"
MAX_FILE=512*1024
MAX_BODY=750*1024
MAX_CHUNKS=1000
MAX_DOCS=100
MAX_BATCH=32
DIM=1024
FORMATS={".txt",".md",".pdf",".json"}
def parse(raw):
    d=strict_json(raw)
    if not isinstance(d,dict):raise ValueError("Invalid request")
    if d.get("action")=="search":
        if set(d)!={"action","query"} or not isinstance(d["query"],str) or not 1<=len(d["query"].strip())<=300 or len(d["query"])>300:raise ValueError("Invalid query")
        return ("search",d["query"].strip())
    if d.get("action")!="index" or set(d) not in ({"action","name","content","ocr"},{"action","name","content","ocr","source_type"}):raise ValueError("Invalid action")
    name=d["name"]
    if not isinstance(name,str) or not 1<=len(name)<=150 or any(c in name for c in "/\\:") or any(unicodedata.category(c).startswith("C") for c in name):raise ValueError("Invalid filename")
    suffix=Path(name).suffix.lower()
    source_type=d.get("source_type","document")
    if source_type not in ("document","zotero-csl","logseq-page"):raise ValueError("Unsupported source")
    if suffix not in FORMATS or type(d["ocr"]) is not bool or (d["ocr"] and suffix!=".pdf") or (source_type=="zotero-csl" and suffix!=".json") or (source_type=="logseq-page" and suffix!=".md") or (source_type=="document" and suffix==".json"):raise ValueError("Unsupported document")
    if not isinstance(d["content"],str):raise ValueError("Invalid content")
    try:content=base64.b64decode(d["content"],validate=True)
    except (ValueError,binascii.Error):raise ValueError("Invalid content")
    if not 0<len(content)<=MAX_FILE:raise ValueError("File size limit")
    return ("index",name,content,d["ocr"],source_type)
def parts(text):
    return [text[i:i+1200] for i in range(0,len(text),1000) if text[i:i+1200].strip()]
def document_chunks(name,raw,ocr,source_type="document"):
    suffix=Path(name).suffix.lower()
    if source_type=="zotero-csl":
        from research_import import csl
        pages=[(None,"zotero-csl:"+str(i),text) for i,text in csl(raw)]
    elif source_type=="logseq-page":
        from research_import import logseq
        pages=[(None,"logseq-page",logseq(raw))]
    elif suffix==".pdf":
        from pdf_extract import extract
        with tempfile.TemporaryDirectory(prefix="dvir-web-pdf-",dir="/private/tmp") as tmp:
            p=Path(tmp)/"source.pdf";p.write_bytes(raw);d=extract(p,ocr,seconds=90)
        if not d["complete"]:raise ValueError("PDF incomplete; explicit OCR may be required")
        pages=[(p["page"],p["method"],p["text"]) for p in d["pages"]]
    else:
        text=raw.decode("utf-8")
        if "\x00" in text:raise ValueError("Binary text refused")
        pages=[(None,"utf8-text",text)]
    out=[(page,method,i,part) for page,method,text in pages for i,part in enumerate(parts(text))]
    if not 1<=len(out)<=MAX_BATCH:raise ValueError("Document must produce 1–32 chunks")
    return out
def embed(texts):
    d=model.snapshot()
    if not d["available"] or not d["commissioned_digest_present"] or d["loaded"]:raise ValueError("Local commissioned model unavailable or busy")
    model.gate()
    response=model.request("/api/embed",{"model":model.MODEL,"input":texts,"truncate":False,"keep_alive":0})
    vec=response.get("embeddings")
    if not isinstance(vec,list) or len(vec)!=len(texts):raise ValueError("Invalid embedding result")
    after=model.snapshot()
    if not after["available"] or not after["commissioned_digest_present"]:raise ValueError("Model identity changed")
    return [pack(v) for v in vec]
def pack(v):
    if not isinstance(v,list) or len(v)!=DIM or any(type(x) not in (int,float) or not math.isfinite(x) for x in v):raise ValueError("Invalid vector")
    norm=math.sqrt(sum(x*x for x in v))
    if not math.isfinite(norm) or not norm:raise ValueError("Invalid norm")
    return struct.pack("<1024f",*(x/norm for x in v))
def safe_root(root):
    if any(p.is_symlink() for p in (root,*root.parents)):raise ValueError("Unsafe corpus path")
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    st=root.stat()
    if st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError("Corpus directory must be private")
def connection(root):
    path=root/"corpus.sqlite3"
    for name in ("corpus.sqlite3","corpus.sqlite3-journal","corpus.sqlite3-wal","corpus.sqlite3-shm"):
        p=root/name
        if p.is_symlink() or (p.exists() and (not p.is_file() or p.stat().st_uid!=os.getuid())):raise ValueError("Unsafe corpus file")
    fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError("Unsafe corpus file")
    finally:os.close(fd)
    c=sqlite3.connect(path,timeout=2)
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("CREATE TABLE IF NOT EXISTS docs (hash TEXT PRIMARY KEY,label TEXT NOT NULL,digest TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS chunks (id INTEGER PRIMARY KEY,source TEXT REFERENCES docs(hash),page INTEGER,method TEXT,ordinal INTEGER,text TEXT,vec BLOB)")
    c.commit()
    return c
def stats(c):
    return {"documents":c.execute("SELECT count(*) FROM docs").fetchone()[0],"chunks":c.execute("SELECT count(*) FROM chunks").fetchone()[0]}
def perform(args,root=None,embedder=embed):
    root=ROOT if root is None else root
    safe_root(root)
    fd=os.open(root/"corpus.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(fd,"a") as lock:
        st=os.fstat(lock.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid():raise ValueError("Invalid lock")
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        c=connection(root)
        try:
            if args[0]=="index":
                _,name,raw,ocr,*kind=args;source_type=kind[0] if kind else "document";sha=hashlib.sha256(raw).hexdigest()
                existing=c.execute("SELECT digest FROM docs WHERE hash=?",(sha,)).fetchone()
                if existing:
                    if existing[0]!=model.DIGEST:raise ValueError("Index model mismatch")
                    return {"ok":True,"message":"Identical source already indexed; original label retained","duplicate":True,"source_sha256":sha,**stats(c)}
                chunks=document_chunks(name,raw,ocr,source_type);counts=stats(c)
                if counts["documents"]>=MAX_DOCS or counts["chunks"]+len(chunks)>MAX_CHUNKS:raise ValueError("Corpus capacity reached")
                vectors=embedder([r[3] for r in chunks])
                if len(vectors)!=len(chunks) or any(len(v)!=DIM*4 for v in vectors):raise ValueError("Invalid vector count")
                with c:
                    c.execute("INSERT INTO docs VALUES (?,?,?)",(sha,name,model.DIGEST))
                    c.executemany("INSERT INTO chunks (source,page,method,ordinal,text,vec) VALUES (?,?,?,?,?,?)",[(sha,*row,v) for row,v in zip(chunks,vectors)])
                return {"ok":True,"message":"Selected document indexed locally","duplicate":False,"source_sha256":sha,**stats(c)}
            if args[0]!="search":raise ValueError("Unknown action")
            counts=stats(c)
            if not counts["chunks"]:return {"ok":True,"results":[],**counts}
            q=struct.unpack("<1024f",embedder([args[1]])[0]);ranked=[]
            for sha,label,page,method,ordinal,text,vec in c.execute("SELECT d.hash,d.label,c.page,c.method,c.ordinal,c.text,c.vec FROM chunks c JOIN docs d ON c.source=d.hash WHERE d.digest=? LIMIT 1001",(model.DIGEST,)):
                score=sum(a*b for a,b in zip(q,struct.unpack("<1024f",vec)))
                ranked.append({"source_sha256":sha,"label":label,"page":page,"method":method,"chunk":ordinal,"text":text,"score":round(score,4)})
            return {"ok":True,"results":sorted(ranked,key=lambda r:r["score"],reverse=True)[:5],**counts}
        finally:c.close()
def execute(args):
    try:return 200,perform(args)
    except BlockingIOError:return 409,{"ok":False,"message":"Knowledge engine busy; retry after the current operation."}
    except (ValueError,OSError,sqlite3.Error,TimeoutError,RuntimeError):
        return 409,{"ok":False,"message":"Local operation refused: check supported format, OCR, capacity, model availability and resource limits."}
