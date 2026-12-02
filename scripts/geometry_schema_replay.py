"""Exact historical raw graph replay; synthetic values test schema recovery only."""
import copy,hashlib,json,sys,zipfile
from pydantic import ValidationError
from app.structural_scene3d import Graph,geometry_schema_isolation,apply_geometry_schema_patch,normalize_duplicate_anchors,anchor_inventory
path=sys.argv[1]
digest=hashlib.sha256(open(path,"rb").read()).hexdigest()
assert digest=="68871ac8b49b08fd83906d0fb2de10f86d7ea5fcaf9ec5525b659b17e8b1e16a"
with zipfile.ZipFile(path) as z:
    raw=json.loads(z.read("construction-raw.json"))
try:Graph.model_validate(raw)
except ValidationError as e:
    assert [tuple(x["loc"]) for x in e.errors()]==[("parts",9,"shapes",0),("parts",10,"shapes",0)]
else:raise AssertionError("Original schema failure not reproduced")
initial=geometry_schema_isolation(raw)
assert len(initial["valid_part_ids"])==9 and len(initial["pending"])==2 and not initial["blocking"]
assert {s["component_id"] for s in initial["pending"]}=={"valve_spring_intake","valve_spring_exhaust"}
edits=[]
for slot in initial["pending"]:
    assert slot["editable_fields"]==["inner_radius"] and slot["item"]=={"kind":"hollowCylinder","radius":.15,"height":.3}
    edits.append({"repair_key":slot["repair_key"],"item":{**slot["item"],"inner_radius":.1},
        "justification":"Synthetic test-only dimension, not independently established by the source"})
fixed,audit=apply_geometry_schema_patch(raw,{"edits":edits})
assert len(audit["accepted"])==2 and not audit["rejected"] and audit["preserved_valid_part_count"]==9
assert not audit["after"]["pending"] and not audit["after"]["blocking"]
expected=copy.deepcopy(raw)
for slot in initial["pending"]:expected["parts"][slot["part_index"]]["shapes"][slot["shape_index"]]["inner_radius"]=.1
assert fixed==expected
validated=Graph.model_validate(fixed)
normalized,namespace=normalize_duplicate_anchors(validated)
assert len(anchor_inventory(normalized))==namespace["anchor_count"]
print(json.dumps({"archive_sha256":digest,"real_ai_calls":0,"initial":initial,"merge":audit,
    "full_graph_valid":True,"anchor_namespace_audit":namespace,"fixture_dimensions_not_scientifically_verified":True,
    "physics_verified":False},indent=2))
