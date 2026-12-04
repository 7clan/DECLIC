"""Independent four-bar source oracle and generic observed anchor diagnostics.
Test-only; never feeds equations, geometry, or motion into AI generation.
Source: ME 470 Final Project Analysis, 4 bar linkage, page 1.
"""
import json,math,sys
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation

def oracle():
    # Source inches: fixed ground d, input crank a, coupler b, rocker c.
    d,a,b,c=8.,5.,8.,6.
    ground_a=np.array([0.,0.]);ground_b=np.array([d,0.])
    rows=[]
    for i in range(81):
        theta=2*math.pi*i/80
        A=np.array([a*math.cos(theta),a*math.sin(theta)])
        delta=ground_b-A;s=np.linalg.norm(delta)
        along=(b*b-c*c+s*s)/(2*s)
        height=math.sqrt(max(0,b*b-along*along))
        u=delta/s;v=np.array([-u[1],u[0]])
        B=A+along*u+height*v
        errors=[abs(np.linalg.norm(A-ground_a)-a),abs(np.linalg.norm(B-A)-b),abs(np.linalg.norm(B-ground_b)-c)]
        rows.append({"phase":i/80,"input_angle_rad":theta,"A_inches":A.tolist(),"B_inches":B.tolist(),"coupler_angle_rad":math.atan2(*(B-A)[::-1]),"rocker_angle_rad":math.atan2(*(B-ground_b)[::-1]),"max_length_residual_inches":max(errors)})
    return {"lengths_inches":{"ground":d,"crank":a,"coupler":b,"rocker":c},"assembly_branch":"positive oriented circle intersection; illustrated upper branch","phase_count":81,"maximum_reference_residual_inches":max(r["max_length_residual_inches"] for r in rows),"samples":rows}

def observed(report):
    lib=report.get("scientific_library") or {}
    anchors=[(p["id"],a["id"],a["local_point"]) for p in (lib.get("graph") or {}).get("parts",[]) for a in p.get("named_anchors",[])]
    samples=report.get("scene_phase_samples") or []
    frames=[]
    for s in samples:
        by={t["id"]:t for t in s.get("graph",{}).get("transforms",[])}
        world={}
        for owner,aid,point in anchors:
            if owner not in by:continue
            t=by[owner]
            world[(owner,aid)]=np.asarray(t["position"])+Rotation.from_quat(t["quaternion"]).apply(np.asarray(point)*np.asarray(t["scale"]))
        frames.append(world)
    if len(frames)!=81 or not frames[0]:
        return {"status":"insufficient actual transforms or anchors","phase_count":len(frames),"anchor_count":len(anchors),"scientific_certification":False}
    keys=sorted(set.intersection(*(set(f) for f in frames)))
    span=max([float(np.linalg.norm(frames[0][a]-frames[0][b])) for a in keys for b in keys]+[1e-12])
    rows=[];same=[]
    for i,a in enumerate(keys):
        for b in keys[i+1:]:
            distances=[float(np.linalg.norm(f[a]-f[b])) for f in frames]
            row={"a":a,"b":b,"initial_scene_distance":distances[0],"max_scene_distance":max(distances),"max_normalized_distance":max(distances)/span,"distance_variation":max(distances)-min(distances)}
            if a[0]!=b[0] and distances[0]<=span*1e-5:rows.append(row)
            if a[0]==b[0] and distances[0]>span*1e-5:same.append(row)
    return {"status":"observed anchor candidates; review source roles manually","phase_count":len(frames),"anchor_count":len(keys),"initial_anchor_span_scene_units":span,"initially_coincident_cross_component_pairs":rows,"within_component_anchor_distances":same,"note":"Initially coincident anchors may be accidental or omit intended interfaces. No automatic source-role mapping or scientific pass inferred. Rotations use sampled world pose and scale; no shear verification.","scientific_certification":False}

if __name__=="__main__":
    folder=Path(sys.argv[1]);folder.mkdir(parents=True,exist_ok=True)
    reference=oracle()
    assert reference["maximum_reference_residual_inches"]<1e-10
    (folder/"fourbar-reference.json").write_text(json.dumps(reference,indent=2))
    p=folder/"results.json"
    result=observed(json.loads(p.read_text())) if p.exists() else {"status":"no recording evidence"}
    (folder/"fourbar-observed-connections.json").write_text(json.dumps(result,indent=2))
    print(json.dumps({"reference_max_residual_inches":reference["maximum_reference_residual_inches"],"observed":result}))
