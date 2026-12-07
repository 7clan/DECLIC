"""Bounded PDF drawing evidence. Coordinates in original PDF page points,
not physical units. No semantic interpretation, depth inference or templates.
"""
import math
def page_geometry(page,max_paths=24,max_commands=24,max_images=16):
    box=list(page.rect);w,h=page.rect.width,page.rect.height
    def coords(value):
        if isinstance(value,(int,float)):return round(float(value),3)
        try:return [coords(v) for v in value]
        except TypeError:return None
    drawings=page.get_drawings()
    ranked=[]
    for i,p in enumerate(drawings):
        r=p.get("rect")
        if r is None or not all(math.isfinite(x) for x in r):continue
        items=p.get("items",[])
        # Retain complete small contours, never quietly truncate a path.
        if not items or len(items)>max_commands:continue
        if r.width>=.95*w and r.height>=.95*h:continue
        extent=max(r.width,r.height);score=extent*min(len(items),10)
        ranked.append((score,i,p))
    paths=[]
    for _,i,p in sorted(ranked,key=lambda x:(-x[0],x[1]))[:max_paths]:
        commands=[]
        for item in p["items"]:
            commands.append([item[0],*[coords(v) for v in item[1:]]])
        paths.append({"id":"v"+str(i),"bounds":coords(p["rect"]),"commands":commands,"closed":bool(p.get("closePath")),"fill":coords(p.get("fill")),"stroke":coords(p.get("color"))})
    rasters=[]
    for i,p in enumerate(page.get_image_info()[:max_images]):
        rasters.append({"id":"r"+str(i),"bounds":coords(p["bbox"]),"width_px":p["width"],"height_px":p["height"]})
    import os
    raster_paths=[]
    if os.getenv("DECLIC_RASTER_SOURCE_FEATURES")=="1":
        from .raster_geometry_evidence import raster_page_paths
        raster_paths=raster_page_paths(page)
        paths.extend(raster_paths)
    labels=[];all_labels=[]
    for block in page.get_text("dict",flags=0).get("blocks",[]):
        if block.get("type")!=0:continue
        for line in block.get("lines",[]):
            for span in line.get("spans",[]):
                t=span.get("text","").strip()
                if t and len(t)<=80:
                    all_labels.append({"id":"t"+str(len(all_labels)),"text":t,"bounds":coords(span["bbox"]),"font_size":round(float(span["size"]),3),"line_direction":list(line.get("dir",(1.,0.)))})
    # Rank labels by geometric proximity across the complete text layer,
    # preserving original IDs and exposing omitted counts.
    def label_distance(label):
        a=label["bounds"]
        return min((math.hypot(max(0,p["bounds"][0]-a[2],a[0]-p["bounds"][2]),max(0,p["bounds"][1]-a[3],a[1]-p["bounds"][3])) for p in paths if isinstance(p.get("bounds"),list) and len(p["bounds"])==4),default=math.inf)
    labels=sorted(all_labels,key=lambda t:(label_distance(t),int(t["id"][1:])))[:48]
    # Associate nearby text bounds with drawing bounds, not inferred identities.
    # Preserve orientation of text so rotated diagram labels are not flattened.
    for path in paths:
        b=path["bounds"]
        if not isinstance(b,list) or len(b)!=4:continue
        distances=[]
        for label in labels:
            a=label["bounds"];gap=math.hypot(max(0,b[0]-a[2],a[0]-b[2]),max(0,b[1]-a[3],a[1]-b[3]))
            if gap<=max(12,.05*min(w,h)):distances.append((gap,label["id"]))
        path["nearby_text_candidates"]=[{"id":i,"gap_pdf_points":round(g,3)} for g,i in sorted(distances)[:3]]
    return {"text_span_candidates":labels,"total_text_span_candidates":len(all_labels),"text_spans_omitted_before_packing":len(all_labels)-len(labels),"text_span_scope":"Text-layer positions only, not verified component labels","raster_path_count":len(raster_paths),"coordinate_space":"PDF_page_points_y_down","page":page.number+1,"page_bounds":box,"vector_path_count":len(drawings),"paths_returned":len(paths),"omitted_path_count":len(drawings)+len(raster_paths)-len(paths),"paths":paths,"embedded_images":rasters,"note":"Drawing candidates may include decorations or chart marks. Match source pixels before interpreting. Raster image regions have bounds only; depth and physical units are unspecified."}

