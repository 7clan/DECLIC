"""Bounded source figure candidates from PDF-native geometry, not semantic labels.
Preserve all crop coordinates in original page points and report omissions.
No OCR, depth inference, topic dictionary, or automatic component identity."""
import math,re,collections
import fitz

def figure_regions(page,limit=4,excluded_vector_ids=()):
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
        if i in excluded_vector_ids:continue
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


def vector_layout_signature(page,drawing):
    # Repeated slide borders/decorations are identified by exact path opcode
    # sequence and normalized page bounds, not scientific subject words.
    b=drawing.get("rect");w,h=page.rect.width,page.rect.height
    if b is None or w<=0 or h<=0:return None
    if max(b.width/w,b.height/h)<.16:return None
    return (tuple(round(v,3) for v in (b.x0/w,b.y0/h,b.x1/w,b.y1/h)),
            tuple(i[0] for i in drawing.get("items",[])),drawing.get("type"))

def repeated_layout_paths(doc):
    signatures=collections.defaultdict(set);per_page={}
    for p in doc:
        rows={}
        for i,r in enumerate(p.get_drawings()):
            sig=vector_layout_signature(p,r)
            if sig is not None:
                rows[i]=sig;signatures[sig].add(p.number)
        per_page[p.number]=rows
    # Only repeated, page-spanning rectangular outlines are layout candidates.
    # Scientific paths sharing position but having different drawing commands
    # are retained. This is a presentation heuristic, never a semantic gate.
    threshold=max(3,math.ceil(.45*len(doc)))
    repeated={sig for sig,pages in signatures.items() if len(pages)>=threshold and sig[1]==("re",)}
    return {page:{i for i,sig in rows.items() if sig in repeated} for page,rows in per_page.items()}

def region_thumbnail(page,bounds):
    box=fitz.Rect(bounds);s=min(1,96/max(box.width,box.height))
    pix=page.get_pixmap(matrix=fitz.Matrix(s,s),clip=box,colorspace=fitz.csGRAY,alpha=False)
    if min(pix.width,pix.height)<2:return None
    data=pix.samples
    return [data[min(pix.height-1,int((y+.5)*pix.height/16))*pix.stride+min(pix.width-1,int((x+.5)*pix.width/16))]/255 for y in range(16) for x in range(16)]

def diversified_figure_candidates(doc,query,limit=6):
    """Query-weighted spatial retrieval with repeated-border suppression
    and image-content diversification; no subject-specific rules."""
    if not 1<=limit<=12 or not isinstance(query,str) or not query.strip():raise ValueError("Query and region budget")
    omit=repeated_layout_paths(doc)
    tokens=lambda t:set(re.findall(r"[a-z][a-z0-9-]{2,}",t.lower()))
    q=tokens(query)-{"explain","animate","physical","parts","involved","describe","identify","figure","scientific","components","the","and","with","from","into"}
    rows=[];page_tokens={}
    for page in doc:
        pt=tokens(page.get_text());page_tokens[page.number+1]=pt
        for r in figure_regions(page,limit=8,excluded_vector_ids=omit[page.number]):
            local=tokens(" ".join(t["text"] for t in r["nearby_text"]))
            r["local_query_matches"]=sorted(q&local);r["page_query_matches"]=sorted(q&pt)
            r["relevance_score"]=r["score"]+.14*len(q&local)+.045*len(q&pt)
            r["_thumb"]=region_thumbnail(page,r["bounds"])
            rows.append(r)
    chosen=[];available=rows[:]
    def similarity(a,b):
        x,y=a["_thumb"],b["_thumb"]
        if x is None or y is None:return 0.
        return max(0.,1.-sum(abs(u-v) for u,v in zip(x,y))/len(x)*5)
    while available and len(chosen)<limit:
        def rank(r):
            redundancy=max((similarity(r,c) for c in chosen),default=0.)
            same_page=sum(c["page"]==r["page"] for c in chosen)
            return r["relevance_score"]-.40*redundancy-.11*same_page
        best=max(available,key=lambda r:(rank(r),-r["page"],r["id"]))
        best["selection_score"]=rank(best);chosen.append(best);available.remove(best)
    for r in chosen:r.pop("_thumb",None)
    return {"regions":chosen,"candidate_count":len(rows),"omitted_count":len(rows)-len(chosen),"excluded_repeated_layout_count":sum(map(len,omit.values())),"query_terms":sorted(q),"scope":"Query-weighted and thumbnail-diversified spatial candidates; relevance and scientific identity require visual review"}
