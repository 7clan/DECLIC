"""Conservative, local document-to-reference retrieval.
Metadata belongs to each reference package, not to benchmark PDFs.
No file names, URL matching, subject-specific conditions or expected IDs.
A text match establishes a reference candidate, not a task-specific simulation.
"""
import re,unicodedata,math
from collections import Counter
def tokens(s):
    return re.findall(r"[a-z0-9]+",unicodedata.normalize("NFKC",str(s)).casefold())
def phrases(words):
    return {" ".join(words[i:i+n]) for n in (2,3,4) for i in range(max(0,len(words)-n+1))}
def retrieve(pages,catalogue):
    # First two pages and actual headings carry more weight than bibliography mentions.
    early=[(p["page"],tokens(p["content"][:20000])) for p in pages[:2]]
    sets=[(n,phrases(w)) for n,w in early]
    rows=[]
    for asset in catalogue:
        aliases=asset.get("search_names",[])
        terms={ " ".join(tokens(a)) for a in aliases if len(tokens(a))>=2}
        found=[{"phrase":a,"page":n+1} for a in sorted(terms) for n,p in sets if a in p]
        score=sum((len(x["phrase"].split())**2)*(2 if x["page"]==1 else 1) for x in found)
        rows.append({"id":asset["id"],"score":score,"evidence":found})
    rows.sort(key=lambda x:(-x["score"],x["id"]))
    top=rows[0] if rows else None
    second=rows[1]["score"] if len(rows)>1 else 0
    # At least one exact multiword identity; abstain on ambiguity.
    if not top or top["score"]<8 or top["score"]<second*1.5:
        return {"status":"no_supported_reference","selected":None,"candidates":rows,"scope":"No sufficiently distinct local reference identity found. No substitute model."}
    asset=next(a for a in catalogue if a["id"]==top["id"])
    return {"status":"reference_candidate","selected":asset,"candidates":rows,"scope":"Matched source terminology only; reference geometry and recorded actuator test are not an AI-authored lesson or verified requested behavior."}
