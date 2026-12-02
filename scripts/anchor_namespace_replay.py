"""Zero-AI replay of the exact archived constructor anchor collision."""
import hashlib,json,sys,zipfile
from app.structural_scene3d import Graph,anchor_inventory,normalize_duplicate_anchors
path=sys.argv[1]
digest=hashlib.sha256(open(path,"rb").read()).hexdigest()
assert digest=="f616037ce2f1594bb3b14e5d494b05f921f6ecb72e7c73fd196194c4bed95065"
with zipfile.ZipFile(path) as z:
    raw=json.loads(z.read(next(n for n in z.namelist() if n.endswith("original-classified-graph.json"))))
graph=Graph.model_validate(raw)
try:anchor_inventory(graph)
except ValueError as e:assert str(e)=="Duplicate spatial anchor IDs"
else:raise AssertionError("Archived collision not reproduced")
fixed,audit=normalize_duplicate_anchors(graph)
assert audit["geometry_and_points_preserved"] and audit["renamed_count"]==2
assert {r["canonical_id"] for r in audit["anchor_namespaces"]["valve_stem"]}=={"intake_valve__valve_stem","exhaust_valve__valve_stem"}
assert len(anchor_inventory(fixed))==audit["anchor_count"]
assert normalize_duplicate_anchors(fixed)[0]==fixed
print(json.dumps({"archive_sha256":digest,"real_ai_calls":0,"before":"Duplicate spatial anchor IDs","after":audit,
 "physics_verified":False},indent=2))
