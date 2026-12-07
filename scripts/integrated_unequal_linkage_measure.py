import json,math
from pathlib import Path
OUT=Path("integrated-construction-proof")
expected=json.loads((OUT/"unequal-linkage-expected.json").read_text())
samples=json.loads((OUT/"unequal_linkage/scene-samples.json").read_text());assert len(samples)==81
def endpoint(r,p):
    x,y,z,w=r["quaternion"];u,v,t=[a*b for a,b in zip(p,r["scale"])]
    # quaternion vector rotation, computed independently of the renderer
    cx,cy,cz=2*(y*t-z*v),2*(z*u-x*t),2*(x*v-y*u)
    rotated=[u+w*cx+y*cz-z*cy,v+w*cy+z*cx-x*cz,t+w*cz+x*cy-y*cx]
    return [a+b for a,b in zip(r["position"],rotated)]
rows=[]
for i,s in enumerate(samples):
    assert abs(s["progress"]-i/80)<1e-8
    by={r["id"]:r for r in s["graph"]["transforms"]}
    err={}
    for link,a,b in (("link_a","base","joint"),("link_b","joint","slider")):
        first=endpoint(by[link],[0,0,0]);last=endpoint(by[link],[0,expected["lengths"][link],0])
        err[link+"_first"]=math.dist(first,by[a]["position"])
        err[link+"_last"]=math.dist(last,by[b]["position"])
        err[link+"_length"]=abs(math.dist(first,last)-expected["lengths"][link])
    err["trajectory"]=max(math.dist(by[k]["position"],v) for k,v in expected["samples"][i].items())
    rows.append({"phase":i/80,"errors":err})
maxima={k:max(r["errors"][k] for r in rows) for k in rows[0]["errors"]}
(OUT/"unequal-linkage-runtime-report.json").write_text(json.dumps({"max_errors_scene_units":maxima,"rows":rows,"scope":"Controlled rigid closure measured at 81 browser phases; not collision testing or autonomous interpretation","scientific_certification":False},indent=2))
print(maxima)
assert all(math.isfinite(v) and v<.002 for v in maxima.values())
