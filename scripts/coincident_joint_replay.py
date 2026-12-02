"""Exact Run 70 attempt 2 schema replay; no new dynamic solve."""
import hashlib,json,sys,zipfile
from pydantic import ValidationError
from app.spatial_interfaces import BehaviorProposal
from app.structural_scene3d import Graph,anchor_inventory
from app.coincident_joints import normalize_pin_observations,pin_geometry_guidance
path=sys.argv[1];digest=hashlib.sha256(open(path,"rb").read()).hexdigest()
assert digest=="4dbd46076c5a4ec93d55109e7d5f499fc949f9806e2e2fa1cceaabcddce528eb"
with zipfile.ZipFile(path) as z:
    read=lambda n:json.loads(z.read(n))
    raw=read("original-physics-planner-raw.json")
    graph=Graph.model_validate(read("original/original-construction.json"))
    frames=read("original-rest-frames.json")
try:BehaviorProposal.model_validate(raw)
except ValidationError as e:
    assert [list(x["loc"]) for x in e.errors()]==[["constraints",2,"two_anchor_connection","params"],["constraints",3,"two_anchor_connection","params"]]
else:raise AssertionError("Historical failure did not reproduce")
anchors=anchor_inventory(graph)
fixed,rows=normalize_pin_observations(raw,anchors)
assert {r["constraint_id"] for r in rows}=={"rod_crank_join","rod_piston_join"}
assert {k:v for k,v in raw.items() if k!="constraints"}=={k:v for k,v in fixed.items() if k!="constraints"}
assert raw["constraints"][:2]+raw["constraints"][4:]==fixed["constraints"][:2]+fixed["constraints"][4:]
assert BehaviorProposal.model_validate(fixed)
guidance=pin_geometry_guidance(fixed,anchors,frames)
bridge=guidance["bridge_candidates"][0]
assert bridge["local_endpoints"]==[[0.,0.,0.],[0.,.8,0.]] and bridge["local_span"]==.8
assert bridge["external_anchor_ids"]==["crank_journal","piston_wrist_pin"] and not bridge["matching_bridge_ids"]
print(json.dumps({"archive_sha256":digest,"real_ai_calls":0,"normalized":rows,"schema_valid":True,"unrelated_items_preserved":True,"geometry_guidance":guidance,"new_physics_solve":False,"external_joint_closure_verified":False},indent=2))
