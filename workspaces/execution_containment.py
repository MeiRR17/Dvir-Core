"""Bounded no-inference execution containment for the trusted fixture dispatcher.

Use the official pinned Codex sandbox command as an OS sandbox launcher, never
exec/app-server/turn/start. Scope includes the allocated synthetic state, exact
engine executable, interpreter/runtime and trusted product code. Not a native
provider credential boundary or proof of descendant quiescence.
"""
import hashlib
import json
import re
import os
from pathlib import Path
import stat
import subprocess
import sys
import sysconfig
import time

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

def python_runtime_libraries():
    """Resolve only the installed interpreter's known native dependencies.

    dyld cannot traverse Homebrew opt aliases under this sandbox. Load the
    exact immutable canonical files before importing the dependent extensions.
    No directory permission, DYLD environment override, or copied dylib.
    """
    prefix=Path(sys.base_prefix).resolve(strict=True)
    if sys.platform!="darwin" or "Python.framework" not in prefix.parts:
        return ()
    names=("/opt/homebrew/opt/sqlite/lib/libsqlite3.dylib",
           "/opt/homebrew/opt/openssl@3/lib/libcrypto.3.dylib",
           "/opt/homebrew/opt/openssl@3/lib/libssl.3.dylib")
    return tuple(str(_file(name)) for name in names if Path(name).is_file())

def protected_step_bootstrap(import_root):
    """Fixed trusted Python entrypoint; no prompt or job-supplied code."""
    libraries=python_runtime_libraries()
    return ("import sys,ctypes;[ctypes.CDLL(p,mode=ctypes.RTLD_GLOBAL) for p in "
            +repr(libraries)+"];sys.path.insert(0,"+repr(str(import_root))
            +");from workflows.cli import main;raise SystemExit(main())")

def prepare_import_root(work):
    """Expose only selected product modules through a private import root.

    Python needs to enumerate its import root. Do not grant the real checkout
    root, which can contain unrelated files. The actual source targets are
    read-only; the projection is also explicitly read-only in the profile.
    """
    work=_private_dir(work)
    root=work/"product-imports"
    root.mkdir(mode=0o700,exist_ok=False)
    for name in CODE_DIRS:
        target=(REPO/name).resolve(strict=True)
        if not target.is_relative_to(REPO) or not target.is_dir():
            raise PermissionError("invalid product source scope")
        alias=root/name
        alias.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        alias.symlink_to(target,target_is_directory=True)
    return root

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
        for library in python_runtime_libraries():
            paths[library]="read"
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
    import_root=work/"product-imports"
    if import_root.exists():
        import_root=_private_dir(import_root)
        for name in CODE_DIRS:
            alias=import_root/name
            if not alias.is_symlink() or alias.resolve(strict=True)!=(REPO/name).resolve(strict=True):
                raise PermissionError("product import scope changed")
        paths[str(import_root)]="read"
    # Separate credential-free config; nothing copied from the real CODEX_HOME.
    codehome=home/"sandbox-config"
    codehome.mkdir(mode=0o700,exist_ok=False)
    safe={"PATH":"/usr/bin:/bin","HOME":str(home),"CODEX_HOME":str(codehome),
          "TMPDIR":str(work),"DAGU_HOME":str(home),"PYTHONPATH":str(import_root if import_root.exists() else work),
          "PYTHONDONTWRITEBYTECODE":"1","LC_ALL":"C"}
    # No user config, API keys, proxies, MCP, provider credentials or environment
    # overrides. The version command is diagnostic only, not an engine launch.
    version=subprocess.run([str(cli),"--version"],env=safe,cwd=work,
                           capture_output=True,text=True,timeout=15)
    if version.returncode or version.stdout.strip()!=PIN:
        raise PermissionError("pinned sandbox executable unavailable")
    socket_args=[]
    # Dagu 2.27.0 hardcodes /tmp/@dagu_<identity>_<md5-prefix>.sock on
    # Unix. Permit precisely this run's local IPC endpoint on macOS, not
    # /tmp, all Unix sockets, localhost TCP, or external network.
    if exe.name=="dagu":
        if sys.platform!="darwin":
            raise PermissionError("Dagu scoped Unix socket not qualified on this platform")
        if (len(argv)!=7 or argv[1:3]!=["start","--dagu-home"]
            or argv[3]!=str(home) or argv[4]!="--run-id"
            or not re.fullmatch(r"[0-9a-f]{32}",argv[5])
            or Path(argv[6]).resolve()!=work/"workflow.yaml"):
            raise PermissionError("exact Dagu fixture invocation required")
        v=subprocess.run([str(exe),"version"],env=safe,cwd=work,capture_output=True,text=True,timeout=15)
        if v.returncode or v.stdout.strip()!="2.27.0":
            raise PermissionError("unqualified Dagu socket convention")
        tag=hashlib.md5(("workflow"+argv[5]).encode(),usedforsecurity=False).hexdigest()[:6]
        socket=Path("/tmp").resolve()/("@dagu_workflow_"+tag+".sock")
        if os.path.lexists(socket):
            raise PermissionError("Dagu run socket already exists")
        paths[str(socket)]="write"
        socket_args=["--allow-unix-socket",str(socket)]
    fs="{"+",".join(json.dumps(k,ensure_ascii=False)+"="+json.dumps(v) for k,v in paths.items())+"}"
    args=[str(cli),"-c",'default_permissions="dvir_engine"',
          "-c","permissions.dvir_engine.filesystem="+fs,
          "-c","permissions.dvir_engine.network.enabled=false",
          "sandbox",*socket_args,"--",*cmd]
    return args,safe

