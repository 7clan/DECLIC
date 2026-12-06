"""Read-only comparison of archived generated worlds, no regeneration.
Same-source comparisons reveal changes in component inventory, assembly
declarations and actual runtime placement, not semantic correctness.
"""
import hashlib,json,sys,zipfile,math
from pathlib import Path
def load(path):
    with zipfile.ZipFile(path) as z:
        rows=[n for n in z.namelist() if n.rsplit("/",1)[-1]=="results.json"]
        if len(rows)!=1:raise ValueError("expected one results.json")
        raw=z.read(rows[0]);d=json.loads(raw)
    lib=d.get("scientific_library") or {};bp=lib.get("blueprint") or {};graph=lib.get("graph") or {}
    parts=graph.get("parts",[]);samples=d.get("scene_phase_samples") or []
    physical={r["id"] for r in bp.get("components",[]) if r.get("kind","physical")=="physical"}
    edges={tuple(sorted((r["id"],v))) for r in bp.get("components",[]) if r["id"] in physical for v in r.get("connects_to",[]) if v in physical and v!=r["id"]}
    gaps={str(e):[] for e in edges}
    for s in samples:
        boxes={p["id"]:p for p in s["graph"].get("parts",[])}
        for edge in edges:
            a,b=(boxes.get(x) for x in edge)
            if not a or not b:continue
            gaps[str(edge)].append(math.sqrt(sum(max(0,a["min"][i]-b["max"][i],b["min"][i]-a["max"][i])**2 for i in range(3))))
    world=(d.get("full_response") or {}).get("steps",d.get("steps") or [])
    return {"archive":str(path),"report_sha256":hashlib.sha256(raw).hexdigest(),"source_sha256":d.get("source_sha256"),"recording_error":d.get("error"),"phase_count":len(samples),"world_code_sha256":[hashlib.sha256(s["code3d"].encode()).hexdigest() for s in world if s.get("code3d")],"components":[{"id":r["id"],"name":r.get("name"),"intent":r.get("geometry_intent")} for r in bp.get("components",[])],"parts":[{"id":p["id"],"parent":p.get("parent_id"),"offset":p.get("local_offset"),"attachment":p.get("attachment"),"shapes":len(p.get("shapes",[])),"module_chars":len(p.get("module_code",""))} for p in parts],"interface_aabb_separation":[{"edge":e,"observations":len(v),"separated":sum(x>1e-6 for x in v),"max_gap":max(v) if v else None} for e,v in gaps.items()],"scientific_certification":False}
rows=[load(p) for p in sys.argv[1:]]
assert len({r["source_sha256"] for r in rows})==1 and rows[0]["source_sha256"],"source identity differs"
out={"scope":"same-source archive comparison; AABB gap is a separation proxy, not contact proof","archives":rows,"cloud_calls":0}
Path("archive-geometry-comparison.json").write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
