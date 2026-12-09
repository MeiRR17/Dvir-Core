"""Verify Serena stdio discovery with an isolated synthetic home."""
import json,os,sys,tempfile
from pathlib import Path
from importlib.metadata import version
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"mcp"))
from smoke import probe
with tempfile.TemporaryDirectory(prefix="dvir-serena-") as d:
    os.environ["HOME"]=d
    os.environ["SERENA_USAGE_REPORTING"]="false"
    result=probe(str(HERE/".venv/bin/serena"),["start-mcp-server","--transport","stdio","--context","agent","--agent-interface","tools","--enable-web-dashboard","false","--enable-gui-log-window","false"],d)
    result["version"]=version("serena-agent")
    result["detail"]="Isolated stdio handshake and tool discovery; no project activated or LSP downloaded"
    print(json.dumps(result))
