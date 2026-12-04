"""Compare automatically extracted constraints to actual 81-phase poses.
A passed execution is not a source-semantic or visual certification."""
import json,sys
from pathlib import Path
import numpy as np
from app.rigid_assembly_validation import connection_errors
from app.declarative_rigid import pose
def main(folder):
    p=folder/"results.json"
    r=json.loads(p.read_text()) if p.exists() else {}
    lib=r.get("scientific_library") or {}
    auto=lib.get("automatic_relationships") or (lib.get("geometry_audit") or {}).get("automatic_relationships") or {}
    samples=r.get("scene_phase_samples") or []
    out={"status":auto.get("status","not_reached"),"pipeline":lib.get("pipeline"),"recording_error":r.get("error"),"phase_count":len(samples),"scientific_certification":False,"visual_review_pending":True}
    if auto.get("status")=="compiled":
        a=auto["audit"];target=a["solved_poses"];errs={};pe=0.;se=0.;fixed=0.;modes=True
        for i,s in enumerate(samples):
            g=s["graph"];modes=modes and g.get("motion_mode")=="declarative_rigid_pose_tracks" and abs(s["progress"]-i/80)<1e-8
            actual={t["id"]:t for t in g["transforms"]}
            for k,t in actual.items():
                x,q=pose(t);y,v=pose(target[i][k])
                pe=max(pe,float(np.linalg.norm(x-y)),float((q.inv()*v).magnitude()))
                se=max(se,float(max(abs(np.asarray(t["scale"])-1))))
            for k,v in connection_errors(actual,a["connections"]).items():errs[k]=max(errs.get(k,0),v)
        out.update(joint_max_separations=errs,max_pose_error=pe,max_scale_error=se,source_span_validation=a["source_span_validation"],geometry_preserved=a["geometry_preserved"],automatic_solver_execution_verified=len(samples)==81 and modes and bool(errs) and max(errs.values())<1e-5 and pe<1e-5 and se<1e-7 and bool(r.get("checks",{}).get("visible_3d_motion")))
    else:out["automatic_solver_execution_verified"]=False
    (folder/"automatic-relationship-audit.json").write_text(json.dumps(out,indent=2))
    print(json.dumps(out))
    if not out["automatic_solver_execution_verified"]:raise SystemExit("Automatic rigid solve not demonstrated (unsupported is not solver success)")
if __name__=="__main__":main(Path(sys.argv[1]))
