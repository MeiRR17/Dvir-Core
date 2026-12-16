"""Trusted local owner-side Grant controller over existing Workspaces broker.

No new grant or resource database. The broker row is authoritative; the exact
envelope is routing metadata supplied by a trusted controller, not a job.
This module does not enroll devices, authenticate remote callers, provision
billing attestations, or commission native execution. Keep broker database
outside the synthetic engine's writable scope.
"""
from dataclasses import replace
import json
import os
from pathlib import Path
import sqlite3
import stat
import time
import uuid
import broker

def _private_db(path):
    p=Path(path)
    if not p.is_absolute() or p.resolve(strict=True)!=p:
        raise PermissionError("canonical private controller database required")
    s=p.parent.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
        raise PermissionError("private controller directory required")
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        s=os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
            raise PermissionError("private controller database required")
    finally:os.close(fd)
    return p

def _uuid(value):
    return type(value) is str and str(uuid.UUID(value))==value

def envelope(scope,task,context,request):
    """Exact, one-attempt approval binds run/fence, device, session and turn."""
    keys={"project","worker","provider","scope","model","run_id","session_id","turn_id","device_id","fence"}
    if set(context)!=keys or set(request)!={"provider","model","scope","effort","previous_task","request_digest"}:
        raise ValueError("exact native envelope required")
    if set(task)!={"id","project","capability","data_class","extra_spend_usd"}:
        raise ValueError("exact resource task required")
    if (scope.action!="planner.consult" or scope.provider!="codex" or scope.effort!="high"
        or context["provider"]!="codex" or request["provider"]!="codex"
        or request["model"]!=scope.model or context["model"]!=scope.model
        or request["effort"]!=scope.effort or context["scope"] not in ("public","synthetic")
        or request["scope"]!=context["scope"] or context["project"]!=scope.project_id
        or context["device_id"]!=scope.device_id or task["project"]!=scope.project_id
        or task["data_class"]!=context["scope"] or task["capability"]!="coding"
        or type(task["extra_spend_usd"]) is not int or task["extra_spend_usd"]!=0
        or not all(_uuid(context[k]) for k in ("run_id","session_id","turn_id","device_id"))
        or task["id"]!="native-"+context["turn_id"]
        or not isinstance(context["fence"],str) or len(context["fence"])!=32
        or any(c not in "0123456789abcdef" for c in context["fence"])
        or not isinstance(request["request_digest"],str) or len(request["request_digest"])!=64
        or any(c not in "0123456789abcdef" for c in request["request_digest"])):
        raise PermissionError("native grant binding mismatch")
    if request["previous_task"] is not None and not _uuid(request["previous_task"]):
        raise PermissionError("previous task identity invalid")
    if not isinstance(context["worker"],str) or not context["worker"] or len(context["worker"])>128:
        raise PermissionError("worker identity invalid")
    return {"task":dict(task),"context":dict(context),"request":dict(request)}

def issue(db_path,scope,task,context,request,*,owner_approval_ref,enrolled_devices,ttl=60):
    """Only trusted authenticated owner composition may call this, never MCP.

    Owner approval provenance and enrollment are supplied by the existing
    trusted controller; a reference string alone is not authentication.
    Issuance creates a genuine existing broker grant, but does not authorize
    or create a process. A6 owns one-use launch/worker/provider claims.
    """
    args=envelope(scope,task,context,request)
    bound=replace(scope,args_digest=broker.arguments_digest(args))
    if bound.device_id not in enrolled_devices:
        raise PermissionError("device not enrolled")
    if type(ttl) is not int or not 1<=ttl<=60:
        raise ValueError("bounded native grant required")
    path=_private_db(db_path)
    db=sqlite3.connect(str(path),timeout=5)
    try:
        gid=broker.issue(db,bound,owner_approval_ref=owner_approval_ref,now=time.time(),ttl=ttl)
    finally:db.close()
    return gid,bound

class NativeGrantAuthority:
    """Re-open the same broker DB on every check, including in a fresh process.

    Inputs are reconstructed by the trusted controller from its private
    configuration. There is no CLI/MCP endpoint that accepts a job's DB path
    or grants. No callback can substitute for the persisted exact grant.
    """
    def __init__(self,db_path,grant_id,scope,task,context,request,*,enrolled_devices):
        self.path=_private_db(db_path)
        self.grant_id=grant_id
        self.scope=scope
        self.args=envelope(scope,task,context,request)
        self.devices=enrolled_devices # trusted live enrollment lookup callable
        if not _uuid(grant_id) or not callable(enrolled_devices):
            raise PermissionError("trusted grant and enrollment resolver required")
        if broker.arguments_digest(self.args)!=scope.args_digest:
            raise PermissionError("grant arguments mismatch")

    def __call__(self,operation,context):
        # Native settlement requires separate independent stop/terminal
        # authority. This execution Grant cannot release resources.
        expected=self.args["context"]
        if operation=="native_dispatch":
            expected={**expected,"request":self.args["request"]}
        elif operation!="agent_dispatch":
            return False
        if context!=expected:return False
        try:
            path=_private_db(self.path)
            if self.scope.device_id not in self.devices():return False
            db=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=5)
            try:
                db.execute("BEGIN")
                if db.execute("PRAGMA user_version").fetchone()[0]!=broker.registry.SCHEMA_VERSION:
                    return False
                row=db.execute("""SELECT project_id,plan_digest,scope_digest,issued,expires,state
                    FROM effect_grants WHERE grant_id=?""",(self.grant_id,)).fetchone()
                now=time.time()
                return bool(row and row[:3]==(self.scope.project_id,self.scope.plan_digest,self.scope.digest())
                    and row[5]=="active" and row[3]<=now<row[4]
                    and broker._target_reason(db,self.scope) is None)
            finally:db.close()
        except (OSError,ValueError,TypeError,KeyError,PermissionError,sqlite3.Error,RuntimeError):
            return False
