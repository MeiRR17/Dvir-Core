"""Real local retrieval and SQLite restore from synthetic exported-format data."""
import json,sys,tempfile,time,sqlite3,hashlib
from pathlib import Path
from release import REPO,STATE,write
sys.path.insert(0,str(REPO/"dashboard"))
import knowledge_actions as k
def main():
    with tempfile.TemporaryDirectory(prefix="dvir-research-",dir="/private/tmp") as d:
        root=Path(d)/"corpus"
        zot=json.dumps([{"id":"synthetic","type":"article-journal","title":"אחזור סמנטי במסמכי מחקר","author":[{"family":"Fixture","given":"Test"}],"issued":{"date-parts":[[2026]]},"abstract":"שימוש בווקטורים לשיפור חיפוש מידע לפי משמעות"}],ensure_ascii=False).encode()
        note="- הערות על גיבוי מקומי ושחזור מידע לאחר תקלה. [[אחסון]]".encode()
        for args in (("index","library.json",zot,False,"zotero-csl"),("index","page.md",note,False,"logseq-page")):
            assert k.perform(args,root)["ok"]
            assert k.perform(args,root)["duplicate"]
        a=k.perform(("search","חיפוש לפי משמעות"),root)["results"]
        assert a[0]["method"]=="zotero-csl:1"
        b=k.perform(("search","התאוששות לאחר אובדן נתונים"),root)["results"]
        assert b[0]["method"]=="logseq-page"
        # SQLite backup API; restore to a new private directory; never overwrite original.
        restored=Path(d)/"restored";k.safe_root(restored)
        src=k.connection(root);dst=k.connection(restored)
        try:src.backup(dst)
        finally:src.close();dst.close()
        c=k.connection(restored)
        try:
            assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            assert k.stats(c)=={"documents":2,"chunks":2}
        finally:c.close()
        x=k.perform(("search","חיפוש לפי משמעות"),restored)["results"]
        assert x==a
        evidence={"at":time.time(),"status":"verified","formats":["Zotero CSL JSON","Logseq Markdown"],"synthetic_documents":2,"dedup_verified":True,"semantic_top1_verified":2,"restored_query_identical":True,"private_libraries_read":False,"native_app_export_tested":False,"backup_destination":"temporary local fixture"}
    write(STATE,"research-import-evidence.json",json.dumps(evidence).encode());print(json.dumps(evidence))
if __name__=="__main__":main()
