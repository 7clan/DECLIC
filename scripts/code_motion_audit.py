"""Advisory actual renderer evidence for code-motion experiment."""
import json,sys,math
from pathlib import Path
p=Path(sys.argv[1]);r=json.loads((p/"results.json").read_text());lib=r.get("scientific_library") or {}
a=lib.get("motion_audit") or {};samples=r.get("scene_phase_samples") or [];graphs=[s["graph"] for s in samples]
phase_ok=len(samples)==81 and all(abs(s["progress"]-i/80)<1e-8 for i,s in enumerate(samples))
rest_ok=bool(graphs) and all(g.get("rest_frames")==graphs[0].get("rest_frames") and g.get("inventory")==graphs[0].get("inventory") for g in graphs)
typed=bool(graphs) and all(g.get("behavior") is not None and g.get("motion_mode")!="ai_authored_transform_only" for g in graphs)
changes=[]
if graphs:
    transforms=[{x["id"]:x for x in g.get("transforms",[])} for g in graphs]
    for k,b in transforms[0].items():
        if not all(k in t for t in transforms):continue
        changes.append({"id":k,"translation":max(math.dist(t[k]["position"],b["position"]) for t in transforms),"rotation_radians":max(2*math.acos(min(1,abs(sum(x*y for x,y in zip(t[k]["quaternion"],b["quaternion"]))))) for t in transforms),"scale_change":max(math.dist(t[k]["scale"],b["scale"]) for t in transforms)})
out={"phases":len(samples),"phase_grid_verified":phase_ok,"geometry_preserved":bool(a.get("geometry_definitions_preserved")) and rest_ok,"typed_runtime":typed,"ai_executable_motion_code":a.get("ai_executable_motion_code"),"visible_motion":bool(r.get("checks",{}).get("visible_3d_motion")),"transforms":changes,"motion_intent":a.get("intent"),"error":r.get("error"),"scientific_certification":False}
(p/"code-motion-audit.json").write_text(json.dumps(out,indent=2));print(json.dumps(out))
if not (phase_ok and out["geometry_preserved"] and typed and out["ai_executable_motion_code"] is False and out["visible_motion"]):raise SystemExit("Deterministic code motion not demonstrated")
