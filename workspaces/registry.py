"""Workspaces A01: transactional project registry foundation.

This module is not an enrolled device or execution broker. The caller owns the
database connection, private directory permissions and authorization. Import
source keys represent stable catalog records, not confirmed external bindings.
"""
from contextlib import contextmanager
import sqlite3
import uuid

SCHEMA_VERSION = 1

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

def migrate(db):
    """Upgrade a dedicated empty registry, atomically. Reject unknown schemas."""
    configure(db)
    with transaction(db):
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == SCHEMA_VERSION:
            expected = {"projects", "catalog_records"}
            tables = {r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            if tables != expected:
                raise RuntimeError("unexpected registry schema")
            return version
        if version != 0:
            raise RuntimeError("unsupported registry schema version")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' LIMIT 1").fetchone():
            raise RuntimeError("refusing to migrate an unrecognized database")
        _create_v1(db)
        db.execute("PRAGMA user_version=1")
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
