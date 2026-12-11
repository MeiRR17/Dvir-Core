"""Explicitly approved, controller-only local dashboard capture. No MCP exposure."""
import hashlib
import os
import stat
import uuid
from datetime import datetime, timezone
from evidence import validate_record
from evidence_artifacts import verify_artifact

DASHBOARD = "http://127.0.0.1:18766"
MAX_BYTES = 20 * 1024 * 1024

def archive_png(root, store, run_id, step_id, data, *, owner_approved=False, project=None, plan_id=None):
    """Store capture bytes in a trusted private root; not proof of backend correctness."""
    if owner_approved is not True:
        raise PermissionError("explicit capture approval required")
    if not isinstance(data, bytes) or not 24 <= len(data) <= MAX_BYTES or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("invalid or oversized PNG")
    evidence_id = uuid.uuid4().hex
    name = evidence_id + ".png"
    record = dict(run_id=run_id, step_id=step_id, evidence_id=evidence_id,
                  observed_at_utc=datetime.now(timezone.utc).isoformat().replace("+00:00","Z"),
                  source="controller", status="executed",
                  claim="Approved dashboard screenshot archived",
                  acceptance_criterion="capture saved; digest checked; visible state only",
                  artifact=dict(path=run_id+"/"+name, byte_length=len(data),
                                sha256=hashlib.sha256(data).hexdigest(), media_type="image/png"))
    if project is not None or plan_id is not None:
        record.update(project=project, plan_id=plan_id)
    validate_record(record)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    root_fd = os.open(root, flags)
    try:
        info = os.fstat(root_fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("archive root must be private and controller-owned")
        try:
            os.mkdir(run_id, mode=0o700, dir_fd=root_fd)
        except FileExistsError:
            pass
        run_fd = os.open(run_id, flags, dir_fd=root_fd)
        try:
            info = os.fstat(run_fd)
            if info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise PermissionError("run directory must be private")
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=run_fd)
            try:
                with os.fdopen(fd, "wb") as out:
                    out.write(data)
                    out.flush()
                    os.fsync(out.fileno())
                if not verify_artifact(root, record):
                    raise IOError("artifact integrity check failed")
                store.append(record)
            except Exception:
                os.unlink(name, dir_fd=run_fd)
                raise
        finally:
            os.close(run_fd)
    finally:
        os.close(root_fd)
    return record

def capture_dashboard(root, store, run_id, step_id, *, owner_approved=False, project=None, plan_id=None):
    """Requires separately installed Playwright and Chromium. No installation or fallback."""
    if owner_approved is not True:
        raise PermissionError("explicit capture approval required")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            context = browser.new_context(viewport={"width":1440,"height":1000},
                                          service_workers="block", accept_downloads=False)
            context.route("**/*", lambda route: route.continue_() if
                          route.request.method == "GET" and route.request.url in
                          (DASHBOARD+"/", DASHBOARD+"/snapshot") else route.abort())
            page = context.new_page()
            response = page.goto(DASHBOARD+"/", wait_until="domcontentloaded", timeout=10000)
            if response is None or not response.ok:
                raise RuntimeError("dashboard unavailable")
            page.wait_for_function("""document.querySelector('#evidence-state')?.textContent.trim().length > 0 &&
                !document.querySelector('#updated')?.textContent.includes('לא ניתן')""", timeout=10000)
            data = page.screenshot(type="png", full_page=True, timeout=10000)
        finally:
            browser.close()
    return archive_png(root, store, run_id, step_id, data, owner_approved=True,
                       project=project, plan_id=plan_id)
