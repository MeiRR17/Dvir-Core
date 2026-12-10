"""A07: validate browser discovery, explicit binding and navigation receipts.

No browser control, network calls, chat creation or model dispatch. The trusted
controller supplies account/extension identity from an authenticated adapter
and owner approval provenance. A catalog is discovery, not authorization.
D05/D11 commission native messaging and observed navigation in Chrome.
"""
from dataclasses import dataclass
import json
import re
import registry
import bindings
import broker

CATALOG_MAX_AGE=120
OBS_MAX_AGE=15
MAX_CATALOG_BYTES=256*1024
URL=re.compile(r"https://chatgpt\.com/g/(g-p-[A-Za-z0-9-]{8,120})(?:/(project|c/([A-Za-z0-9-]{1,120})))?/?\Z")
ORIGIN=re.compile(r"chrome-extension://[a-p]{32}/\Z")

def destination(url):
    """Accept only explicit project URLs. Unscoped /c/ is not proof of a folder."""
    if not isinstance(url,str) or len(url)>2048:raise ValueError("invalid destination")
    m=URL.fullmatch(url)
    if not m:raise ValueError("unverified project destination")
    folder,chat=m[1],m[3]
    return folder,chat,"https://chatgpt.com/g/"+folder+("/c/"+chat if chat else "/project")

def _origin(value):
    if not isinstance(value,str) or not ORIGIN.fullmatch(value):raise ValueError("invalid extension origin")
    return value

@dataclass(frozen=True)
class Catalog:
    origin:str
    account_scope:str
    observed_at:float
    folders:frozenset

@dataclass(frozen=True)
class Observation:
    origin:str
    account_scope:str
    url:str
    observed_at:float

def parse_catalog(raw,*,origin,account_scope,now):
    """Parse legacy native host v1 payload; origin/account are trusted transport metadata.

    The legacy host file itself cannot establish either account or origin.
    Do not promote it to authenticated evidence merely by reading it.
    """
    _origin(origin);registry._text(account_scope,200);broker._time(now)
    if not isinstance(raw,bytes) or len(raw)>MAX_CATALOG_BYTES:raise ValueError("invalid catalog size")
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:raise ValueError("duplicate JSON key")
            d[k]=v
        return d
    doc=json.loads(raw,object_pairs_hook=unique)
    if not isinstance(doc,dict) or type(doc.get("version")) is not int or doc["version"]!=1:raise ValueError("unsupported catalog")
    ts=broker._time(doc.get("observedAt"))
    if not 0<=now-ts<=CATALOG_MAX_AGE:raise ValueError("stale catalog")
    rows=doc.get("projects")
    if not isinstance(rows,list) or len(rows)>250:raise ValueError("invalid catalog rows")
    seen=set()
    for row in rows:
        if not isinstance(row,dict):raise ValueError("invalid catalog row")
        folder,chat,url=destination(row.get("url"))
        if chat or row.get("url")!=url or row.get("id")!=folder or folder in seen:
            raise ValueError("catalog identity mismatch")
        count=row.get("openTabs")
        if type(count) is not int or not 1<=count<=10000:raise ValueError("invalid tab count")
        seen.add(folder)
    return Catalog(origin,account_scope,ts,frozenset(seen))

def _fresh_catalog(catalog,origin,account,folder,now):
    return (isinstance(catalog,Catalog) and catalog.origin==origin and catalog.account_scope==account
            and 0<=now-catalog.observed_at<=CATALOG_MAX_AGE and folder in catalog.folders)

def _observation(obs,origin,account,now):
    if not isinstance(obs,Observation) or obs.origin!=origin or obs.account_scope!=account:
        raise ValueError("origin or account mismatch")
    broker._time(obs.observed_at)
    if not 0<=now-obs.observed_at<=OBS_MAX_AGE:raise ValueError("stale observation")
    return destination(obs.url)

def _bound(db,kind,account,ident,project):
    row=db.execute("SELECT project_id FROM confirmed_bindings WHERE kind=? AND authority=? AND external_id=?",
                   (kind,account,ident)).fetchone()
    return bool(row and row[0]==project)

