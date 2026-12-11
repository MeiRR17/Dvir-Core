"""Offline delivery viewer: escaped metadata, local resources, no network or imported code."""
import base64
import hashlib
import html
import re

SCRIPT = """
(()=>{
const search=document.getElementById("search"),plan=document.getElementById("plan-filter"),
state=document.getElementById("state-filter"),gallery=document.getElementById("gallery-only");
function filter(){
 let shown=0;
 const q=search.value.trim().toLowerCase();
 document.querySelectorAll("[data-evidence]").forEach(row=>{
 const visible=(!q||row.textContent.toLowerCase().includes(q))&&
 (!plan.value||row.dataset.plan===plan.value)&&(!state.value||row.dataset.state===state.value)&&
 (!gallery.checked||row.dataset.image==="yes");
 row.hidden=!visible;if(visible)shown++;
 });
 document.getElementById("visible-count").textContent=shown+" references shown";
}
[search,plan,state,gallery].forEach(el=>el.addEventListener("input",filter));
document.getElementById("reset").addEventListener("click",()=>{
 search.value="";plan.value="";state.value="";gallery.checked=false;filter();
});
document.querySelectorAll(".preview").forEach(img=>{
 const failed=()=>{img.hidden=true;img.parentElement.querySelector(".image-error").hidden=false;};
 img.addEventListener("error",failed);
 if(img.complete&&!img.naturalWidth)failed();
});
filter();
})();
"""
CSS = """
:root{color-scheme:light dark;font-family:system-ui,sans-serif;line-height:1.5}
body{max-width:1240px;margin:auto;padding:28px;background:Canvas;color:CanvasText}
header{border-bottom:1px solid #8491a1;padding-bottom:18px}h1{margin:4px 0;font-size:30px}
h2{font-size:20px;margin-top:30px}p{max-width:90ch}small,.muted{opacity:.76}
nav{display:flex;flex-wrap:wrap;gap:16px;margin:18px 0}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px}
.card,article{border:1px solid #8491a1;border-radius:10px;padding:14px;min-width:0}
.metric{font-size:26px;font-weight:650} .scroll{overflow:auto}
table{border-collapse:collapse;width:100%;font-size:14px}td,th{text-align:left;padding:10px;border-bottom:1px solid #8491a1;overflow-wrap:anywhere}
.controls{display:flex;flex-wrap:wrap;align-items:end;gap:12px;margin:15px 0}
.controls label{display:flex;flex-direction:column;gap:4px}.controls .check{flex-direction:row;align-items:center}
input,select,button{font:inherit;padding:7px;max-width:100%}code{overflow-wrap:anywhere}
.gallery{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,310px),1fr));gap:14px}
article h3{font-size:15px;margin:0 0 8px;overflow-wrap:anywhere}article p{margin:6px 0;overflow-wrap:anywhere}
.preview{display:block;width:100%;height:220px;object-fit:contain;background:#64748b22;border-radius:6px;margin:10px 0}
[hidden]{display:none!important}.warning{border-left:3px solid #b7791f;padding-left:12px}
@media(max-width:600px){body{padding:15px}.preview{height:170px}}
@media print{nav,.controls{display:none}.gallery{display:block}article{break-inside:avoid;margin:10px 0}}
"""

