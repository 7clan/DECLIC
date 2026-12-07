"""Check actual browser world transforms against the independent solved fixture.
No pixel-motion or workflow-success proxy for a physical measurement.
"""
import json,math
from pathlib import Path
from app.scientific_feature_ledger import runtime_evidence_inventory
out=Path("integrated-construction-proof")
report=json.loads((out/"integration-report.json").read_text())
samples=json.loads((out/"fixture/scene-samples.json").read_text())
values=[r["values_si"]["u"] for r in report["state_solution"]["phases"]]
assert len(samples)==len(values)==81
def quat_error(a,b):
    if len(a)!=4 or len(b)!=4 or any(not math.isfinite(x) for x in a+b):raise ValueError("Invalid quaternion")
    na,nb=math.hypot(*a),math.hypot(*b)
    if min(na,nb)<1e-12:raise ValueError("Zero quaternion")
    return 2*math.acos(min(1.,abs(sum(x*y for x,y in zip(a,b))/(na*nb))))
def frame(sample):
    rows=sample["graph"]["transforms"];by={r["id"]:r for r in rows}
    assert len(by)==len(rows)
    for k in ("base","slider"):
        r=by[k]
        assert len(r["position"])==3 and len(r["scale"])==3 and all(math.isfinite(x) for x in r["position"]+r["scale"])
    return by
rest=frame(samples[0])
rel0=[x-y for x,y in zip(rest["slider"]["position"],rest["base"]["position"])]
track=[];interface=[];detail=[]
for i,s in enumerate(samples):
    assert abs(s["progress"]-i/80)<=1e-8
    f=frame(s);base,slider=f["base"],f["slider"]
    delta=[x-y-z for x,y,z in zip(slider["position"],base["position"],rel0)]
    axial_error=math.dist(delta,[0,values[i],0])
    lateral_error=math.hypot(delta[0],delta[2])
    fixed_error=math.dist(base["position"],rest["base"]["position"])
    angular=max(quat_error(f[k]["quaternion"],rest[k]["quaternion"]) for k in ("base","slider"))
    scale=max(math.dist(f[k]["scale"],rest[k]["scale"]) for k in ("base","slider"))
    # Normalize the angular and dimensionless scale deviations using explicit
    # fixture tolerances rather than treating unlike dimensions as additive.
    ratio=max(lateral_error/1e-6,fixed_error/1e-6,angular/1e-6,scale/1e-6)
    track.append({"phase":i/80,"error":axial_error})
    interface.append({"phase":i/80,"error":ratio})
    detail.append({"phase":i/80,"solver_y":values[i],"measured_delta":delta,"axial_position_error":axial_error,"lateral_drift":lateral_error,"guide_translation_error":fixed_error,"orientation_error_rad":angular,"scale_error":scale})
receipts=[{"check_id":"solver_displacement","tolerance":.001001,"samples":track},{"check_id":"fixed_coaxial_guide","tolerance":1.,"samples":interface}]
bound=runtime_evidence_inventory(report["ledger"],{"feature:translate":"solver_displacement","relationship:base:slider":"fixed_coaxial_guide"},receipts)
result={"scope":"Controlled numerical trajectory and explicit guide interface; not contact, collision, or autonomous PDF validation","rows":detail,"feature_evidence":bound,"receipts":receipts,"scientific_certification":False}
(out/"runtime-measurement-report.json").write_text(json.dumps(result,indent=2))
print(json.dumps({"max_position_error":max(r["error"] for r in track),"max_normalized_interface_error":max(r["error"] for r in interface),"feature_evidence":bound},indent=2))
assert all(r["status"]=="measured_declared_check_matches" for r in bound["rows"])
