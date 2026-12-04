"""Audit actual worker samples from hybrid, not library-owned motion."""
import json,math,sys
from pathlib import Path

def main(folder):
    p=folder/"results.json"
    if not p.exists():raise SystemExit("No recording report")
    report=json.loads(p.read_text());lib=report.get("scientific_library") or {};samples=report.get("scene_phase_samples") or []
    a=lib.get("motion_audit") or {};graphs=[s["graph"] for s in samples]
    inv=[g.get("inventory") for g in graphs];rests=[g.get("rest_frames") for g in graphs]
    physical={x["id"] for x in (lib.get("blueprint") or {}).get("components",[]) if x.get("kind")=="physical"}
    transforms=[{r["id"]:r for r in g.get("transforms",[])} for g in graphs]
    phase_ok=len(samples)==81 and all(abs(s["progress"]-i/80)<1e-8 for i,s in enumerate(samples))
    geometry_ok=bool(graphs) and all(i==inv[0] for i in inv) and all(r==rests[0] for r in rests)
    runtime_mode=bool(graphs) and all(g.get("motion_mode")=="ai_authored_transform_only" and g.get("behavior") is None for g in graphs)
    moving=[]
    if transforms:
        for cid in sorted(physical):
            if not all(cid in f for f in transforms):continue
            first=transforms[0][cid]
            translation=max(math.dist(f[cid]["position"],first["position"]) for f in transforms)
            angle=max(2*math.acos(min(1,abs(sum(x*y for x,y in zip(f[cid]["quaternion"],first["quaternion"]))))) for f in transforms)
            scale=max(math.dist(f[cid]["scale"],first["scale"]) for f in transforms)
            moving.append({"id":cid,"translation":translation,"rotation_radians":angle,"scale_change":scale})
    calls=graphs[0].get("geometry_capabilities",[]) if graphs else []
    result={"phase_count":len(samples),"geometry_definitions_preserved":a.get("geometry_definitions_preserved",False),"geometry_inventory_and_rest_frames_unchanged":geometry_ok,"library_motion_bypassed":runtime_mode and a.get("library_motion_enabled") is False,"geometry_helper_invocations":sum(sum(r["calls"].values()) for r in calls),"geometry_helper_receipts":calls,"physical_component_transforms":moving,"visible_motion":bool(report.get("checks",{}).get("visible_3d_motion")),"recording_error":report.get("error"),"scientific_certification":False}
    (folder/"hybrid-motion-audit.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
    if not (phase_ok and geometry_ok and result["geometry_definitions_preserved"] and result["library_motion_bypassed"] and result["visible_motion"]):raise SystemExit("Hybrid execution not demonstrated")
if __name__=="__main__":main(Path(sys.argv[1]))
