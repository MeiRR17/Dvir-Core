"""Bounded, page-aware local PDF extraction. OCR is explicit and only for blank text layers."""
import argparse,hashlib,json,os,re,stat,subprocess,tempfile,time,unicodedata
from pathlib import Path
TOOLS=Path("/opt/homebrew/bin")
MAX_BYTES=5*1024*1024
MAX_PAGES=20
MAX_TEXT=500000
MAX_POINT=1440
DPI=180
def read_pdf(path):
    p=Path(path).expanduser()
    if p.suffix.lower()!=".pdf" or any(x.is_symlink() for x in (p,*p.parents)):raise ValueError("Expected a non-symlink PDF path")
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_size>MAX_BYTES:raise ValueError("Expected regular PDF <=5 MiB")
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES or not raw.startswith(b"%PDF-"):raise ValueError("Invalid PDF input")
    return raw
def extract(path,ocr=False,seconds=90):
    if type(ocr) is not bool or not 0<seconds<=120:raise ValueError("Invalid extraction budget")
    raw=read_pdf(path);end=time.monotonic()+seconds;start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix="dvir-pdf-") as d:
        root=Path(d);source=root/"source.pdf";source.write_bytes(raw)
        env={"PATH":"/opt/homebrew/bin:/usr/bin:/bin","HOME":d,"TMPDIR":d,"LC_ALL":"en_US.UTF-8","OMP_THREAD_LIMIT":"2","TESSDATA_PREFIX":"/opt/homebrew/share/tessdata"}
        def run(tool,*args):
            remaining=end-time.monotonic()
            if remaining<=0:raise TimeoutError("PDF extraction budget exhausted")
            p=subprocess.run([str(TOOLS/tool),*map(str,args)],cwd=d,env=env,capture_output=True,timeout=min(remaining,25))
            if p.returncode:raise ValueError(tool+" failed")
            if len(p.stdout)>MAX_TEXT*4:raise ValueError("Extraction output exceeds limit")
            return p.stdout.decode("utf-8",errors="strict")
        info=run("pdfinfo",source)
        match=re.search(r"^Pages:\s*(\d+)\s*$",info,re.M)
        if not match or not 1<=int(match[1])<=MAX_PAGES:raise ValueError("PDF page limit exceeded")
        if not re.search(r"^Encrypted:\s*no\b",info,re.M):raise ValueError("Encrypted PDF not supported")
        n=int(match[1]);sizeinfo=run("pdfinfo","-f",1,"-l",n,source)
        sizes=re.findall(r"^Page\s+\d+\s+size:\s*([\d.]+)\s+x\s+([\d.]+)\s+pts",sizeinfo,re.M)
        if len(sizes)!=n or any(not 0<float(v)<=MAX_POINT for pair in sizes for v in pair):raise ValueError("Page dimensions exceed budget or unavailable")
        if ocr:
            langs=run("tesseract","--list-langs").splitlines()
            if not {"heb","eng"}<=set(langs):raise ValueError("Existing Hebrew/English OCR languages required; no model download")
        pages=[];total=0
        for i in range(1,n+1):
            t=time.monotonic()
            text=run("pdftotext","-f",i,"-l",i,"-enc","UTF-8","-nopgbrk",source,"-").strip()
            # Ignore bidi formatting and whitespace when deciding if a text layer exists.
            visible=any(not c.isspace() and unicodedata.category(c)!="Cf" for c in text)
            method="text-layer" if visible else "needs-ocr"
            if not visible and ocr:
                image=root/("page-"+str(i))
                run("pdftoppm","-f",i,"-l",i,"-r",DPI,"-gray","-png","-singlefile",source,image)
                text=run("tesseract",image.with_suffix(".png"),"stdout","-l","heb+eng","--psm",3).strip()
                image.with_suffix(".png").unlink()
                method="ocr" if text else "ocr-no-text"
            total+=len(text)
            if total>MAX_TEXT:raise ValueError("Converted text exceeds limit")
            pages.append({"page":i,"method":method,"text":text,"wall_ms":round((time.monotonic()-t)*1000)})
    return {"source_sha256":hashlib.sha256(raw).hexdigest(),"pages":pages,"wall_ms":round((time.monotonic()-start)*1000),"ocr_enabled":ocr,"complete":all(p["method"] in ("text-layer","ocr") for p in pages)}
def main():
    p=argparse.ArgumentParser();p.add_argument("file");p.add_argument("--ocr",action="store_true");a=p.parse_args()
    print(json.dumps(extract(a.file,a.ocr),ensure_ascii=False))
if __name__=="__main__":main()
