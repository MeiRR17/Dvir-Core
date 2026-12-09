"""Pure parsers for explicitly selected Zotero CSL-JSON exports and Logseq page Markdown.
No live library discovery, attachment reading, URL fetching or graph traversal.
"""
import json,re,unicodedata
from html.parser import HTMLParser
from service_actions import strict_json
class Plain(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[]
    def handle_data(self,data):self.parts.append(data)
def plain(value,limit):
    if not isinstance(value,str):return ""
    p=Plain();p.feed(value[:limit*2]);p.close()
    return " ".join(" ".join(p.parts).split())[:limit]
def csl(raw):
    rows=strict_json(raw.decode("utf-8-sig"))
    if not isinstance(rows,list) or not 1<=len(rows)<=32:raise ValueError("Expected 1–32 CSL-JSON records")
    out=[]
    for i,r in enumerate(rows,1):
        if not isinstance(r,dict):raise ValueError("Invalid CSL record")
        title=plain(r.get("title"),500)
        if not title:raise ValueError("Missing CSL title")
        authors=r.get("author",[])
        if not isinstance(authors,list) or len(authors)>50 or any(not isinstance(a,dict) for a in authors):raise ValueError("Invalid CSL authors")
        names=[plain(a.get("literal"),120) or " ".join(filter(None,[plain(a.get("given"),80),plain(a.get("family"),80)])) for a in authors]
        issued=r.get("issued") or {}
        date=issued.get("date-parts",[]) if isinstance(issued,dict) else []
        year=date[0][0] if isinstance(date,list) and date and isinstance(date[0],list) and date[0] and type(date[0][0]) is int and 1<=date[0][0]<=9999 else None
        fields=[("Title",title),("Authors",", ".join(filter(None,names))),("Year",str(year) if year else ""),("Publication",plain(r.get("container-title"),400)),("DOI",plain(r.get("DOI"),200)),("Abstract",plain(r.get("abstract"),8000))]
        text="\n".join(k+": "+v for k,v in fields if v)
        out.append((i,text))
    return out
def logseq(raw):
    text=raw.decode("utf-8-sig")
    if "\x00" in text:raise ValueError("Invalid Markdown")
    # Keep page text and literal references; do not resolve embeds, links or properties.
    return text
