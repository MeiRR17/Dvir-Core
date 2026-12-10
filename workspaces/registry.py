"""Workspaces A01: transactional project registry foundation.

This module is not an enrolled device or execution broker. The caller owns the
database connection, private directory permissions and authorization. Import
source keys represent stable catalog records, not confirmed external bindings.
"""
from contextlib import contextmanager
import sqlite3
import uuid

SCHEMA_VERSION = 8

@contextmanager
def transaction(db):
    if db.in_transaction:
        raise RuntimeError("registry requires an independent transaction")
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise

def configure(db):
    if db.in_transaction:
        raise RuntimeError("cannot configure an active transaction")
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=5000")
    if db.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
        raise RuntimeError("foreign keys unavailable")

def _create_v1(db):
    db.execute("""CREATE TABLE projects (
        project_id TEXT PRIMARY KEY NOT NULL,
        display_name TEXT NOT NULL CHECK(length(display_name) BETWEEN 1 AND 200),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    db.execute("""CREATE TABLE catalog_records (
        namespace TEXT NOT NULL,
        source_key TEXT NOT NULL,
        project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE RESTRICT,
        PRIMARY KEY(namespace,source_key)
    )""")

def _create_v2(db):
    db.execute("""CREATE TABLE confirmed_bindings (
        kind TEXT NOT NULL CHECK(kind IN ('repository','chat_project','chat_conversation','checkout')),
        authority TEXT NOT NULL,
        external_id TEXT NOT NULL,
        project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE RESTRICT,
        evidence_ref TEXT NOT NULL,
        PRIMARY KEY(kind,authority,external_id)
    )""")
    db.execute("""CREATE TABLE binding_history (
        event_id INTEGER PRIMARY KEY,
        project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE RESTRICT,
        action TEXT NOT NULL CHECK(action IN ('confirm','rename')),
        kind TEXT, authority TEXT, external_id TEXT,
        old_name TEXT, new_name TEXT,
        evidence_ref TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")

def _create_v3(db):
    db.execute("""CREATE TABLE plan_revisions (
        project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE RESTRICT,
        digest TEXT NOT NULL,
        parent_digest TEXT,
        document TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(project_id,digest),
        FOREIGN KEY(project_id,parent_digest) REFERENCES plan_revisions(project_id,digest)
    )""")
    db.execute("""CREATE TABLE plan_approvals (
        project_id TEXT NOT NULL,
        digest TEXT NOT NULL,
        approval_ref TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(project_id,digest),
        FOREIGN KEY(project_id,digest) REFERENCES plan_revisions(project_id,digest)
    )""")
    db.execute("""CREATE TABLE active_plans (
        project_id TEXT PRIMARY KEY NOT NULL,
        digest TEXT NOT NULL,
        FOREIGN KEY(project_id,digest) REFERENCES plan_approvals(project_id,digest)
    )""")
    for table in ("plan_revisions","plan_approvals"):
        for verb in ("UPDATE","DELETE"):
            db.execute(f"""CREATE TRIGGER immutable_{table}_{verb.lower()}
                BEFORE {verb} ON {table} BEGIN SELECT RAISE(ABORT,'immutable plan record'); END""")

def _create_v4(db):
    db.execute("""CREATE TABLE effect_grants (
        grant_id TEXT PRIMARY KEY NOT NULL,
        project_id TEXT NOT NULL,
        plan_digest TEXT NOT NULL,
        scope_digest TEXT NOT NULL,
        approval_digest TEXT NOT NULL,
        issued REAL NOT NULL,
        expires REAL NOT NULL CHECK(expires>issued),
        state TEXT NOT NULL CHECK(state IN ('active','consumed','revoked')),
        FOREIGN KEY(project_id,plan_digest) REFERENCES plan_approvals(project_id,digest)
    )""")
    db.execute("""CREATE TABLE admission_events (
        event_id INTEGER PRIMARY KEY,
        grant_id TEXT,
        decision TEXT NOT NULL CHECK(decision IN ('allow','deny','revoke','issue')),
        reason TEXT NOT NULL,
        recorded_at REAL NOT NULL
    )""")

def _create_v5(db):
    db.execute("""CREATE TABLE scheduler_pauses (
        project_id TEXT PRIMARY KEY REFERENCES projects(project_id) ON DELETE RESTRICT
    )""")
    db.execute("""CREATE TABLE scheduler_runs (
        run_id TEXT PRIMARY KEY NOT NULL,
        project_id TEXT NOT NULL,
        plan_digest TEXT NOT NULL,
        task_id TEXT NOT NULL,
        device_id TEXT NOT NULL,
        checkout_id TEXT NOT NULL,
        repository_id TEXT NOT NULL,
        branch TEXT NOT NULL,
        generation INTEGER NOT NULL CHECK(generation>0),
        lease_until REAL NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('claimed','completed')),
        evidence_digest TEXT,
        FOREIGN KEY(project_id,plan_digest) REFERENCES plan_approvals(project_id,digest),
        UNIQUE(project_id,plan_digest,task_id)
    )""")
    db.execute("CREATE UNIQUE INDEX scheduler_project_claim ON scheduler_runs(project_id) WHERE state='claimed'")
    db.execute("CREATE UNIQUE INDEX scheduler_checkout_claim ON scheduler_runs(device_id,checkout_id) WHERE state='claimed'")
    db.execute("CREATE UNIQUE INDEX scheduler_branch_claim ON scheduler_runs(repository_id,branch) WHERE state='claimed'")
    db.execute("""CREATE TABLE scheduler_intents (
        run_id TEXT PRIMARY KEY REFERENCES scheduler_runs(run_id),
        grant_id TEXT NOT NULL UNIQUE REFERENCES effect_grants(grant_id),
        scope_digest TEXT NOT NULL,
        operation_key TEXT NOT NULL UNIQUE,
        state TEXT NOT NULL CHECK(state IN ('prepared','reconciled'))
    )""")
    db.execute("""CREATE TABLE scheduler_requests (
        request_id TEXT PRIMARY KEY NOT NULL,
        binding_digest TEXT NOT NULL,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        run_id TEXT REFERENCES scheduler_runs(run_id),
        disposition TEXT NOT NULL,
        created_at REAL NOT NULL
    )""")

def _create_v6(db):
    db.execute("ALTER TABLE scheduler_intents ADD COLUMN action TEXT NOT NULL DEFAULT 'legacy_unknown'")
    db.execute("""CREATE TABLE push_effects (
        run_id TEXT PRIMARY KEY REFERENCES scheduler_runs(run_id),
        expected_base TEXT NOT NULL,
        desired_sha TEXT NOT NULL,
        worker_digest TEXT NOT NULL,
        heartbeat_at REAL NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('prepared','started','reconciled')),
        started_at REAL,
        observed_sha TEXT,
        receipt_digest TEXT
    )""")

def _create_v7(db):
    db.execute("""CREATE TABLE browser_handoffs (
        request_id TEXT PRIMARY KEY NOT NULL,
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        account_scope TEXT NOT NULL,
        folder_id TEXT NOT NULL,
        conversation_id TEXT,
        expected_url TEXT NOT NULL,
        origin TEXT NOT NULL,
        issued REAL NOT NULL,
        expires REAL NOT NULL CHECK(expires>issued),
        state TEXT NOT NULL CHECK(state IN ('pending','verified','rejected','expired')),
        reason TEXT
    )""")

def _create_v8(db):
    db.execute("""CREATE TABLE verified_results (
        run_id TEXT PRIMARY KEY REFERENCES scheduler_runs(run_id),
        manifest_digest TEXT NOT NULL,
        tested_sha TEXT NOT NULL,
        verified_at REAL NOT NULL
    )""")

def migrate(db):
    """Migrate v0–v7 to v8 atomically; caller owns private DB and access."""
    configure(db)
    with transaction(db):
        version = db.execute("PRAGMA user_version").fetchone()[0]
        tables = {r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        expected = {0:set(),1:{"projects","catalog_records"},
                    2:{"projects","catalog_records","confirmed_bindings","binding_history"},
                    3:{"projects","catalog_records","confirmed_bindings","binding_history","plan_revisions","plan_approvals","active_plans"},
                    4:{"projects","catalog_records","confirmed_bindings","binding_history","plan_revisions","plan_approvals","active_plans","effect_grants","admission_events"},
                    5:{"projects","catalog_records","confirmed_bindings","binding_history","plan_revisions","plan_approvals","active_plans","effect_grants","admission_events","scheduler_pauses","scheduler_runs","scheduler_intents","scheduler_requests"},
                    6:{"projects","catalog_records","confirmed_bindings","binding_history","plan_revisions","plan_approvals","active_plans","effect_grants","admission_events","scheduler_pauses","scheduler_runs","scheduler_intents","scheduler_requests","push_effects"},
                    7:{"projects","catalog_records","confirmed_bindings","binding_history","plan_revisions","plan_approvals","active_plans","effect_grants","admission_events","scheduler_pauses","scheduler_runs","scheduler_intents","scheduler_requests","push_effects","browser_handoffs"},
                    8:{"projects","catalog_records","confirmed_bindings","binding_history","plan_revisions","plan_approvals","active_plans","effect_grants","admission_events","scheduler_pauses","scheduler_runs","scheduler_intents","scheduler_requests","push_effects","browser_handoffs","verified_results"}}
        if version not in expected:
            raise RuntimeError("unsupported registry schema version")
        if tables != expected[version]:
            raise RuntimeError("unexpected registry schema")
        if version == 0:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' LIMIT 1").fetchone():
                raise RuntimeError("refusing to migrate an unrecognized database")
            _create_v1(db)
        if version < 2:
            _create_v2(db)
            db.execute("PRAGMA user_version=2")
        if version < 3:
            _create_v3(db)
            db.execute("PRAGMA user_version=3")
        if version < 4:
            _create_v4(db)
            db.execute("PRAGMA user_version=4")
        if version < 5:
            _create_v5(db)
            db.execute("PRAGMA user_version=5")
        if version < 6:
            _create_v6(db)
            db.execute("PRAGMA user_version=6")
        if version < 7:
            _create_v7(db)
            db.execute("PRAGMA user_version=7")
        if version < 8:
            _create_v8(db)
            db.execute("PRAGMA user_version=8")
    return SCHEMA_VERSION

def _text(value, limit):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or any(ord(c)<32 or ord(c)==127 for c in value):
        raise ValueError("invalid catalog field")
    return value

def import_catalog(db, namespace, records):
    """Import explicitly keyed records. Re-import does not rename local projects.

    A record is {"source_key": stable_string, "display_name": string}.
    An input from another namespace is not automatically merged or bound.
    """
    ns=_text(namespace,128)
    if not isinstance(records,list) or len(records)>10000:
        raise ValueError("invalid catalog")
    seen=set()
    clean=[]
    for rec in records:
        if not isinstance(rec,dict) or set(rec)!={"source_key","display_name"}:
            raise ValueError("invalid record")
        key=_text(rec["source_key"],512)
        name=_text(rec["display_name"],200)
        if key in seen:
            raise ValueError("duplicate source key")
        seen.add(key)
        clean.append((key,name))
    if db.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
        raise RuntimeError("migrate registry before importing")
    configure(db)
    output={}
    with transaction(db):
        for key,name in clean:
            existing=db.execute(
                "SELECT project_id FROM catalog_records WHERE namespace=? AND source_key=?",
                (ns,key)).fetchone()
            if existing:
                project_id=existing[0]
            else:
                project_id=str(uuid.uuid4())
                db.execute("INSERT INTO projects(project_id,display_name) VALUES (?,?)",(project_id,name))
                db.execute("INSERT INTO catalog_records(namespace,source_key,project_id) VALUES (?,?,?)",(ns,key,project_id))
            output[key]=project_id
    return output
