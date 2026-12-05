"""Bounded extraction of native PDF drawing evidence; not 3D reconstruction."""
import fitz,json,math,hashlib,sys,time
from pathlib import Path
def extract(path,pages,limit=24):
    result={"pdf_sha256":hashlib.sha256(Path(path).read_bytes()).hexdigest(),"pages":[],"scope":"native 2D PDF paths and nearby text; no inferred 3D depth, object identity or contact"}
    with fitz.open(path) as doc:
        for number in list(dict.fromkeys(pages))[:3]:
            if not 0<=number<len(doc):continue
            p=doc[number];box=p.rect
            def xy(q):return [round((q.x-box.x0)/box.width,4),round((q.y-box.y0)/box.height,4)]
            def rect(r):return xy(r.tl)+xy(r.br)
            rows=[]
            for k,d in enumerate(p.get_drawings()):
                r=d["rect"]
                if r.width<2 or r.height<2 or r.width*r.height>0.9*box.width*box.height:continue
                items=[]
                for item in d["items"][:32]:
                    op=item[0]
                    if op in ("l","c"):items.append([op,*[xy(v) for v in item[1:]]])
                    elif op=="re":items.append([op,rect(item[1])])
                    elif op=="qu":items.append([op,*[xy(v) for v in (item[1].ul,item[1].ur,item[1].lr,item[1].ll)]])
                if not items:continue
                rows.append({"path_id":f"p{number+1}_v{k}","bbox":rect(r),"closed":bool(d.get("closePath")),"fill":d.get("fill"),"stroke":d.get("color"),"commands":items,"truncated":len(d["items"])>32,"area":r.width*r.height})
            # Largest regions are evidence candidates, not automatically objects.
            rows.sort(key=lambda x:(-x["area"],x["path_id"]))
            words=[{"text":b[4].strip()[:100],"bbox":rect(fitz.Rect(b[:4]))} for b in p.get_text("words") if str(b[4]).strip()]
            rows=rows[:limit]
            for r in rows:
                x0,y0,x1,y1=r["bbox"]
                cx=(x0+x1)/2;cy=(y0+y1)/2
                nearest=sorted(words,key=lambda b:math.hypot((b["bbox"][0]+b["bbox"][2])/2-cx,(b["bbox"][1]+b["bbox"][3])/2-cy))[:4]
                r["nearby_text_candidates"]=nearest
                r.pop("area")
            result["pages"].append({"page":number+1,"vector_count":len(p.get_drawings()),"image_count":len(p.get_image_info()),"paths":rows,"coordinate_system":"normalized PDF page x right, y down"})
    return result
def compact(report):
    # Keep a strict prompt-size budget; archive the full extracted paths separately.
    items=[]
    for p in report["pages"]:
        for r in p["paths"][:8]:
            items.append({"page":p["page"],"id":r["path_id"],"bbox":r["bbox"],"closed":r["closed"],"commands":r["commands"][:8],"truncated":r["truncated"] or len(r["commands"])>8,"nearby_text":[x["text"] for x in r["nearby_text_candidates"]]})
    while len(json.dumps(items,separators=(",",":")))>6500:items.pop()
    return items
if __name__=="__main__":
    t=time.perf_counter()
    path=Path(sys.argv[1]);pages=[int(x)-1 for x in sys.argv[2].split(",")]
    out=Path(sys.argv[3]);out.parent.mkdir(parents=True,exist_ok=True)
    report=extract(path,pages);report["seconds"]=time.perf_counter()-t
    out.write_text(json.dumps(report,indent=2));print(json.dumps({"pages":[{"page":p["page"],"vectors":p["vector_count"],"images":p["image_count"],"retained":len(p["paths"])} for p in report["pages"]],"seconds":report["seconds"]}))
