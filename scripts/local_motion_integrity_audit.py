"""Advisory local motion telemetry. Local pose changes are not inherited world motion."""
import json,math,sys
from pathlib import Path

def audit(report):
    samples=report.get("scene_phase_samples") or []
    lib=report.get("scientific_library") or {}
    if not samples:return {"status":"unavailable","error":report.get("error"),"scientific_certification":False}
    graphs=[s.get("graph") or {} for s in samples]
    rest={r["id"]:r for r in graphs[0].get("rest_local_transforms",[])}
    frames=[{r["id"]:r for r in g.get("local_transforms",[])} for g in graphs]
    parts={p["id"]:p for p in (lib.get("graph") or {}).get("parts",[])}
    definitions={c["id"]:c for c in (lib.get("blueprint") or {}).get("components",[])}
    def angle(a,b):
        denom=math.sqrt(sum(x*x for x in a)*sum(x*x for x in b))
        if denom<1e-12:return None
        return 2*math.acos(min(1,abs(sum(x*y for x,y in zip(a,b))/denom)))
    records=[]
    for cid,p in parts.items():
        if cid not in rest or any(cid not in f for f in frames):continue
        r=rest[cid];poses=[f[cid] for f in frames]
        angles=[angle(q["quaternion"],r["quaternion"]) for q in poses]
        records.append({"id":cid,"parent":p.get("parent_id"),"source_function":definitions.get(cid,{}).get("function"),"source_basis":definitions.get(cid,{}).get("source_basis"),"local_translation_max":max(math.dist(q["position"],r["position"]) for q in poses),"local_rotation_max_radians":max(x for x in angles if x is not None) if any(x is not None for x in angles) else None,"local_scale_change_max":max(math.dist(q["scale"],r["scale"]) for q in poses),"visibility_changes":sum(q["visible"]!=r["visible"] for q in poses),"review_flags":[flag for flag,yes in [("scale_change_review_deformation",any(math.dist(q["scale"],r["scale"])>1e-5 for q in poses)),("visibility_change_review_disappearance",any(q["visible"]!=r["visible"] for q in poses))] if yes]})
    return {"status":"measured" if len(records)==len(parts) and len(samples)==81 and records else "incomplete","phases":len(samples),"components":records,"note":"Local transforms distinguish directly animated parts from inherited motion. Scale/visibility flags require source review; not automatically errors.","scientific_certification":False}

if __name__=="__main__":
    p=Path(sys.argv[1]);p.mkdir(exist_ok=True)
    src=p/"results.json"
    result=audit(json.loads(src.read_text())) if src.exists() else {"status":"unavailable","reason":"no result"}
    (p/"local-motion-integrity.json").write_text(json.dumps(result,indent=2));print(json.dumps(result))