# Trusted synthetic Darwin supervision only. Seatbelt inherits across fork/exec,
# but permits setsid/setpgid. Observe its actual kernel policy on live processes
# instead of treating process-group drainage as complete domain quiescence.
# sandbox_check is a private Darwin API: unsupported/ambiguous observations
# fail closed. This is not a general adversarial or native-provider boundary.
class FixtureDomain:
    def __init__(self, state, work):
        import ctypes
        import tempfile
        import uuid
        if sys.platform != "darwin":
            raise PermissionError("fixture terminal domain unqualified")
        self.state, self.work = _private_dir(state), _private_dir(work)
        if not self.work.is_relative_to(self.state):
            raise PermissionError("fixture scope mismatch")
        self._ctypes = ctypes
        try:
            self._lib = ctypes.CDLL("/usr/lib/libsandbox.1.dylib", use_errno=True)
            self._check = self._lib.sandbox_check
            self._check.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
            self._check.restype = ctypes.c_int
            self._flags = 1 | ctypes.c_int.in_dll(self._lib, "SANDBOX_CHECK_NO_REPORT").value
            if self._flags != 1073741825:
                raise PermissionError("unknown sandbox filter ABI")
        except (OSError, ValueError, AttributeError) as exc:
            raise PermissionError("kernel sandbox observation unavailable") from exc
        self._external = tempfile.TemporaryDirectory(prefix="dvir-fixture-proof-")
        try:
            external = Path(self._external.name).resolve(strict=True)
            if external.is_relative_to(self.state) or self.state.is_relative_to(external):
                raise PermissionError("negative marker is not outside fixture")
            nonce = uuid.uuid4().hex
            self._markers = (self.work / ("domain-" + nonce), external / ("outside-" + nonce))
            self._identities = []
            for marker in self._markers:
                fd = os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o400)
                with os.fdopen(fd, "wb") as f:
                    f.write(nonce.encode())
                st = marker.lstat()
                self._identities.append((st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns))
            self._observed = False
            if self._classify(os.getpid()) != (0, 0):
                raise PermissionError("supervisor marker positive control failed")
        except BaseException:
            self.close()
            raise

    def close(self):
        self._external.cleanup()

    def _intact(self):
        for marker, expected in zip(self._markers, self._identities):
            st = marker.lstat()
            if not stat.S_ISREG(st.st_mode) or (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns) != expected:
                raise PermissionError("fixture domain marker changed")

    def _classify(self, pid):
        result = []
        for marker in self._markers:
            self._ctypes.set_errno(0)
            status = self._check(pid, b"file-read-data", self._flags,
                                 self._ctypes.c_char_p(os.fsencode(marker)))
            if status not in (0, 1) or self._ctypes.get_errno():
                raise PermissionError("kernel sandbox observation ambiguous")
            result.append(status)
        return tuple(result)

    def _census(self):
        # Only inspect same-UID process identity metadata and synthetic marker
        # permissions. Never signal or inspect another process's actual files.
        with subprocess.Popen(["/bin/ps", "-axo", "uid=,pid=,pgid=,stat=,lstart="],
                env={"PATH":"/usr/bin:/bin","LC_ALL":"C"},
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as ps:
            out, _ = ps.communicate(timeout=3)
            if ps.returncode != 0:
                raise PermissionError("process census unavailable")
            scanner = ps.pid
        rows = {}
        for line in out.splitlines():
            uid, pid, pgid, status, started = line.split(None, 4)
            pid = int(pid)
            if int(uid) == os.getuid() and pid != scanner and not status.startswith("Z"):
                rows[pid] = (int(pgid), started)
        if os.getpid() not in rows:
            raise PermissionError("process census lacks supervisor")
        return rows

    def observe_group(self, pgid):
        self._intact()
        for pid, (group, started) in self._census().items():
            if group == pgid and self._classify(pid) == (0, 1):
                # A live sandboxed member of the exact owned group was
                # observed by the supervisor, not reported by the engine.
                self._observed = True
                return True
        return False

    def quiescent(self, _binding):
        if not self._observed:
            return False
        try:
            self._intact()
            if self._classify(os.getpid()) != (0, 0):
                return False
            # A vanished/replaced PID is uncertainty, not absence. Require
            # two stable same-UID censuses bracketing the kernel permission
            # queries, twice. A matching escaped member retains the lease.
            until = time.monotonic() + 4
            stable = 0
            while time.monotonic() < until:
                try:
                    before = self._census()
                    if any(self._classify(pid) == (0, 1) for pid in before):
                        return False
                    after = self._census()
                    if before == after:
                        stable += 1
                        if stable == 2:
                            self._intact()
                            return True
                    else:
                        stable = 0
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                    # A transient census/query race is not absence. A
                    # subsequent complete stable observation may resolve it.
                    stable = 0
                time.sleep(.025)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            return False
        return False


def gated_engine_command(command):
    """Same sandbox, same engine; a one-byte supervisor gate before exec.

    The actual child remains in the same inherited Seatbelt policy through
    exec. There is no second scheduler or raw engine fallback.
    """
    split = command.index("--")
    engine = command[split+1:]
    python = str(_file(sys.executable))
    bootstrap = ("import os,sys;"
                 "assert os.read(0,1)==b'G';"
                 "fd=os.open('/dev/null',os.O_RDONLY);os.dup2(fd,0);"
                 "os.close(fd) if fd!=0 else None;"
                 "os.execv(sys.argv[1],sys.argv[1:])")
    return [*command[:split+1], python, "-I", "-c", bootstrap, *engine]
