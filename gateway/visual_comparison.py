"""Generate an offline side-by-side HTML comparison from two exact CI screenshot archives."""
import argparse
import base64
import hashlib
import html
import json
import os
import pathlib
import tempfile
import zipfile
from screenshot_bundle import inspect, MAX_IMAGE
from visual_history import compare

MAX_HTML=64*1024*1024
LABELS={"dashboard-synthetic.png":"האפליקציה המלאה","workspace-overview-synthetic.png":"מרכז ניהול",
        "workspace-evidence-synthetic.png":"ראיות","workspace-mobile-synthetic.png":"מובייל",
        "workspace-quality-synthetic.png":"איכות","workspace-continuity-synthetic.png":"המשכיות",
        "workspace-delivery-synthetic.png":"מסירות","workspace-diagnostics-synthetic.png":"אבחון"}
STATES={"newly_captured":"תיעוד חדש","not_captured_in_newer":"לא צולם בגרסה החדשה",
        "identical_bytes":"קובץ זהה","dimensions_and_bytes_changed":"מידות ותוכן השתנו","bytes_changed":"תוכן הקובץ השתנה"}
ORDER=list(LABELS)
STYLE="""html{color-scheme:light}body{margin:0;background:#f3f5f8;color:#172333;font:15px system-ui}
main{max-width:1600px;margin:auto;padding:24px}header,section{background:white;border:1px solid #dce1e8;border-radius:12px;padding:16px;margin-bottom:16px}
h1,h2,p{margin:0 0 12px}small{color:#566579}code{overflow-wrap:anywhere;direction:ltr;display:inline-block;font-size:12px}
nav{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0}a{color:#244d82}nav a{border:1px solid #dce1e8;padding:8px;border-radius:6px;background:white}
.pair{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px}figure{margin:0;border:1px solid #dce1e8;border-radius:8px;overflow:hidden;min-width:0}
figcaption{padding:10px;background:#f3f5f8}img{display:block;width:100%;height:auto}summary{cursor:pointer;font-weight:600;padding:12px}
.missing{padding:24px;color:#566579}section{scroll-margin-top:12px}@media(max-width:720px){main{padding:12px}.pair{grid-template-columns:1fr}}"""
def esc(value):return html.escape(str(value),quote=True)

def verified_images(path,report):
    """Recheck exact bytes on the same open file used to read the images."""
    images={}
    with pathlib.Path(path).open("rb") as stream:
        digest=hashlib.sha256()
        size=0
        while block:=stream.read(65536):
            size+=len(block)
            if size>32*1024*1024:raise ValueError("Archive limit")
            digest.update(block)
        if digest.hexdigest()!=report["archive_sha256"]:raise ValueError("Archive changed")
        stream.seek(0)
        with zipfile.ZipFile(stream) as z:
            for entry in report["images"]:
                name=entry["filename"]
                if name not in LABELS or z.getinfo(name).file_size>MAX_IMAGE:
                    raise ValueError("Unsafe image")
                data=z.read(name)
                if hashlib.sha256(data).hexdigest()!=entry["sha256"]:raise ValueError("Image changed")
                images[name]=data
    return images

def build(older_path,newer_path,older,newer):
    report=compare(older,newer)
    if not report["both_expected_archive_digests_matched"]:raise ValueError("Both external archive digests required")
    left,right=verified_images(older_path,older),verified_images(newer_path,newer)
    chunks=['<!doctype html><html lang="he" dir="rtl"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
        '<title>Dvir Workflow — Visual Comparison</title><style>',STYLE,'</style><main><header>',
        '<h1>השוואת גרסאות — Dvir Workflow</h1><p>צילומי CI סינתטיים בלבד. שינוי בקובץ אינו הוכחה לשיפור או להרעה.</p>',
        '<div class="pair">']
    for label,side in (("גרסה קודמת",report["older"]),("גרסה חדשה",report["newer"])):
        chunks.extend(['<div><strong>',label,' · הרצה ',esc(side["run_id"]),'</strong><p><code>',
                       esc(side["commit"]),'</code></p><small>SHA-256: <code>',esc(side["archive_sha256"]),'</code></small></div>'])
    chunks.extend(['</div></header><nav aria-label="אזורי עבודה">'])
    rows={r["filename"]:r for r in report["captures"]}
    for i,name in enumerate(ORDER):
        if name in rows:chunks.extend(['<a href="#view-',str(i),'">',LABELS[name],'</a>'])
    chunks.append('</nav>')
    total=sum(len(part) for part in chunks)
    for i,name in enumerate(ORDER):
        if name not in rows:continue
        row=rows[name]
        section=['<section id="view-',str(i),'"><h2>',LABELS[name],'</h2><p>',STATES[row["state"]],
                 '</p><details', ' open' if name=="workspace-overview-synthetic.png" else '', '><summary>הצג השוואה</summary><div class="pair">']
        for label,images,dimensions in (("קודם",left,row["older_dimensions"]),("חדש",right,row["newer_dimensions"])):
            section.extend(['<figure><figcaption>',label])
            if dimensions:section.extend([' · ',str(dimensions[0]),' × ',str(dimensions[1]),' px'])
            section.append('</figcaption>')
            if name in images:
                encoded=base64.b64encode(images[name]).decode("ascii")
                section.extend(['<img loading="lazy" alt="',esc(LABELS[name]+" — "+label),'" src="data:image/png;base64,',encoded,'">'])
            else:section.append('<p class="missing">אין צילום בארכיון זה.</p>')
            section.append('</figure>')
        section.append('</div></details></section>')
        total+=sum(len(part.encode("utf-8")) for part in section)
        if total>MAX_HTML:raise ValueError("HTML output limit")
        chunks.extend(section)
    chunks.append('<footer><small>אימות חתימות ומידות בלבד; אין השוואת פיקסלים, אימות איכות או אישור התקנה במאק.</small></footer></main></html>')
    result="".join(chunks).encode("utf-8")
    if len(result)>MAX_HTML:raise ValueError("HTML output limit")
    return result

def save(output,data):
    output=pathlib.Path(output)
    fd,temp=tempfile.mkstemp(prefix=".visual-",dir=output.parent)
    try:
        with os.fdopen(fd,"wb") as stream:stream.write(data)
        os.link(temp,output)
    finally:pathlib.Path(temp).unlink(missing_ok=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for side in ("older","newer"):
        for suffix in ("","-commit","-run","-sha256"):parser.add_argument("--"+side+suffix,required=True)
    parser.add_argument("--output",required=True)
    args=parser.parse_args()
    try:
        reports=[inspect(getattr(args,side),getattr(args,side+"_commit"),getattr(args,side+"_run"),getattr(args,side+"_sha256")) for side in ("older","newer")]
        data=build(args.older,args.newer,*reports)
        save(args.output,data)
        print(json.dumps({"state":"offline_comparison_created","bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),"production_ready":False}))
        return 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError,zipfile.BadZipFile):
        print(json.dumps({"state":"rejected"}));return 1

if __name__=="__main__":raise SystemExit(main())
