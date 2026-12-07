import json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from app.assembly_safety import audit_solid_overlap
OUT=Path("integrated-construction-proof")
prefix="return api.assembleGraph("
code=json.loads((OUT/"coupled.json").read_text())["lesson"]["world_code"]
parts=json.loads(code[len(prefix):-2])["parts"]
meshes={}
for p in parts:
    c=p["module_code"]
    assert c.startswith("api.indexedMesh(") and c.endswith(");")
    v,f,_=json.loads("["+c[len("api.indexedMesh("):-2]+"]")
    meshes[p["id"]]={"vertices":v,"triangles":f}
def matrix(r):
    m=np.eye(4);m[:3,:3]=Rotation.from_quat(r["quaternion"]).as_matrix()@np.diag(r["scale"]);m[:3,3]=r["position"];return m
rows=[]
samples=json.loads((OUT/"coupled/scene-samples.json").read_text());assert len(samples)==81
for i,s in enumerate(samples):
    assert abs(s["progress"]-i/80)<1e-8
    by={r["id"]:r for r in s["graph"]["transforms"]}
    for a,b in (("guide_a","pin_a"),("guide_b","pin_b")):
        r=audit_solid_overlap(meshes[a],meshes[b],matrix(by[a]),matrix(by[b]))
        rows.append({"phase":i/80,"pair":[a,b],**r})
# Deliberately displace a pin sideways into the plate for a positive control.
by={r["id"]:r for r in samples[0]["graph"]["transforms"]}
m=matrix(by["pin_a"]);m[0,3]+=.5
control=audit_solid_overlap(meshes["guide_a"],meshes["pin_a"],matrix(by["guide_a"]),m)
report={"rows":rows,"max_overlap_volume":max(r["intersection_volume"] for r in rows),"positive_control":control,"scope":"Closed exported CAD solids transformed using actual browser measurements; sampled overlap, not continuous collision/contact or clearance","scientific_certification":False}
(OUT/"solid-overlap-report.json").write_text(json.dumps(report,indent=2))
print(report["max_overlap_volume"],control)
assert all(r["status"]=="no_positive_overlap_above_tolerance" for r in rows)
assert control["status"]=="positive_solid_overlap"
