"""Deterministic source passages. The AI selects evidence IDs; it never authors
the quoted text. Evidence selection is not proof of semantic entailment."""
import re

def build_index(pages):
    rows={}
    for p in pages:
        page=p["page"];text=p["text"]
        if type(page) is not int or page<1 or not isinstance(text,str):raise ValueError("Invalid source page")
        # Preserve literal substrings and page identity, including equations and line wraps.
        # Overlapping windows permit passages that cross line/sentence boundaries.
        tokens=list(re.finditer(r"\S+",text))
        for start in range(0,len(tokens),14):
            end=start
            while end<len(tokens) and tokens[end].end()-tokens[start].start()<=300:end+=1
            if end==start:continue
            quote=text[tokens[start].start():tokens[end-1].end()]
            if len(quote)<15:continue
            eid=f"p{page}-s{start}"
            if eid in rows:raise ValueError("Duplicate evidence ID")
            rows[eid]={"page":page,"quote":quote}
    if not rows:raise ValueError("No quotable source passages")
    return rows

def resolve_evidence(plan,index):
    ids=plan.pop("source_evidence_ids",None)
    if "source_evidence" in plan:raise ValueError("Select evidence IDs, not authored quotations")
    if not isinstance(ids,list) or not 1<=len(ids)<=6 or any(not isinstance(x,str) or x not in index for x in ids) or len(set(ids))!=len(ids):
        raise ValueError("Choose 1–6 distinct existing evidence IDs")
    plan["source_evidence"]=[dict(index[x]) for x in ids]
    return plan
