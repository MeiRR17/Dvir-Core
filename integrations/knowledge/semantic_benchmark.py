"""Small manually labeled Hebrew synthetic retrieval benchmark; no personal data."""
import json,math,tempfile,time,os
from pathlib import Path
import semantic as s
from engine import vector
from qdrant_client import models
DOCS=[
("weather","מחר צפויים ממטרים עזים ורוחות חזקות. מומלץ לקחת מטרייה."),
("health","פעילות גופנית קבועה משפרת סיבולת לב ריאה ותורמת לבריאות."),
("study","תלמידים מתרגלים שאלות ומסכמים חומר לקראת הבחינה באוניברסיטה."),
("storage","דיסק מלא מצריך זיהוי קבצים גדולים וגיבוי לפני מחיקה."),
("music","הזמר מקליט שירה באולפן ומתקן את גובה הצלילים בעזרת תוכנה."),
("transport","רכבת נוסעים מחברת בין תחנות מרכזיות ומאפשרת נסיעה ללא מכונית."),
("security","אימות דו שלבי וסיסמאות ייחודיות מגנים על חשבונות מפני פריצה."),
("cooking","להכנת לחם מערבבים קמח מים ושמרים וממתינים לתפיחת הבצק."),
("finance","חיסכון חודשי והשוואת הוצאות מסייעים בניהול תקציב משק הבית."),
("reading","ספרייה ציבורית משאילה ספרים ומציעה מקומות שקטים לקריאה.")
]
QUERIES=[
("weather","האם כדאי להצטייד במשהו נגד גשם?"),
("health","איך לשפר כושר וסיבולת באמצעות אימונים?"),
("study","כיצד להתכונן למבחן אקדמי?"),
("storage","איך לפנות מקום במחשב בלי לאבד מידע?"),
("music","איך לשפר דיוק באינטונציה של הקול בהקלטה?"),
("transport","דרך להגיע לעיר אחרת בתחבורה מסילתית"),
("security","איך למנוע גניבת גישה למשתמש שלי?"),
("cooking","איך אופים כיכר בבית?"),
("finance","איך לצמצם עלויות ולשמור כסף כל חודש?"),
("reading","איפה אפשר לקבל חומר קריאה בחינם ולהחזיר אותו?")
]
def scores(rankings):
    ranks=[r.index(target)+1 if target in r else None for (target,_),r in zip(QUERIES,rankings)]
    return {"queries":len(ranks),"recall_at_1":sum(x==1 for x in ranks)/len(ranks),"recall_at_3":sum(x is not None and x<=3 for x in ranks)/len(ranks),"mrr":round(sum(1/x for x in ranks if x)/len(ranks),4)}
def main():
    digest=s.installed_digest()
    vectors,metrics=s.embed([t for _,t in DOCS]+[q for _,q in QUERIES],digest)
    n=len(DOCS);lex=[vector(t) for _,t in DOCS]
    baseline=[];semantic=[]
    with tempfile.TemporaryDirectory(prefix="dvir-semantic-") as tmp:
        c=s.open_index(Path(tmp)/"index",digest)
        try:
            c.upsert(s.collection(digest),[models.PointStruct(id=i,vector=vectors[i],payload={"label":label}) for i,(label,_) in enumerate(DOCS)])
            for i,(_,query) in enumerate(QUERIES):
                q=vector(query); ranked=sorted([(sum(a*b for a,b in zip(q,v)),label) for v,(label,_) in zip(lex,DOCS)],reverse=True)
                baseline.append([label for score,label in ranked if score>0])
                semantic.append([p.payload["label"] for p in c.query_points(s.collection(digest),query=vectors[n+i],limit=n).points])
        finally:c.close()
    data={"at":time.time(),"status":"verified","model":s.MODEL,"model_digest":digest,"dimension":s.DIM,
          "corpus_documents":n,"benchmark":"Small manually labeled synthetic Hebrew paraphrase retrieval",
          "lexical":scores(baseline),"semantic":scores(semantic),"metrics":metrics,
          "loaded_models_after":len(s.request("/api/ps")["models"]),"production_documents_ingested":0}
    root=s.ROOT.parent/"maintenance";root.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".semantic-benchmark-",dir=root)
    with os.fdopen(fd,"w") as f:json.dump(data,f)
    os.replace(tmp,root/"semantic-benchmark.json")
    print(json.dumps(data))
if __name__=="__main__":main()
