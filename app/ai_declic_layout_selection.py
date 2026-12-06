"""Preserve layout boundaries and measure order sensitivity. No subject vocabulary."""
import collections,hashlib,math
def extract_layout_candidates(nlp,pdf,pages,limit=36):
    import fitz
    selected={p["page"]:p["score"] for p in pages};result={}
    with fitz.open(pdf) as doc:
        for number,score in selected.items():
            page=doc[number-1]
            for block in page.get_text("blocks"):
                if block[6]!=0:continue
                text=" ".join(block[4].split())
                if not text:continue
                # Parse each original text block independently, never cross a
                # heading, diagram label or adjacent column boundary.
                parsed=nlp(text)
                from .ai_declic_extractive import extract_candidates
                rows=extract_candidates([{"page":number,"text":text,"score":score}],[parsed],limit=24)
                for r in rows:
                    name=r["name"];key=" ".join(name.lower().split())
                    if key in result:
                        result[key]["occurrences"]+=1
                        continue
                    r["source_block_bbox"]=list(block[:4]);r["source_block_text"]=text[:350]
                    result[key]=r
    ranked=sorted(result.values(),key=lambda r:(-(r["score"]+.45*math.log1p(r["occurrences"])),r["page"],r["name"].lower()))
    return [{"id":i+1,**{k:v for k,v in r.items() if k!="id"}} for i,r in enumerate(ranked[:limit])]
def selection_consensus(first,second,valid):
    for seq in (first,second):
        if not isinstance(seq,list) or len(seq)>6 or any(type(x)is not int or x not in valid for x in seq) or len(seq)!=len(set(seq)):raise ValueError("Invalid source IDs")
    a,b=set(first),set(second)
    common=sorted(a&b)
    return {"stable_ids":common,"first_only":sorted(a-b),"second_only":sorted(b-a),"jaccard":len(a&b)/len(a|b) if a|b else None,"status":"stable_selection" if a==b and a else "unstable_or_empty","scientific_certification":False}