def compact_schema(schema):
    """Remove annotation noise, retain all validation-bearing schema fields."""
    if isinstance(schema,dict):
        out={}
        for k,v in schema.items():
            if k in ("title","description","examples","default"):continue
            # Property and definition names are data, not schema annotations.
            if k in ("properties","$defs","patternProperties") and isinstance(v,dict):out[k]={name:compact_schema(sub) for name,sub in v.items()}
            elif k in ("discriminator","const","enum"):out[k]=v
            else:out[k]=compact_schema(v)
        return out
    if isinstance(schema,list):return [compact_schema(x) for x in schema]
    return schema


def bounded_evidence(items,budget=6000):
    """Whole candidate records only; explicit omission counters."""
    import json,copy
    result=[]
    for item in items:
        if not isinstance(item,dict):continue
        d={k:copy.deepcopy(v) for k,v in item.items() if k not in ("paths","text_span_candidates")}
        d["paths"]=[];d["paths_returned"]=0;d["text_span_candidates"]=[];d["omitted_text_span_count"]=len(item.get("text_span_candidates",[]))
        d["omitted_path_count"]=item.get("vector_path_count",0)+item.get("raster_path_count",0)
        result.append(d)
    def size():return len(json.dumps(result,ensure_ascii=False,separators=(",",":")))
    # Allocate evidence round-robin across supplied pages. Previously a
    # dense first page could consume the entire budget before later figures.
    valid=[item for item in items if isinstance(item,dict)]
    queues=[list(item.get("paths",[])) for item in valid]
    for i,queue in enumerate(queues):
        # Interleave vectors and raster candidates instead of dropping every
        # raster path when vector evidence appears first.
        vector=[p for p in queue if not str(p.get("source_kind","")).startswith("raster_")]
        raster=[p for p in queue if str(p.get("source_kind","")).startswith("raster_")]
        queues[i]=[p for pair in __import__("itertools").zip_longest(vector,raster) for p in pair if p is not None]
    for rank in range(max((len(q) for q in queues),default=0)):
        for index,queue in enumerate(queues):
            if rank>=len(queue):continue
            d=result[index];p=copy.deepcopy(queue[rank])
            d["paths"].append(p);d["paths_returned"]=len(d["paths"]);d["omitted_path_count"]=d.get("vector_path_count",0)+d.get("raster_path_count",0)-d["paths_returned"]
            if size()>budget:
                d["paths"].pop();d["paths_returned"]=len(d["paths"]);d["omitted_path_count"]=d.get("vector_path_count",0)+d.get("raster_path_count",0)-d["paths_returned"]
    # Add complete text span records only within the remaining budget. A large
    # text layer must not evict all vector and raster drawing evidence.
    for i,item in enumerate(valid):
        d=result[i]
        for t in item.get("text_span_candidates",[]):
            d["text_span_candidates"].append(t);d["omitted_text_span_count"]-=1
            if size()>budget:d["text_span_candidates"].pop();d["omitted_text_span_count"]+=1;break
    # Resolve delivered candidate IDs explicitly: missing text must not be mistaken for a supplied label.
    for d in result:
        delivered={t["id"] for t in d["text_span_candidates"]}
        for p in d["paths"]:
            if "nearby_text_candidates" in p:p["nearby_text_candidates"]=[t for t in p["nearby_text_candidates"] if t["id"] in delivered]
    if size()>budget:return []
    return result

def source_collage(images):
    import base64,hashlib,io
    from PIL import Image,ImageDraw
    pages=[]
    for item in images:
        im=Image.open(io.BytesIO(base64.b64decode(item["data"]))).convert("RGB")
        im.thumbnail((1400,1600));pages.append((item["page"],im))
    width=sum(im.width for _,im in pages);height=max(im.height for _,im in pages)+32
    sheet=Image.new("RGB",(width,height),"white");draw=ImageDraw.Draw(sheet);x=0
    for page,im in pages:
        draw.text((x+8,8),"PDF source page "+str(page),fill="black");sheet.paste(im,(x,32));x+=im.width
    buf=io.BytesIO();sheet.save(buf,format="PNG");raw=buf.getvalue()
    return {"page":-1,"sha256":hashlib.sha256(raw).hexdigest(),"data":base64.b64encode(raw).decode("ascii")}