def confirm_manual_conversation(db,project_id,*,origin,account_scope,observation,catalog,owner_evidence_ref,now):
    """Explicit owner-side bind only; no title matching or automatic account trust."""
    bindings._project(project_id);_origin(origin);registry._text(account_scope,200);broker._time(now)
    evidence=registry._text(owner_evidence_ref,512)
    folder,chat,_=_observation(observation,origin,account_scope,now)
    if not chat or not _fresh_catalog(catalog,origin,account_scope,folder,now):raise ValueError("missing fresh project conversation evidence")
    broker._ready(db)
    with registry.transaction(db):
        if not _bound(db,"chat_project",account_scope,folder,project_id):raise ValueError("unconfirmed project folder")
        row=db.execute("SELECT project_id FROM confirmed_bindings WHERE kind='chat_conversation' AND authority=? AND external_id=?",(account_scope,chat)).fetchone()
        if row:
            if row[0]!=project_id:raise bindings.BindingConflict("conversation already bound")
            return False
        db.execute("INSERT INTO confirmed_bindings VALUES ('chat_conversation',?,?,?,?)",(account_scope,chat,project_id,evidence))
        db.execute("INSERT INTO binding_history(project_id,action,kind,authority,external_id,evidence_ref) VALUES (?,'confirm','chat_conversation',?,?,?)",(project_id,account_scope,chat,evidence))
        return True

def prepare(db,request_id,project_id,*,origin,account_scope,url,catalog,now,ttl=60):
    """Record navigation expectation only. Does not authorize or initiate navigation."""
    bindings._project(request_id);bindings._project(project_id);_origin(origin)
    registry._text(account_scope,200);broker._time(now)
    if type(ttl) is not int or not 1<=ttl<=120:raise ValueError("invalid handoff ttl")
    folder,chat,expected=destination(url)
    broker._ready(db)
    with registry.transaction(db):
        old=db.execute("SELECT project_id,account_scope,expected_url,origin,state FROM browser_handoffs WHERE request_id=?",(request_id,)).fetchone()
        if old:
            if old[:4]!=(project_id,account_scope,expected,origin):raise ValueError("request identity conflict")
            return {"status":old[4],"replay":True,"navigation_dispatched":False}
        if not _fresh_catalog(catalog,origin,account_scope,folder,now):raise ValueError("catalog unavailable")
        if not _bound(db,"chat_project",account_scope,folder,project_id):raise ValueError("unconfirmed folder")
        if chat and not _bound(db,"chat_conversation",account_scope,chat,project_id):raise ValueError("unconfirmed conversation")
        db.execute("INSERT INTO browser_handoffs VALUES (?,?,?,?,?,?,?,?,?,'pending',NULL)",
                   (request_id,project_id,account_scope,folder,chat,expected,origin,now,now+ttl))
        return {"status":"pending","replay":False,"navigation_dispatched":False}

def verify(db,request_id,*,observation,catalog,now):
    """Terminal exact navigation receipt; never a running agent or execution grant."""
    bindings._project(request_id);broker._time(now);broker._ready(db)
    with registry.transaction(db):
        row=db.execute("SELECT project_id,account_scope,folder_id,conversation_id,expected_url,origin,issued,expires,state,reason FROM browser_handoffs WHERE request_id=?",(request_id,)).fetchone()
        if not row:raise ValueError("unknown handoff")
        project,account,folder,chat,expected,origin,issued,expires,state,reason=row
        def result(s,r,replay=False):return {"status":s,"reason":r,"replay":replay,"agent_running":False,"execution_authorized":False}
        if state!="pending":return result(state,reason,True)
        if now<issued or now>=expires:state,reason="expired","REQUEST_NOT_CURRENT"
        elif not _fresh_catalog(catalog,origin,account,folder,now):state,reason="rejected","CATALOG_UNVERIFIED"
        else:
            try:
                _,_,actual=_observation(observation,origin,account,now)
                if observation.observed_at<issued:raise ValueError("pre-request observation")
            except ValueError:
                state,reason="rejected","OBSERVATION_UNVERIFIED"
            else:
                if actual!=expected:state,reason="rejected","DESTINATION_MISMATCH"
                elif not _bound(db,"chat_project",account,folder,project) or (chat and not _bound(db,"chat_conversation",account,chat,project)):
                    state,reason="rejected","BINDING_UNVERIFIED"
                else:state,reason="verified","EXACT_DESTINATION"
        db.execute("UPDATE browser_handoffs SET state=?,reason=? WHERE request_id=?",(state,reason,request_id))
        return result(state,reason)

def adapter_status(*,authenticated,connected,observed_at,now):
    """Connection observation only. It cannot establish active model execution."""
    broker._time(now)
    if connected is not True:status="disconnected"
    elif authenticated is not True:status="unverified"
    else:
        try:fresh=0<=now-broker._time(observed_at)<=30
        except ValueError:fresh=False
        status="available" if fresh else "stale"
    return {"status":status,"agent_running":False,"execution_authorized":False}
