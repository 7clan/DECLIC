"""Independent audit of actual mesh transforms in a known rigid-motion benchmark.

No scene generation, topic routing, or physical behavior implementation.
The benchmark supplies expected tracks and its explicit physical constraints.
The renderer measurements are evidence, not an author-provided motion plan.
"""
import json,sys,math
from pathlib import Path
import numpy as np

def rotation(m):
    a=m[:3,:3]
    scales=np.linalg.norm(a,axis=0)
    if np.any(scales<1e-12):raise ValueError("Degenerate mesh transform")
    return a/scales,scales

def angle(a,b):
    return float(np.arccos(np.clip(np.dot(a,b),-1,1)))

def read_meshes(receipts):
    rows={}
    for i,frame in enumerate(receipts):
        assert abs(frame["progress"]-i/80)<1e-8
        if frame["graph"].get("truncated"):raise ValueError("Incomplete mesh inspection")
        for m in frame["graph"]["transforms"]:
            # Inspection annotation lines and invisible helpers are not bodies.
            if m.get("vertices",0)<3 or not m.get("visible") or not m.get("local_bounds"):continue
            rows.setdefault(m["id"],[]).append(m)
    return {k:v for k,v in rows.items() if len(v)==len(receipts)}

def audit(receipts,angle_track,translation_track):
    assert len(receipts)==len(angle_track)==len(translation_track)==81
    theta=np.asarray(angle_track,float)-angle_track[0]
    x=np.asarray(translation_track,float)-translation_track[0]
    bodies=[]
    for key,rows in read_meshes(receipts).items():
        matrices=np.array([np.array(r["matrix_world"]).reshape(4,4,order="F") for r in rows])
        rr,ss=zip(*(rotation(m) for m in matrices));rr=np.array(rr);ss=np.array(ss)
        pos=matrices[:,:3,3];travel=pos-pos[0]
        rest=rows[0]["local_bounds"];extent=np.array(rest["max"])-np.array(rest["min"])
        relative=rr@rr[0].T
        angles=np.arccos(np.clip((np.trace(relative,axis1=1,axis2=2)-1)/2,-1,1))
        bodies.append({"id":key,"name":rows[0]["name"],"rows":rows,"rotation":rr,"scale":ss,"pos":pos,"travel":travel,"extent":extent,"angle_error":float(np.max(np.abs(angles-np.abs(theta)))),"rotation_span":float(max(angles)),"translation_span":float(max(np.linalg.norm(travel,axis=1)))})
    rotating=[];translating=[]
    for b in bodies:
        if b["angle_error"]<.02 and b["translation_span"]<1e-5:
            # For this benchmark the rotating body is a thin disk. Infer its
            # physical face normal from measured local geometry, not its name.
            dims=np.sort(b["extent"])
            if dims[0]<=0 or dims[0]>.65*dims[1]:continue
            j=int(np.argmin(b["extent"]))
            normals=b["rotation"][:,:,j]
            tilt=max(angle(normals[0],n) for n in normals)
            scale_error=float(np.max(np.abs(b["scale"]-b["scale"][0])))
            orthogonality=float(np.max(np.abs(b["rotation"].transpose(0,2,1)@b["rotation"]-np.eye(3))))
            rotating.append({"id":b["id"],"name":b["name"],"angle_error_rad":b["angle_error"],"face_normal_tilt_rad":tilt,"scale_error":scale_error,"orthogonality_error":orthogonality,"axis":normals[0].tolist(),"passed":bool(tilt<.02 and scale_error<1e-6 and orthogonality<1e-6)})
        if b["rotation_span"]<.02 and max(abs(x))>1e-8:
            i=int(np.argmax(abs(x)));direction=b["travel"][i]/x[i]
            residual=float(np.max(np.linalg.norm(b["travel"]-x[:,None]*direction,axis=1)))
            scale=float(np.linalg.norm(direction))
            scale_error=float(np.max(np.abs(b["scale"]-b["scale"][0])))
            if residual<1e-4 and abs(scale-1)<.01:
                translating.append({"id":b["id"],"name":b["name"],"translation_error_m":residual,"display_scale_m_per_m":scale,"rotation_span_rad":b["rotation_span"],"scale_error":scale_error,"direction":(direction/scale).tolist(),"passed":bool(scale_error<1e-6)})
    # The disk normal must be perpendicular to rack travel. A passing
    # rotation angle about the wrong world axis is insufficient.
    pairs=[]
    for r in rotating:
        for t in translating:
            perpendicular=float(abs(np.dot(r["axis"],t["direction"])))
            pairs.append({"rotating_mesh":r["id"],"translating_mesh":t["id"],"axis_travel_dot":perpendicular,"passed":bool(r["passed"] and t["passed"] and perpendicular<.02)})
    return {"status":"passed" if any(p["passed"] for p in pairs) else "rejected","scope":"Measured fixed-axis and translation kinematics only. Does not certify tooth profile, clearance or meshing.","mesh_count":len(bodies),"rotating_candidates":rotating,"translating_candidates":translating,"pairs":pairs}

def main():
    root=Path(sys.argv[1])
    response=json.loads((root/"revised-response.json").read_text())
    tracks=response["scientific_library"]["workspace"]["tracks"]
    receipts=json.loads((root/"causality/phase-receipts.json").read_text())
    report=audit(receipts,tracks["pinion_angle"],tracks["rack_displacement"])
    (root/"rigid-motion-audit.json").write_text(json.dumps(report,indent=2,allow_nan=False))
    print(json.dumps(report),flush=True)
    if report["status"]!="passed":raise SystemExit(1)
if __name__=="__main__":main()
