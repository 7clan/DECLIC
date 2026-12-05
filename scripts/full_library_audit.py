"""Independent evidence of actual full-library execution, never scientific certification."""
import json,math,sys
from pathlib import Path
def main(folder):
    p=folder/"results.json"
    if not p.exists():raise SystemExit("No recording report")
    r=json.loads(p.read_text());lib=r.get("scientific_library") or {};ws=lib.get("workspace") or {};samples=r.get("scene_phase_samples") or []
    graphs=[s.get("graph") or {} for s in samples]
    phase_ok=len(samples)==81 and all(abs(s["progress"]-i/80)<1e-8 for i,s in enumerate(samples))
    typed=bool(graphs) and all(g.get("behavior") is not None and g.get("motion_mode")!="ai_authored_transform_only" for g in graphs)
    inventory_ok=bool(graphs) and all(g.get("inventory")==graphs[0].get("inventory") and g.get("rest_frames")==graphs[0].get("rest_frames") for g in graphs)
    calls=graphs[0].get("geometry_capabilities",[]) if graphs else []
    tracks=ws.get("tracks",{});varying=[k for k,v in tracks.items() if v and max(v)-min(v)>1e-12]
    behavior=lib.get("behavior") or {}
    physical={x["id"] for x in (lib.get("blueprint") or {}).get("components",[]) if x.get("kind")=="physical"}
    poses=[{x["id"]:x for x in g.get("transforms",[])} for g in graphs]
    changes=[]
    for k in sorted(physical):
        if not poses or any(k not in f for f in poses):continue
        a=poses[0][k]
        changes.append({"id":k,"translation":max(math.dist(f[k]["position"],a["position"]) for f in poses),"rotation_radians":max(2*math.acos(min(1,abs(sum(x*y for x,y in zip(f[k]["quaternion"],a["quaternion"]))))) for f in poses),"scale_change":max(math.dist(f[k]["scale"],a["scale"]) for f in poses)})
    result={"pipeline":lib.get("pipeline"),"phase_count":len(samples),"phase_grid_verified":phase_ok,"typed_behavior_runtime":typed,"geometry_preserved":inventory_ok,"geometry_helper_receipts":calls,"geometry_helper_invocations":sum(sum(x.get("calls",{}).values()) for x in calls),"numerical_capabilities":ws.get("capabilities",[]),"numerical_receipts":ws.get("receipts",[]),"track_count":len(tracks),"varying_tracks":varying,"state_bindings":lib.get("state_binding_audit"),"behavior_constraint_count":len(behavior.get("constraints",[])),"physical_component_transforms":changes,"visible_motion":bool(r.get("checks",{}).get("visible_3d_motion")),"recording_error":r.get("error"),"scientific_certification":False,"note":"Typed motion, numerical calls, bindings and actual geometry helper usage are separate measurements. Empty numerical plans do not demonstrate numerical library use; an irrelevant law is not required."}
    (folder/"full-library-audit.json").write_text(json.dumps(result,indent=2));print(json.dumps(result))
    if not (phase_ok and typed and inventory_ok and lib.get("pipeline")=="structural_library_v1" and result["visible_motion"]):raise SystemExit("Full typed-library animation not demonstrated")
if __name__=="__main__":main(Path(sys.argv[1]))
