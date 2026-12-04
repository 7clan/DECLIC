"""Fresh direct-equation execution proof; fallback is never solver success."""
import json,sys
from pathlib import Path
import numpy as np
from app.declarative_rigid import pose
p=Path(sys.argv[1]);f=p/"results.json";r=json.loads(f.read_text()) if f.exists() else {}
lib=r.get("scientific_library") or {};a=lib.get("direct_equations") or (lib.get("geometry_audit") or {}).get("direct_equations") or {}
samples=r.get("scene_phase_samples") or []
out={"status":a.get("status","not_reached"),"pipeline":lib.get("pipeline"),"phase_count":len(samples),"recording_error":r.get("error"),"scientific_certification":False,"visual_review_pending":True,"verified":False}
if a.get("status")=="compiled" and len(samples)==81:
    errors=[];valid=True
    for i,(s,target) in enumerate(zip(samples,a["solved_poses"])):
        actual={v["id"]:v for v in s["graph"]["transforms"]}
        valid=valid and set(actual)==set(target) and abs(s["progress"]-i/80)<1e-8
        for k in set(actual)&set(target):
            x,q=pose(actual[k]);y,v=pose(target[k])
            errors.extend([float(np.linalg.norm(x-y)),float((q.inv()*v).magnitude()),float(np.max(abs(np.asarray(actual[k]["scale"])-1)))])
    out.update(max_pose_error=max(errors,default=1),verified=valid and bool(errors) and max(errors)<1e-5 and bool(r.get("checks",{}).get("visible_3d_motion")))
(p/"direct-equations-audit.json").write_text(json.dumps(out,indent=2));print(json.dumps(out))
if not out["verified"]:raise SystemExit("Direct solver not demonstrated; retained candidate is not a solver success")
