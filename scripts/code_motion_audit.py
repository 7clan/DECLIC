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
# Observe explicit actions in their parent-relative frame, separating
# inherited world displacement from the actual commanded joint operation.
import numpy as np
from scipy.spatial.transform import Rotation
parents={x["id"]:x.get("parent_id") for x in lib.get("graph",{}).get("parts",[])}
def world_matrix(x):
    m=np.eye(4);m[:3,:3]=Rotation.from_quat(x["quaternion"]).as_matrix()@np.diag(x["scale"]);m[:3,3]=x["position"];return m
def relative_pose(rows,k):
    if k not in rows:return None
    m=world_matrix(rows[k]);parent=parents.get(k)
    return np.linalg.solve(world_matrix(rows[parent]),m) if parent in rows else m
action_receipts=[]
for action in (a.get("intent") or {}).get("actions",[]):
    k=action["target"];poses=[relative_pose(t,k) for t in transforms] if graphs else []
    if not poses or any(x is None for x in poses):
        action_receipts.append({"target":k,"kind":action["kind"],"status":"unmeasured"});continue
    relative=[np.linalg.solve(poses[0],m) for m in poses]
    angle=[];scales=[]
    for m in relative:
        u,s,v=np.linalg.svd(m[:3,:3]);rot=u@v
        angle.append(float(Rotation.from_matrix(rot).magnitude()))
        scales.append(float(np.linalg.norm(s-1)))
    action_receipts.append({"target":k,"kind":action["kind"],"relative_rotation_max":max(angle),"relative_scale_max":max(scales),"relative_translation_max":max(float(np.linalg.norm(m[:3,3])) for m in relative),"status":"measured","interpretation":"Advisory parent-relative transform, not scientific motion completeness"})
out={"action_receipts":action_receipts,"waypoint_receipts":a.get("proposed_waypoint_receipts",[]),"phases":len(samples),"phase_grid_verified":phase_ok,"geometry_preserved":bool(a.get("geometry_definitions_preserved")) and rest_ok,"typed_runtime":typed,"ai_executable_motion_code":a.get("ai_executable_motion_code"),"visible_motion":bool(r.get("checks",{}).get("visible_3d_motion")),"transforms":changes,"motion_intent":a.get("intent"),"error":r.get("error"),"scientific_certification":False}
(p/"code-motion-audit.json").write_text(json.dumps(out,indent=2));print(json.dumps(out))
if not (phase_ok and out["geometry_preserved"] and typed and out["ai_executable_motion_code"] is False and out["visible_motion"]):raise SystemExit("Deterministic code motion not demonstrated")
