"""Independent browser transform checks for the coupled fixture."""
import json,math
from pathlib import Path
from app.scientific_feature_ledger import runtime_evidence_inventory
out=Path("integrated-construction-proof")
report=json.loads((out/"coupled-report.json").read_text())
samples=json.loads((out/"coupled/scene-samples.json").read_text())
assert len(samples)==81
def frame(s):
    rows=s["graph"]["transforms"];by={r["id"]:r for r in rows};assert len(rows)==len(by)
    for k in ("guide_a","guide_b","pin_a","pin_b"):
        r=by[k]
        assert len(r["position"])==len(r["scale"])==3 and len(r["quaternion"])==4
        assert all(math.isfinite(x) for x in r["position"]+r["scale"]+r["quaternion"])
    return by
def rotation_error(a,b):
    n=math.hypot(*a)*math.hypot(*b)
    assert n>1e-12
    return 2*math.acos(min(1.,abs(sum(x*y for x,y in zip(a,b))/n)))
rest=frame(samples[0]);rows=[];series={k:[] for k in ("motion_a","motion_b","interface_a","interface_b","conserved_sum")}
for i,s in enumerate(samples):
    assert abs(s["progress"]-i/80)<=1e-8
    now=frame(s);delta={}
    for k in ("a","b"):
        g,p="guide_"+k,"pin_"+k
        delta[k]=[(a-b)-(c-d) for a,b,c,d in zip(now[p]["position"],now[g]["position"],rest[p]["position"],rest[g]["position"])]
        error=math.dist(delta[k],report["expected_tracks"][k][i])
        drift=max(math.hypot(delta[k][0],delta[k][2]),math.dist(now[g]["position"],rest[g]["position"]))
        angular=max(rotation_error(now[j]["quaternion"],rest[j]["quaternion"]) for j in (g,p))
        scale=max(math.dist(now[j]["scale"],rest[j]["scale"]) for j in (g,p))
        series["motion_"+k].append({"phase":i/80,"error":error})
        series["interface_"+k].append({"phase":i/80,"error":max(drift,angular,scale)})
    total=abs(delta["a"][1]+delta["b"][1])
    series["conserved_sum"].append({"phase":i/80,"error":total})
    rows.append({"phase":i/80,"actual_displacements":delta,"expected_displacements":{k:report["expected_tracks"][k][i] for k in delta},"conserved_sum_error":total})
tolerances={"motion_a":.001001,"motion_b":.001001,"interface_a":1e-6,"interface_b":1e-6,"conserved_sum":1e-6}
receipts=[{"check_id":k,"tolerance":tolerances[k],"samples":v} for k,v in series.items()]
bound=runtime_evidence_inventory(report["ledger"],{"feature:motion_a":"motion_a","feature:motion_b":"motion_b","relationship:guide_a:pin_a":"interface_a","relationship:guide_b:pin_b":"interface_b"},receipts)
errors={k:max(r["error"] for r in v) for k,v in series.items()}
result={"scope":"Explicit mathematical fixture only; not autonomous scientific interpretation or collision validation","rows":rows,"max_errors":errors,"feature_evidence":bound,"receipts":receipts,"scientific_certification":False}
(out/"coupled-runtime-report.json").write_text(json.dumps(result,indent=2))
print(json.dumps({"errors":errors,"feature_evidence":bound},indent=2))
assert all(errors[k]<=v for k,v in tolerances.items())
assert all(r["status"]=="measured_declared_check_matches" for r in bound["rows"])
