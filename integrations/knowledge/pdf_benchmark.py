"""Synthetic Hebrew/English text PDF and image-only PDF; no private corpus."""
import hashlib,json,os,re,subprocess,tempfile,time,unicodedata
from pathlib import Path
from PIL import Image
from pdf_extract import extract
HERE=Path(__file__).resolve().parent
STATE=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
EXPECTED=["שלום עולם לימוד תורה","Local document extraction test"]
def normalize(t):
    return " ".join("".join(c for c in unicodedata.normalize("NFKC",t) if unicodedata.category(c)!="Cf").split())
def cer(expected,observed):
    row=list(range(len(observed)+1))
    for i,a in enumerate(expected,1):
        nxt=[i]
        for j,b in enumerate(observed,1):nxt.append(min(row[j]+1,nxt[-1]+1,row[j-1]+int(a!=b)))
        row=nxt
    return row[-1]/max(1,len(expected))
def main():
    with tempfile.TemporaryDirectory(prefix="dvir-pdf-fixture-",dir="/tmp") as d:
        root=Path(d).resolve();text=root/"text.pdf";scan=root/"scan.pdf"
        subprocess.run(["/usr/bin/swift",str(HERE/"pdf_fixture.swift"),str(text)],check=True,timeout=60,capture_output=True)
        subprocess.run(["/opt/homebrew/bin/pdftoppm","-f","1","-l","1","-r","220","-png","-singlefile",str(text),str(root/"fixture")],check=True,timeout=20,capture_output=True)
        with Image.open(root/"fixture.png") as im:
            assert im.width>1000 and im.height>1000
            im.convert("RGB").save(scan,"PDF",resolution=220)
        before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (text,scan)}
        layer=extract(text);empty=extract(scan);recognized=extract(scan,ocr=True)
        assert layer["pages"][0]["method"]=="text-layer"
        assert empty["pages"][0]["method"]=="needs-ocr" and not empty["complete"]
        assert recognized["pages"][0]["method"]=="ocr" and recognized["complete"]
        expected=normalize(" ".join(EXPECTED))
        for name,result in (("text-layer",layer),("ocr",recognized)):
            got=normalize(result["pages"][0]["text"])
            print(name,repr(got),"CER",cer(expected,got),flush=True)
        assert all(hashlib.sha256(p.read_bytes()).hexdigest()==h for p,h in before.items())
        data={"at":time.time(),"status":"verified","fixture":"Synthetic one-page Hebrew and English, text-layer and image-only PDFs",
              "text_layer":{"cer":round(cer(expected,normalize(layer["pages"][0]["text"])),4),"wall_ms":layer["wall_ms"]},
              "ocr":{"cer":round(cer(expected,normalize(recognized["pages"][0]["text"])),4),"wall_ms":recognized["wall_ms"],"language":"heb+eng","dpi":180},
              "scan_without_ocr":"needs-ocr","source_unchanged":True,"private_documents":0,"model_downloads":0}
        if data["text_layer"]["cer"]>0.1 or data["ocr"]["cer"]>0.25:data["status"]="quality-review-required"
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".pdf-benchmark-",dir=STATE)
    with os.fdopen(fd,"w") as f:json.dump(data,f)
    os.replace(tmp,STATE/"pdf-benchmark.json");print(json.dumps(data))
    if data["status"]!="verified":raise SystemExit(1)
if __name__=="__main__":main()
