"""Controlled asymmetric closed-solid construction, not a source reconstruction."""
import json, math
from pathlib import Path
from app.cad_feature_tree import compile_tree,cad_capability_menu
from app.structural_scene3d import Blueprint
from app.library_structural import geometry_contract_candidate
from app.library_code_motion import compile_code_motion
OUT=Path("integrated-construction-proof")
rings=[{"z":z,"profile":[[cx+rx*math.cos(2*math.pi*i/12),cy+ry*math.sin(2*math.pi*i/12)] for i in range(12)]} for z,cx,cy,rx,ry in [(-1,0,0,.35,.45),(-.4,-.15,.1,.9,.6),(.3,.1,.2,1,.7),(1,.4,-.1,.35,.3)]]
tree={"features":[{"id":"body","op":"loft_sections","sections":rings}],"roots":["body"],"color":"#7299a9"}
assert any(x["op"]=="loft_sections" and x["required_fields"]==["sections"] for x in cad_capability_menu())
mesh=compile_tree({k:v for k,v in tree.items() if k!="color"})["roots"]["body"]
assert mesh["orientation"]["status"]=="consistent_positive_winding"
plan=Blueprint.model_validate({"systems":[{"id":"s","name":"Asymmetric solid","function":"Controlled varying cross-section body","parent_system_id":None}],"components":[{"id":"body","name":"Asymmetric body","function":"Rotates around declared axis","system_id":"s","source_basis":"Controlled explicit geometric sections"}],"missing_if_omitted_critique":["The varying sections and asymmetry must be preserved."]})
raw={"parts":[{"id":"body","local_offset":[0,0,0],"parent_id":None,"cad_tree":tree}],"steps":[{"title":"Varying cross section","narration":"Controlled asymmetric geometric solid and explicit axial rotation."}]}
(graph,proposals),receipt=geometry_contract_candidate(json.dumps(raw))
assert not proposals and receipt
intent={"actions":[{"kind":"hinge","target":"body","params":{"local_axis":[0,1,0],"local_pivot":[0,0,0],"easing":"linear","keyframes":[{"at":0,"value":0},{"at":1,"value":2*math.pi}]}}],"assumptions":["Explicit controlled rotation, not inferred anatomy."]}
lesson,audit,behavior,binding,final_plan,final_graph=compile_code_motion(plan,graph,intent)
assert final_graph==graph and audit["geometry_definitions_preserved"]
(OUT/"loft.json").write_text(json.dumps({"lesson":{"world_code":lesson["world_code"]}}))
expected=json.loads((OUT/"expected-contracts.json").read_text());expected["loft"]=[]
(OUT/"expected-contracts.json").write_text(json.dumps(expected))
(OUT/"loft-report.json").write_text(json.dumps({"cad_receipts":receipt,"mesh":mesh,"scope":"Controlled asymmetric solid through actual planner parser; no autonomous source inference","scientific_certification":False},indent=2))


# Matched high-resolution alternative: identical declared elliptical sections,
# deterministic tessellation in browser, no embedded triangle arrays.
tree={"features":[{"id":"body","op":"elliptic_loft","sections":[[-1,0,0,.35,.45],[-.4,-.15,.1,.9,.6],[.3,.1,.2,1,.7],[1,.4,-.1,.35,.3]],"segments":64,"subdivisions":6}],"roots":["body"],"color":"#7299a9"}
raw["parts"][0]["cad_tree"]=tree
(graph,proposals),receipt=geometry_contract_candidate(json.dumps(raw))
assert not proposals and graph.parts[0].module_code.startswith("api.ellipticLoft(")
assert len(graph.parts[0].module_code)<250
mesh=compile_tree({k:v for k,v in tree.items() if k!="color"})["roots"]["body"]
assert mesh["orientation"]["status"]=="consistent_positive_winding"
lesson,audit,behavior,binding,final_plan,final_graph=compile_code_motion(plan,graph,intent)
assert final_graph==graph and audit["geometry_definitions_preserved"]
(OUT/"loft_dense.json").write_text(json.dumps({"lesson":{"world_code":lesson["world_code"]}}))
expected["loft_dense"]=[];(OUT/"expected-contracts.json").write_text(json.dumps(expected))
(OUT/"loft-dense-report.json").write_text(json.dumps({"cad_receipts":receipt,"mesh":mesh,"scope":"Matched explicit elliptical sections, interpolated linearly, high angular resolution; not anatomy","scientific_certification":False},indent=2))


# Matched section data, angular resolution, camera and motion; only interpolation differs.
tree["features"][0]["op"]="elliptic_loft_smooth"
(graph,proposals),receipt=geometry_contract_candidate(json.dumps(raw))
assert not proposals and graph.parts[0].module_code.startswith("api.ellipticLoftSmooth(")
mesh=compile_tree({k:v for k,v in tree.items() if k!="color"})["roots"]["body"]
assert mesh["orientation"]["status"]=="consistent_positive_winding"
lesson,audit,behavior,binding,final_plan,final_graph=compile_code_motion(plan,graph,intent)
assert final_graph==graph and audit["geometry_definitions_preserved"]
(OUT/"loft_smooth.json").write_text(json.dumps({"lesson":{"world_code":lesson["world_code"]}}))
expected["loft_smooth"]=[];(OUT/"expected-contracts.json").write_text(json.dumps(expected))
(OUT/"loft-smooth-report.json").write_text(json.dumps({"cad_receipts":receipt,"mesh":mesh,"scope":"Matched explicit section data and resolution, optional cubic parameter interpolation, not anatomy","scientific_certification":False},indent=2))
