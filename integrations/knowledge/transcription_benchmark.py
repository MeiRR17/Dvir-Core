"""Synthetic macOS Hebrew voice fixture; no personal recording or transcript retained."""
import json,os,re,subprocess,tempfile,time,unicodedata
from pathlib import Path
from transcribe import transcribe,ROOT
TEXT="שלום עולם. היום אנחנו לומדים כיצד לחפש מידע בעברית במחשב המקומי. המערכת שומרת על פרטיות המסמכים."
def normalize(t):
    return " ".join(re.findall(r"[^\W_]+",unicodedata.normalize("NFKC",t).casefold()))
def distance(a,b):
    row=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        nxt=[i]
        for j,y in enumerate(b,1):nxt.append(min(row[j]+1,nxt[-1]+1,row[j-1]+int(x!=y)))
        row=nxt
    return row[-1]
def main():
    with tempfile.TemporaryDirectory(prefix="dvir-asr-test-",dir="/private/tmp") as d:
        p=Path(d)/"fixture.aiff"
        subprocess.run(["/usr/bin/say","-v","Carmit","-r","155","-o",str(p),TEXT],check=True,timeout=30,capture_output=True)
        result=transcribe(p)
        ref=normalize(TEXT);got=normalize(result["text"])
        wer=distance(ref.split(),got.split())/len(ref.split())
        cer=distance(ref,got)/len(ref)
        print("Synthetic transcript",got,flush=True)
        data={k:result[k] for k in ("model","revision","engine","audio_seconds","wall_ms","memory_free_diagnostic_before","worker_peak_rss_bytes","language")}
        data.update(at=time.time(),status="verified" if wer<=0.35 and result["segments"] and result["language"]=="he" else "quality-review-required",
                    fixture="One synthetic Hebrew macOS Carmit utterance",word_error_rate=round(wer,4),character_error_rate=round(cer,4),
                    real_time_factor=round(result["wall_ms"]/1000/result["audio_seconds"],4),segments=len(result["segments"]),
                    private_recordings=0,model_downloads=0,whisper_cpp_inference=False)
    fd,tmp=tempfile.mkstemp(prefix=".transcription-",dir=ROOT)
    with os.fdopen(fd,"w") as f:json.dump(data,f)
    os.replace(tmp,ROOT/"transcription-benchmark.json");print(json.dumps(data))
    if data["status"]!="verified":raise SystemExit(1)
if __name__=="__main__":main()
