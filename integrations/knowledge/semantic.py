"""Explicit-file semantic retrieval via an already installed local BGE-M3 model.
No cloud endpoint, model pull, automatic indexing, or generation.
"""
import argparse,hashlib,json,math,os,re,stat,subprocess,tempfile,time,urllib.request,urllib.error,uuid
from pathlib import Path
from qdrant_client import QdrantClient,models
from engine import ROOT,convert,chunks,MAX_TEXT
MODEL="bge-m3:latest"
ORIGIN="http://127.0.0.1:11434"
DIM=1024
MAX_BATCH=32
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise urllib.error.URLError("Redirect refused")
def request(path,body=None):
    if path not in ("/api/tags","/api/ps","/api/embed"):raise ValueError("Unknown endpoint")
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    req=urllib.request.Request(ORIGIN+path,data=json.dumps(body).encode() if body is not None else None,headers={"Content-Type":"application/json"})
    with op.open(req,timeout=90 if body else 5) as r:raw=r.read(4*1024*1024+1)
    if len(raw)>4*1024*1024:raise ValueError("Response too large")
    return json.loads(raw)
def installed_digest():
    items=[m for m in request("/api/tags")["models"] if m.get("name")==MODEL]
    if len(items)!=1:raise ValueError("Required local model not installed; automatic download disabled")
    digest=items[0].get("digest")
    if not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest):raise ValueError("Invalid model digest")
    return digest
def resource_gate():
    # Conservative gate: no competing loaded model, sufficient free disk and memory diagnostic.
    if request("/api/ps")["models"]:raise ValueError("Ollama already has a loaded model; retry when idle")
    import shutil
    if shutil.disk_usage("/System/Volumes/Data").free<80*1024**3:raise ValueError("Insufficient disk reserve")
    p=subprocess.run(["/usr/bin/memory_pressure","-Q"],capture_output=True,text=True,timeout=5,check=True)
    m=re.search(r"System-wide memory free percentage:\s*(\d+)%",p.stdout)
    if not m or int(m[1])<25:raise ValueError("Memory diagnostic gate not satisfied")
    return int(m[1])
def embed(texts,digest):
    if not isinstance(texts,list) or not 1<=len(texts)<=MAX_BATCH or any(not isinstance(t,str) or not t.strip() or len(t)>2400 for t in texts):raise ValueError("Invalid embedding batch")
    if installed_digest()!=digest:raise ValueError("Embedding model changed")
    memory=resource_gate()
    start=time.monotonic()
    result=request("/api/embed",{"model":MODEL,"input":texts,"truncate":False,"keep_alive":0})
    vec=result.get("embeddings")
    if not isinstance(vec,list) or len(vec)!=len(texts):raise ValueError("Invalid embedding response")
    for v in vec:
        if not isinstance(v,list) or len(v)!=DIM or any(type(x) not in (float,int) or not math.isfinite(x) for x in v) or not any(v):raise ValueError("Invalid vector")
    if installed_digest()!=digest:raise ValueError("Embedding model changed during request")
    return vec,{"wall_ms":round(1000*(time.monotonic()-start)),"load_ms":round(result.get("load_duration",0)/1e6),"eval_tokens":result.get("prompt_eval_count"),"memory_free_diagnostic_before":memory}
def collection(digest):return "bge-m3-"+digest
def open_index(root,digest):
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    client=QdrantClient(path=str(root))
    name=collection(digest)
    if not client.collection_exists(name):client.create_collection(name,vectors_config=models.VectorParams(size=DIM,distance=models.Distance.COSINE))
    return client
def put(client,digest,text,label,embedder=embed):
    parts=chunks(text)
    if not parts or len(text)>MAX_TEXT or len(parts)>MAX_BATCH:raise ValueError("Semantic ingestion limited to 32 chunks per explicit file")
    vectors,metrics=embedder(parts,digest)
    doc=hashlib.sha256(text.encode()).hexdigest()
    pts=[models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL,doc+":"+str(i))),vector=v,payload={"document":doc,"label":label,"chunk":i,"text":part}) for i,(part,v) in enumerate(zip(parts,vectors))]
    client.upsert(collection(digest),pts)
    return {"document":doc,"chunks":len(pts),"metrics":metrics}
def search(client,digest,query,limit=5,embedder=embed):
    if type(limit) is not int or not 1<=limit<=20:raise ValueError("Invalid limit")
    vectors,metrics=embedder([query],digest)
    return {"results":[{"label":p.payload["label"],"chunk":p.payload["chunk"],"text":p.payload["text"],"score":round(p.score,4)} for p in client.query_points(collection(digest),query=vectors[0],limit=limit).points],"metrics":metrics}
def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="action",required=True)
    x=sub.add_parser("index");x.add_argument("file")
    x=sub.add_parser("search");x.add_argument("query");x.add_argument("--limit",type=int,default=5)
    sub.add_parser("status");a=p.parse_args()
    digest=installed_digest()
    if a.action=="index":text=convert(a.file,"markitdown")
    client=open_index(ROOT/"semantic-index",digest)
    try:
        if a.action=="index":out=put(client,digest,text,Path(a.file).name)
        elif a.action=="search":out=search(client,digest,a.query,a.limit)
        else:out={"chunks":client.count(collection(digest),exact=True).count,"model":MODEL,"dimension":DIM,"model_digest":digest}
        print(json.dumps(out,ensure_ascii=False))
    finally:client.close()
if __name__=="__main__":main()
