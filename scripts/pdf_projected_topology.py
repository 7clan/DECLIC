"""Extract connected 2D path topology from native PDF drawing endpoints.

The graph is a projection observation, not a physical-contact or 3D model.
Coordinates are normalized to the longer page dimension (aspect preserved).
"""
import fitz,json,math
from collections import defaultdict
from pathlib import Path
from PIL import Image,ImageDraw
import io

def topology(page,limit=400,tolerance=.002):
    rect=page.rect;scale=max(rect.width,rect.height)
    def xy(p):return ((p.x-rect.x0)/scale,(p.y-rect.y0)/scale)
    points=[];bins=defaultdict(list);edges=[]
    def node(p):
        x,y=xy(p);k=(math.floor(x/tolerance),math.floor(y/tolerance))
        near=[]
        for a in (-1,0,1):
            for b in (-1,0,1):
                near.extend(bins[(k[0]+a,k[1]+b)])
        matches=[i for i in near if math.dist(points[i],(x,y))<=tolerance]
        if matches:return min(matches,key=lambda i:math.dist(points[i],(x,y)))
        i=len(points);points.append((x,y));bins[k].append(i);return i
    for pi,p in enumerate(page.get_drawings()):
        if len(edges)>=limit:break
        r=p["rect"]
        if r.get_area()>.85*rect.get_area():continue
        for item in p["items"]:
            if len(edges)>=limit:break
            if item[0] not in ("l","c"):continue
            a,b=item[1],item[-1]
            if math.dist(xy(a),xy(b))<tolerance:continue
            u,v=node(a),node(b)
            if u!=v:edges.append({"u":u,"v":v,"kind":item[0],"path":pi})
    adj=defaultdict(set)
    for e in edges:adj[e["u"]].add(e["v"]);adj[e["v"]].add(e["u"])
    groups=[];seen=set()
    for u in adj:
        if u in seen:continue
        stack=[u];ids=set()
        while stack:
            v=stack.pop()
            if v in seen:continue
            seen.add(v);ids.add(v);stack.extend(adj[v]-seen)
        coords=[points[i] for i in ids]
        bb=[min(x[0] for x in coords),min(x[1] for x in coords),max(x[0] for x in coords),max(x[1] for x in coords)]
        groups.append({"nodes":sorted(ids),"edge_count":sum(e["u"] in ids for e in edges),"bbox":bb})
    labels=[]
    for block in page.get_text("dict")["blocks"]:
        if block["type"]!=0:continue
        for line in block["lines"]:
            text=" ".join(s["text"].strip() for s in line["spans"]).strip()
            if not 2<=len(text)<=80:continue
            r=fitz.Rect(line["bbox"]);q=xy(fitz.Point((r.x0+r.x1)/2,(r.y0+r.y1)/2))
            if not points:continue
            i=min(range(len(points)),key=lambda i:math.dist(points[i],q));d=math.dist(points[i],q)
            if d<=.075:labels.append({"text":text,"node":i,"distance":round(d,5),"label_center":q})
    groups.sort(key=lambda g:-g["edge_count"])
    return {"page":page.number+1,"points":points,"edges":edges,"groups":groups,"nearby_label_candidates":labels,"truncated":len(edges)>=limit,"scope":"projected stroke adjacency only; text, arrows, and decoration may occur; no physical identity or depth inferred"}
def extract(pdf,pages,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);rows=[]
    with fitz.open(pdf) as doc:
        for n in list(dict.fromkeys(pages))[:3]:
            if not 0<=n<len(doc):continue
            p=doc[n];r=topology(p);rows.append(r)
            if not r["edges"]:continue
            zoom=min(2.,1100/max(p.rect.width,p.rect.height))
            pix=p.get_pixmap(matrix=fitz.Matrix(zoom,zoom),alpha=False)
            im=Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB");d=ImageDraw.Draw(im)
            scale=max(im.size)
            for i,(x,y) in enumerate(r["points"]):
                if sum(e["u"]==i or e["v"]==i for e in r["edges"])>=2:
                    a,b=x*scale,y*scale;d.ellipse((a-3,b-3,a+3,b+3),outline="#0069ff",width=2)
            im.save(out/("page-%s-topology.png"%(n+1)))
    (out/"topology.json").write_text(json.dumps(rows,indent=2))
    return rows
def compact(rows):
    result=[]
    for p in rows:
        for group in p["groups"][:8]:
            ids=set(group["nodes"])
            edges=[e for e in p["edges"] if e["u"] in ids][:20]
            labels=[x for x in p["nearby_label_candidates"] if x["node"] in ids][:5]
            result.append({"page":p["page"],"bbox":group["bbox"],"edge_count":group["edge_count"],
                "segments":[[e["kind"],p["points"][e["u"]],p["points"][e["v"]]] for e in edges],
                "nearby_labels":[x["text"] for x in labels],"truncated":group["edge_count"]>len(edges)})
    while len(json.dumps(result,separators=(",",":")))>6500:result.pop()
    return result
