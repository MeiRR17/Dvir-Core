"""Explicit-file, offline Hebrew transcription using existing pinned MLX weights."""
import argparse,fcntl,hashlib,json,math,os,re,shutil,stat,subprocess,tempfile,time,wave
from pathlib import Path
MODEL="mlx-community/ivrit-ai-whisper-large-v3-turbo-mlx"
REVISION="53ad8c6cd8b32eb0303f093a404ae13c1b1d567f"
CACHE=Path.home()/".cache/huggingface/hub/models--mlx-community--ivrit-ai-whisper-large-v3-turbo-mlx"
PYTHON=Path.home()/"Music/DvirStudio/.venv/bin/python"
ROOT=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
MAX_BYTES=32*1024*1024
MAX_SECONDS=120
FORMATS={".wav":"wav",".mp3":"mp3",".m4a":"mov",".flac":"flac",".aiff":"aiff"}
def model_path():
    root=CACHE/"snapshots"/REVISION
    for name in ("config.json","weights.safetensors"):
        p=root/name
        if not p.is_file() or not p.resolve().is_relative_to((CACHE/"blobs").resolve()):raise ValueError("Pinned cached model unavailable")
    return root
def read_audio(path):
    p=Path(path).expanduser()
    if p.suffix.lower() not in FORMATS or any(x.is_symlink() for x in (p,*p.parents)):raise ValueError("Expected explicit regular audio file")
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or not 0<st.st_size<=MAX_BYTES:raise ValueError("Audio size limit")
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError("Audio size limit")
    return raw,p.suffix.lower()
def gate():
    if shutil.disk_usage("/System/Volumes/Data").free<80*1024**3:raise ValueError("Disk reserve")
    p=subprocess.run(["/usr/bin/memory_pressure","-Q"],capture_output=True,text=True,timeout=5,check=True)
    m=re.search(r"System-wide memory free percentage:\s*(\d+)%",p.stdout)
    if not m or int(m[1])<25:raise ValueError("Memory diagnostic gate")
    return int(m[1])
def transcribe(path,language="he"):
    if language!="he":raise ValueError("This pinned model is commissioned for Hebrew only")
    raw,suffix=read_audio(path);model=model_path()
    if not PYTHON.is_file():raise ValueError("Existing MLX interpreter unavailable")
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(ROOT/"transcription.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(fd,"a") as lock:
        st=os.fstat(lock.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid():raise ValueError("Invalid lock")
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        memory=gate();start=time.monotonic()
        with tempfile.TemporaryDirectory(prefix="dvir-asr-",dir="/private/tmp") as tmp:
            root=Path(tmp);src=root/("source"+suffix);src.write_bytes(raw);wav=root/"normalized.wav"
            env={"HOME":str(Path.home()),"PATH":"/opt/homebrew/bin:/usr/bin:/bin","TMPDIR":tmp,
                 "HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1","PYTHONDONTWRITEBYTECODE":"1","HF_HUB_DISABLE_TELEMETRY":"1"}
            # Decode at most 121 seconds, then reject rather than silently truncate.
            cmd=["/opt/homebrew/bin/ffmpeg","-nostdin","-v","error","-protocol_whitelist","file,pipe","-f",FORMATS[suffix],"-i",str(src),"-map","0:a:0","-vn","-sn","-dn","-t",str(MAX_SECONDS+1),"-ac","1","-ar","16000","-c:a","pcm_s16le",str(wav)]
            subprocess.run(cmd,env=env,cwd=tmp,capture_output=True,timeout=30,check=True)
            with wave.open(str(wav),"rb") as audio:duration=audio.getnframes()/audio.getframerate()
            if not 0<duration<=MAX_SECONDS:raise ValueError("Audio duration exceeds 120 seconds or empty")
            out=root/"result.json"
            worker=Path(__file__).resolve().with_name("transcribe_worker.py")
            subprocess.run([str(PYTHON),str(worker),str(wav),str(model),str(out)],env=env,cwd=tmp,capture_output=True,timeout=180,check=True)
            if not out.is_file() or out.stat().st_size>1024*1024:raise ValueError("Invalid transcript output")
            result=json.loads(out.read_text())
        if result.get("language")!="he" or not isinstance(result.get("text"),str):raise ValueError("Invalid transcript language or text")
        segments=result["segments"]
        if not isinstance(segments,list) or len(segments)>1000:raise ValueError("Invalid segments")
        last=0
        for seg in segments:
            a,b=seg["start"],seg["end"]
            if any(type(x) not in (int,float) or not math.isfinite(x) for x in (a,b)) or not 0<=a<=b<=duration+0.5 or a<last-0.05 or not isinstance(seg["text"],str):raise ValueError("Invalid segment timestamp")
            last=b
        return {"source_sha256":hashlib.sha256(raw).hexdigest(),"language":result["language"],"model":MODEL,"revision":REVISION,
                "segments":segments,"text":result["text"],"audio_seconds":round(duration,3),"wall_ms":round(1000*(time.monotonic()-start)),
                "memory_free_diagnostic_before":memory,"worker_peak_rss_bytes":result["peak_rss_bytes"],"engine":result["engine"]}
def main():
    p=argparse.ArgumentParser();p.add_argument("file");a=p.parse_args()
    print(json.dumps(transcribe(a.file),ensure_ascii=False))
if __name__=="__main__":main()
