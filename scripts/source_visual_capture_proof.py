"""Actual worker screenshot test of a subject-independent controlled scene."""
import hashlib,base64,json
from pathlib import Path
from scripts.studio3d_rest_inspection import inspect_assembled_world
from app.structural_scene3d import Graph,Blueprint,assemble_payload
p=Blueprint.model_validate({"systems":[{"id":"s","name":"fixture","function":"renderer capture","parent_system_id":None}],"components":[{"id":"obj","name":"Fixture","function":"numerical render test","source_basis":"controlled fixture","system_id":"s"}],"missing_if_omitted_critique":["fixture required"]})
g=Graph.model_validate({"parts":[{"id":"obj","parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"ellipsoid","radii":[1,2,.5],"color":"#44aa99"}]}],"steps":[{"title":"Test","narration":"Geometry test"}]})
observed=inspect_assembled_world(assemble_payload(p,g)["world_code"],inspection_only=False,capture=True)
im=observed["review_image"];raw=base64.b64decode(im["data"])
assert raw.startswith(b"\x89PNG") and hashlib.sha256(raw).hexdigest()==im["sha256"]
assert observed["inventory"][0]["meshes"]==1
Path("studio3d-proof/source-visual-capture.json").write_text(json.dumps({"status":"captured","sha256":im["sha256"],"bytes":len(raw),"mesh_count":1}))