def render_viewer(manifest,index):
    def esc(value):
        return html.escape("Unknown" if value is None else str(value),quote=True)
    def cell(value):return "<td>"+esc(value)+"</td>"
    project=manifest["project"]
    overview=manifest["overview"]
    quality=manifest.get("quality") or {}
    counts=quality.get("counts") or {}
    metrics=[("Recorded steps",str(overview["done"])+"/"+str(overview["steps"])),
             ("Visible plans",overview["plans"]),("Verified file bytes",index["included_files"]),
             ("Observed blockers",counts.get("blocker")),("Evidence gaps",counts.get("gap"))]
    cards="".join('<div class="card"><small>'+esc(k)+'</small><div class="metric">'+esc(v)+'</div></div>' for k,v in metrics)
    plan_rows=[]
    options=['<option value="">All plans</option>']
    for p in manifest["plans"]:
        pid=p["plan_id"]
        options.append('<option value="'+esc(pid)+'">'+esc(pid)+'</option>')
        for s in p["steps"]:
            plan_rows.append("<tr>"+cell(pid)+cell(s["id"])+cell(s["status"])+cell("Remediation" if p["remediation"] else "Original")+"</tr>")
    findings="".join("<tr>"+cell(f["level"])+cell(f["code"])+cell(f["plan_id"])+cell(f["step_id"])+cell(f["count"])+"</tr>" for f in quality.get("findings",[]))
    entries={(e["run_id"],e["evidence_id"]):e for e in index["entries"]}
    articles=[]
    states=set()
    for ref in manifest["evidence_references"]:
        item=entries.get((ref["run_id"],ref["evidence_id"]),{})
        state=item.get("state","not_registered")
        name=item.get("archive_path","")
        valid=state=="bytes_verified" and isinstance(name,str) and re.fullmatch(r"artifacts/[0-9]{4}\.(png|bin)",name)
        image=bool(valid and item.get("png_signature") and name.endswith(".png"))
        states.add(state)
        attachment=""
        if image:
            attachment='<img class="preview" loading="lazy" src="'+esc(name)+'" alt="Registered PNG"><p class="image-error warning" hidden>Image could not be decoded. Byte integrity does not imply valid image content.</p>'
        if valid:
            attachment+='<p><a download href="'+esc(name)+'">Save verified bytes</a></p><small>SHA-256: <code>'+esc(item["sha256"])+'</code></small>'
        articles.append('<article data-evidence data-plan="'+esc(ref["plan_id"])+'" data-state="'+esc(state)+'" data-image="'+("yes" if image else "no")+'"><h3>'+esc(ref["run_id"])+" / "+esc(ref["evidence_id"])+'</h3><p>'+esc(state)+' · '+esc(ref["status"])+'</p><p>Plan: <code>'+esc(ref["plan_id"])+'</code><br>Step: '+esc(ref["step_id"])+'</p><small>'+esc(ref["observed_at_utc"])+'</small><p>Recorded commit: <code>'+esc(ref["commit_sha"])+'</code> (not rechecked)</p>'+attachment+'</article>')
    state_options='<option value="">All artifact states</option>'+"".join('<option value="'+esc(s)+'">'+esc(s)+'</option>' for s in sorted(states))
    digest=base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode()
    policy="default-src 'none'; script-src 'sha256-"+digest+"'; img-src 'self' file:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; connect-src 'none'; object-src 'none'"
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="'+esc(policy)+'"><title>Dvir delivery viewer</title><style>'+CSS+'</style></head><body><header><small>Dvir Workflow / Offline delivery viewer</small><h1>'+esc(project)+'</h1><p>Exported '+esc(manifest["generated_at_utc"])+'</p><p class="warning">Private, bounded snapshot. Bytes checked at export only. No fresh CI verification, semantic verification or delivery authorization.</p></header><nav><a href="#overview">Overview</a><a href="#tasks">Tasks</a><a href="#quality">Quality gaps</a><a href="#evidence">Evidence gallery</a><a href="manifest.json" download>Manifest JSON</a><a href="artifact-index.json" download>Artifact index JSON</a></nav><section id="overview"><h2>Overview</h2><div class="cards">'+cards+'</div></section><section id="tasks"><h2>Task ledger</h2><div class="scroll"><table><thead><tr><th>Plan</th><th>Step</th><th>Recorded state</th><th>Type</th></tr></thead><tbody>'+"".join(plan_rows)+'</tbody></table></div></section><section id="quality"><h2>Quality findings</h2><p>Observed gaps only; remediation plans are excluded from these gates.</p><div class="scroll"><table><thead><tr><th>Level</th><th>Finding</th><th>Plan</th><th>Step</th><th>Count</th></tr></thead><tbody>'+findings+'</tbody></table></div></section><section id="evidence"><h2>Evidence gallery</h2><div class="controls"><label>Search<input type="search" id="search"></label><label>Plan<select id="plan-filter">'+"".join(options)+'</select></label><label>Artifact state<select id="state-filter">'+state_options+'</select></label><label class="check"><input type="checkbox" id="gallery-only">PNG previews only</label><button id="reset" type="button">Reset</button></div><p id="visible-count" role="status">'+str(len(articles))+' references shown</p><div class="gallery">'+"".join(articles)+'</div></section><footer><p>Coverage: up to 30 plans and 100 recent evidence records. Missing records are not proof of missing work.</p></footer><script>'+SCRIPT+'</script></body></html>')
