"""A02: exact, explicitly confirmed project identity bindings.

Trusted controller must validate source identity and obtain authorization before
calling confirm. A nonempty receipt reference is not itself authorization.
No remote discovery, name matching, or external effects.
"""
import registry
import uuid

KINDS=frozenset(("repository","chat_project","chat_conversation","checkout"))

class BindingConflict(ValueError):
    pass

def _key(kind,authority,external_id):
    if kind not in KINDS:
        raise ValueError("unsupported identity kind")
    return kind,registry._text(authority,200),registry._text(external_id,512)

def _project(value):
    if not isinstance(value,str) or str(uuid.UUID(value))!=value:
        raise ValueError("invalid project identity")
    return value

def _ready(db):
    registry.configure(db)
    if db.execute("PRAGMA user_version").fetchone()[0]!=registry.SCHEMA_VERSION:
        raise RuntimeError("migrate registry first")

def resolve(db,kind,authority,external_id):
    key=_key(kind,authority,external_id)
    _ready(db)
    row=db.execute("SELECT project_id FROM confirmed_bindings WHERE kind=? AND authority=? AND external_id=?",key).fetchone()
    return row[0] if row else None

def confirm(db,project_id,kind,authority,external_id,*,evidence_ref):
    project_id=_project(project_id)
    key=_key(kind,authority,external_id)
    evidence_ref=registry._text(evidence_ref,512)
    _ready(db)
    with registry.transaction(db):
        if not db.execute("SELECT 1 FROM projects WHERE project_id=?",(project_id,)).fetchone():
            raise ValueError("unknown project")
        existing=db.execute("SELECT project_id FROM confirmed_bindings WHERE kind=? AND authority=? AND external_id=?",key).fetchone()
        if existing:
            if existing[0]!=project_id:
                raise BindingConflict("external identity already confirmed for another project")
            return False
        db.execute("INSERT INTO confirmed_bindings(kind,authority,external_id,project_id,evidence_ref) VALUES (?,?,?,?,?)",(*key,project_id,evidence_ref))
        db.execute("INSERT INTO binding_history(project_id,action,kind,authority,external_id,evidence_ref) VALUES (?,'confirm',?,?,?,?)",(project_id,*key,evidence_ref))
        return True

def rename(db,project_id,new_name,*,evidence_ref):
    project_id=_project(project_id)
    name=registry._text(new_name,200)
    evidence_ref=registry._text(evidence_ref,512)
    _ready(db)
    with registry.transaction(db):
        row=db.execute("SELECT display_name FROM projects WHERE project_id=?",(project_id,)).fetchone()
        if not row:raise ValueError("unknown project")
        if row[0]==name:return False
        db.execute("UPDATE projects SET display_name=? WHERE project_id=?",(name,project_id))
        db.execute("INSERT INTO binding_history(project_id,action,old_name,new_name,evidence_ref) VALUES (?,'rename',?,?,?)",(project_id,row[0],name,evidence_ref))
        return True
