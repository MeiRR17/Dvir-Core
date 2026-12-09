"""Single-use MLX worker; accepts only local paths from parent process."""
import json,resource,sys
from pathlib import Path
from importlib.metadata import version
import mlx_whisper
wav,model,out=map(Path,sys.argv[1:])
if not wav.is_file() or not (model/"weights.safetensors").is_file():raise ValueError("Local inputs required")
if version("mlx-whisper")!="0.4.3":raise ValueError("Uncommissioned MLX Whisper version")
d=mlx_whisper.transcribe(str(wav),path_or_hf_repo=str(model),language="he",task="transcribe",temperature=0.0,
                          condition_on_previous_text=False,word_timestamps=False,verbose=None)
result={"engine":"mlx-whisper "+version("mlx-whisper"),"language":d["language"],"text":d["text"],
        "segments":[{"start":s["start"],"end":s["end"],"text":s["text"]} for s in d["segments"]],
        "peak_rss_bytes":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
out.write_text(json.dumps(result,ensure_ascii=False))
