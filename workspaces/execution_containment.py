"""Bounded no-inference execution containment for the trusted fixture dispatcher.

Use the official pinned Codex sandbox command as an OS sandbox launcher, never
exec/app-server/turn/start. Scope includes the allocated synthetic state, exact
engine executable, interpreter/runtime and trusted product code. Not a native
provider credential boundary or proof of descendant quiescence.
"""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import sysconfig

PIN = "codex-cli 0.175.0"
CODE_DIRS = ("workflows","gateway","dashboard","workspaces","integrations/mcp")
REPO = Path(__file__).resolve().parents[1]

def _private_dir(path):
    p=Path(path)
    s=p.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
        raise PermissionError("private owned scope required")
    return p.resolve(strict=True)

def _file(path):
    p=Path(path).resolve(strict=True)
    s=p.stat()
    if not stat.S_ISREG(s.st_mode) or s.st_mode&0o022 or s.st_uid not in (0,os.getuid()):
        raise PermissionError("trusted immutable executable required")
    return p

def engine_command(argv, state, work, env):
    """Return exact command and environment; no raw launch fallback.

    The caller is the canonical guarded dispatcher, not an HTTP/job argument.
    Only fixture state is writable. The executable and product code remain
    read-only. The current Python shebang is supported for A9's unchanged
    synthetic substitute engine; no arbitrary interpreter or shell parsing.
    """
    if sys.platform not in ("darwin","linux"):
        raise PermissionError("unsupported containment platform")
    if not isinstance(argv,(list,tuple)) or not argv or not all(type(x) is str for x in argv):
        raise ValueError("exact executable argv required")
    state,work=_private_dir(state),_private_dir(work)
    if state==work or not work.is_relative_to(state):
        raise PermissionError("engine workspace not allocated")
    home=_private_dir(work/"home")
    cli=_file(Path.home()/".local/bin/codex")
    python=_file(sys.executable)
    exe=_file(argv[0])
    # Resolve interpreter and executable symlinks before the OS sandbox;
    # don't grant their parent directories or the user's home.
    with exe.open("rb") as f:
        first=f.readline(4096)
    cmd=[str(exe),*argv[1:]]
    if first.startswith(b"#!"):
        shebang=first[2:].strip().decode("utf-8")
        if shebang!=sys.executable and shebang!=str(python):
            raise PermissionError("unqualified script interpreter")
        cmd=[str(python),str(exe),*argv[1:]]
    paths={":minimal":"read",str(state):"write",str(exe):"read",str(python):"read"}
    # Python.framework is a narrow installed runtime on macOS, not /usr or
    # /opt/homebrew. On Linux allow only the stdlib, not the whole base prefix.
    prefix=Path(sys.base_prefix).resolve(strict=True)
    if sys.platform=="darwin" and "Python.framework" in prefix.parts:
        paths[str(prefix)]="read"
    else:
        paths[str(Path(sysconfig.get_path("stdlib")).resolve(strict=True))]="read"
    # The qualification checkout contains product sources only in these
    # explicit modules. Do not grant the repository root, .git, user home,
    # arbitrary caller roots or sibling project data.
    for name in CODE_DIRS:
        p=(REPO/name).resolve(strict=True)
        if not p.is_relative_to(REPO) or not p.is_dir():
            raise PermissionError("invalid product code scope")
        paths[str(p)]="read"
    if any(p==state or state.is_relative_to(p) or p.is_relative_to(state) for p in (REPO,prefix)):
        raise PermissionError("state must be separate from code/runtime")
    # Separate credential-free config; nothing copied from the real CODEX_HOME.
    codehome=home/"sandbox-config"
    codehome.mkdir(mode=0o700,exist_ok=False)
    safe={"PATH":"/usr/bin:/bin","HOME":str(home),"CODEX_HOME":str(codehome),
          "TMPDIR":str(work),"DAGU_HOME":str(home),"PYTHONPATH":str(REPO),
          "PYTHONDONTWRITEBYTECODE":"1","LC_ALL":"C"}
    # No user config, API keys, proxies, MCP, provider credentials or environment
    # overrides. The version command is diagnostic only, not an engine launch.
    version=subprocess.run([str(cli),"--version"],env=safe,cwd=work,
                           capture_output=True,text=True,timeout=15)
    if version.returncode or version.stdout.strip()!=PIN:
        raise PermissionError("pinned sandbox executable unavailable")
    fs="{"+",".join(json.dumps(k,ensure_ascii=False)+"="+json.dumps(v) for k,v in paths.items())+"}"
    args=[str(cli),"-c",'default_permissions="dvir_engine"',
          "-c","permissions.dvir_engine.filesystem="+fs,
          "-c","permissions.dvir_engine.network.enabled=false",
          "sandbox","--",*cmd]
    return args,safe
