"""Bounded source figure candidates from PDF-native geometry, not semantic labels.
Preserve all crop coordinates in original page points and report omissions.
No OCR, depth inference, topic dictionary, or automatic component identity."""
import math
import fitz

def figure_regions(page,limit=4):
    if not 1<=limit<=12:raise ValueError("Region budget")
    rect=page.rect;area=rect.get_area()
    if area<=0:return []
    boxes=[]
    for i,r in enumerate(page.get_image_info()):
        b=fitz.Rect(r["bbox"])&rect
        if min(r["width"],r["height"])>=64 and .015<=b.get_area()/area<=.95:
            boxes.append(("image",i,b))
    # Neighboring drawing bounds form spatial groups, not scientific objects.
    # Bound the vector candidate pool before quadratic adjacency search.
    drawings=page.get_drawings()
    v=[]
    for i,r in enumerate(drawings):
        b=fitz.Rect(r["rect"])&rect
        if b.is_empty: b=fitz.Rect(b.x0-.5,b.y0-.5,b.x1+.5,b.y1+.5)&rect
        if b.is_empty or b.get_area()/area>.85 or max(b.width,b.height)<3:continue
        v.append((i,b))
    v=sorted(v,key=lambda t:(-max(t[1].width,t[1].height),t[0]))[:256]
    groups=[];gap=max(2,min(rect.width,rect.height)*.007)
    for i,b in v:
        expanded=fitz.Rect(b.x0-gap,b.y0-gap,b.x1+gap,b.y1+gap)
        joined=[j for j,g in enumerate(groups) if expanded.intersects(g[0])]
        members=[i];q=fitz.Rect(b)
        for j in reversed(joined):
            old,ids=groups.pop(j);q|=old;members.extend(ids)
        groups.append((q,members))
    for b,ids in groups:
        if len(ids)>=3 and .015<=b.get_area()/area<=.85:boxes.append(("vector_group",min(ids),b))
    spans=[]
    for block in page.get_text("dict",flags=0).get("blocks",[]):
        for line in block.get("lines",[]):
            for span in line.get("spans",[]):
                t=span.get("text","").strip()
                if t and len(t)<=100:spans.append((t,fitz.Rect(span["bbox"])))
    rows=[]
    for kind,i,b in boxes:
        pad=max(6,.035*min(rect.width,rect.height))
        crop=fitz.Rect(b.x0-pad,b.y0-pad,b.x1+pad,b.y1+pad)&rect
        nearby=[{"text":t,"bounds":list(s)} for t,s in spans if crop.intersects(s)][:32]
        # Favor sizable regions with local text evidence, not a huge empty page.
        score=math.sqrt(b.get_area()/area)+min(len(nearby),8)*.025
        rows.append({"id":f"{kind}_{i}","page":page.number+1,"kind":kind,"bounds":list(b),"crop_bounds":list(crop),"score":score,"nearby_text":nearby,"scope":"Spatial figure candidate; chart and decoration confusion remains possible"})
    return sorted(rows,key=lambda r:(-r["score"],r["id"]))[:limit]

def document_figure_candidates(doc,limit=6):
    if not 1<=limit<=24:raise ValueError("Document region budget")
    rows=[r for page in doc for r in figure_regions(page)]
    ordered=sorted(rows,key=lambda r:(-r["score"],r["page"],r["id"]))
    # Give distinct pages a first opportunity before selecting duplicates.
    chosen=[];seen=set()
    for r in ordered:
        if r["page"] in seen:continue
        chosen.append(r);seen.add(r["page"])
        if len(chosen)==limit:break
    if len(chosen)<limit:
        chosen.extend(r for r in ordered if r not in chosen and len(chosen)<limit)
    return {"regions":chosen,"candidate_count":len(rows),"omitted_count":len(rows)-len(chosen),"scope":"Geometry-ranked candidates, not confirmed relevant diagrams"}
