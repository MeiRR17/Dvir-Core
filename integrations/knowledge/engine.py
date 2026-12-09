"""Explicit-file local conversion and lexical vector retrieval; no network/model downloads."""
import argparse, collections, hashlib, json, math, os, re, subprocess, tempfile, unicodedata
from pathlib import Path
from markitdown import MarkItDown
from qdrant_client import QdrantClient, models

HERE=Path(__file__).resolve().parent
ROOT=Path.home()/"Library/Application Support/Dvir-Core/knowledge"
DIM=2048
COLLECTION="lexical-v1"
MAX_INPUT=5*1024*1024
MAX_TEXT=500000
FORMATS={".txt",".md",".html",".htm"}
def vector(text):
    tokens=re.findall(r"[^\W_]+",unicodedata.normalize("NFKC",text).casefold())
    c=collections.Counter(tokens)
    v=[0.0]*DIM
    for word,count in c.items():
        digest=hashlib.sha256(word.encode()).digest()
        i=int.from_bytes(digest[:4],"big")%DIM
        v[i]+=(1+math.log(count))*(1 if digest[4]&1 else -1)
    norm=math.sqrt(sum(x*x for x in v))
    return [x/norm for x in v] if norm else v
def chunks(text):
    # Overlapping character windows, stable across reindexing.
    return [text[i:i+1200] for i in range(0,len(text),1000) if text[i:i+1200].strip()]
def convert(path,backend):
    # Caller explicitly supplies a single regular file; reject URLs and symlinks.
    path=Path(path).expanduser()
    if path.is_symlink() or not path.is_file() or path.suffix.lower() not in FORMATS:
        raise ValueError("Expected a regular TXT, MD or HTML file")
    if path.stat().st_size>MAX_INPUT:raise ValueError("Input exceeds 5 MiB")
    if backend=="markitdown":
        if path.suffix.lower() in (".txt",".md"):text=path.read_text(encoding="utf-8")
        else:text=MarkItDown().convert(str(path)).text_content
    else:
        if path.suffix.lower() not in (".html",".htm"):raise ValueError("Docling adapter currently supports HTML only")
        py=HERE.parent/"docling/.venv/bin/python"
        p=subprocess.run([str(py),str(HERE/"docling_convert.py"),str(path.resolve())],
                         capture_output=True,text=True,timeout=60,check=True,
                         env={**os.environ,"HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1"})
        text=p.stdout
    if not text.strip() or len(text)>MAX_TEXT:raise ValueError("Converted text empty or exceeds limit")
    return text
def open_index(root):
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    client=QdrantClient(path=str(root))
    if not client.collection_exists(COLLECTION):
        client.create_collection(COLLECTION,vectors_config=models.VectorParams(size=DIM,distance=models.Distance.COSINE))
    return client
def index(client,text,label):
    # Content-addressed, immutable document revisions; no deletion.
    digest=hashlib.sha256(text.encode()).hexdigest()
    points=[]
    import uuid
    for i,part in enumerate(chunks(text)):
        points.append(models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL,digest+":"+str(i))),
           vector=vector(part),payload={"document":digest,"label":label,"chunk":i,"text":part}))
    client.upsert(COLLECTION,points)
    return {"document":digest,"chunks":len(points)}
def index_pdf(client,document,label):
    """Retain PDF page provenance, source hash and method; refuse incomplete extraction."""
    import uuid
    if not document.get("complete"):raise ValueError("Incomplete PDF; enable explicit OCR or inspect the source")
    digest=document["source_sha256"]
    if not re.fullmatch(r"[0-9a-f]{64}",digest):raise ValueError("Invalid PDF identity")
    pts=[]
    for page in document["pages"]:
        if page["method"] not in ("text-layer","ocr"):raise ValueError("Unverified page extraction")
        for i,part in enumerate(chunks(page["text"])):
            key=digest+":pdf:"+str(page["page"])+":"+str(i)
            pts.append(models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL,key)),vector=vector(part),
                payload={"document":digest,"label":label,"chunk":i,"text":part,"page":page["page"],"extraction_method":page["method"]}))
    if not pts:raise ValueError("No indexable PDF text")
    client.upsert(COLLECTION,pts)
    return {"document":digest,"chunks":len(pts),"pages":len(document["pages"])}
def search(client,query,limit=5):
    v=vector(query)
    if not any(v):raise ValueError("Empty query")
    return [{"score":round(p.score,4),"label":p.payload["label"],"chunk":p.payload["chunk"],"text":p.payload["text"],**({"page":p.payload["page"],"extraction_method":p.payload["extraction_method"],"source_sha256":p.payload["document"]} if "page" in p.payload else {})}
            for p in client.query_points(COLLECTION,query=v,limit=limit).points if p.score>0]
def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="action",required=True)
    q=sub.add_parser("index");q.add_argument("file");q.add_argument("--backend",choices=["markitdown","docling"],default="markitdown")
    q=sub.add_parser("index-pdf");q.add_argument("file");q.add_argument("--ocr",action="store_true")
    q=sub.add_parser("search");q.add_argument("query");q.add_argument("--limit",type=int,default=5)
    sub.add_parser("status")
    a=p.parse_args()
    if a.action=="index":text=convert(a.file,a.backend)
    if a.action=="index-pdf":
        from pdf_extract import extract
        document=extract(a.file,a.ocr)
        if not document["complete"]:raise ValueError("Incomplete PDF; no index changes made")
    client=open_index(ROOT/"index")
    try:
        if a.action=="index":out=index(client,text,Path(a.file).name)
        elif a.action=="index-pdf":out=index_pdf(client,document,Path(a.file).name)
        elif a.action=="search":
            if not 1<=a.limit<=20:raise ValueError("Limit must be 1–20")
            out=search(client,a.query,a.limit)
        else:out={"chunks":client.count(COLLECTION,exact=True).count,"retrieval":"local lexical feature hashing; not semantic embeddings"}
        if a.action in ("index","index-pdf","status"):
            status={"chunks":client.count(COLLECTION,exact=True).count,
                    "retrieval":"local lexical feature hashing; not semantic embeddings"}
            fd,tmp=tempfile.mkstemp(prefix=".status-",dir=ROOT)
            with os.fdopen(fd,"w") as f:json.dump(status,f)
            os.replace(tmp,ROOT/"status.json")
        print(json.dumps(out,ensure_ascii=False))
    finally:client.close()
if __name__=="__main__":main()
