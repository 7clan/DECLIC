"""Controlled cross-branch integration proof. Explicit fixture, not AI generation.
Every imported experimental module is pinned to a recorded immutable SHA.
No production merge, source-specific rule, fallback animation or certification.
"""
import json,hashlib,math
from pathlib import Path
from app.structural_scene3d import Blueprint,Graph
from app.scientific_feature_ledger import compile_plan,measure_progress,assert_locked
from app.cad_feature_tree import compile_cad_parts,compile_tree
from app.dimensioned_linear_solver import solve_independent_load_series
from app.assembly_safety import solve_anchor_translations
from app.source_feature_compiler import reconstruct_affine_landmarks,audit_heldout_reprojection
from app.library_code_motion import compile_code_motion
OUT=Path("integrated-construction-proof");OUT.mkdir(exist_ok=True)
pins=json.loads(Path("integration-pins.json").read_text())
# Explicit calibrated projections of a known controlled fixture landmark.
views=[{"id":"front","projection":[[1,0,0],[0,1,0]],"offset":[0,0]},{"id":"side","projection":[[0,0,1],[0,1,0]],"offset":[0,0]},{"id":"top","projection":[[1,0,0],[0,0,1]],"offset":[0,0]}]
obs=[{"landmark":"base_origin","view":"front","point":[0,0]},{"landmark":"base_origin","view":"side","point":[0,0]}]
recon=reconstruct_affine_landmarks(views[:2],obs)
heldout=audit_heldout_reprojection(recon,views,[{"landmark":"base_origin","view":"top","point":[0,0]}])
assert heldout["rows"][0]["status"]=="matches_heldout_projection"
fixed=recon["landmarks"][0]["point"]
placement=solve_anchor_translations([{"id":"base","fixed_origin":fixed},{"id":"slider"}],[{"a":"base","b":"slider","offset_a":[0,0,0],"offset_b":[0,0,0],"evidence":"Controlled initial coaxial alignment"}])
assert placement["status"]=="solved_declared_translation_constraints"
plan=Blueprint.model_validate({"systems":[{"id":"s","name":"Controlled fixture","function":"Illustrate a plate and sliding pin","parent_system_id":None}],"components":[{"id":"base","name":"Bored plate","function":"Fixed guide","system_id":"s","source_basis":"Explicit controlled fixture","connects_to":["slider"]},{"id":"slider","name":"Sliding pin","function":"Moves through guide opening","system_id":"s","source_basis":"Explicit controlled fixture"}],"missing_if_omitted_critique":["The guide must retain a genuine opening and the pin remains coaxial."]})
raw={"features":[{"id":"bore","owners":["base"],"kind":"geometry","requirement":"True through hole in plate","page":1,"evidence":"Explicit controlled geometry specification","basis":"inferred_illustrative","operation":"custom_module"},{"id":"pin","owners":["slider"],"kind":"geometry","requirement":"Separate coaxial sliding pin","page":1,"evidence":"Explicit controlled geometry specification","basis":"inferred_illustrative","operation":"custom_module"},{"id":"translate","owners":["slider"],"kind":"motion","requirement":"Translate along guide axis","page":1,"evidence":"Explicit controlled load displacement relation","basis":"inferred_illustrative","operation":"not_applicable"}]}
plan,ledger=compile_plan(plan,raw,{1})
plate={"features":[{"id":"block","op":"box","size":[3,3,.6]},{"id":"tool","op":"frustum","radius_bottom":.7,"radius_top":.7,"height":2,"segments":12},{"id":"bore","op":"subtract","inputs":["block","tool"]}],"roots":["bore"],"color":"#7395ad"}
pin={"features":[{"id":"body","op":"frustum","radius_bottom":.45,"radius_top":.45,"height":1.8,"segments":12}],"roots":["body"],"color":"#d99332"}
model={"parts":[{"id":k,"parent_id":None,"local_offset":placement["positions"][k],"cad_tree":tree} for k,tree in (("base",plate),("slider",pin))],"steps":[{"title":"Controlled guide and pin","narration":"Explicit axial displacement; illustrative dimensions, not a PDF-derived model."}]}
# CAD coordinates Z-up become scene Y-up; both owners share the same frame.
expanded,cad=compile_cad_parts(model)
graph=Graph.model_validate(expanded)
topology=compile_tree({k:v for k,v in plate.items() if k!="color"})["roots"]["bore"]
assert topology["topology"]["components"][0]["genus_if_closed_orientable_manifold"]==1
assert topology["orientation"]["status"]=="consistent_positive_winding"
# Linear displacement u=F/k. Explicit fixture units; 1 scene unit per metre.
L=[1,0,0,0,0,0,0];F=[1,1,-2,0,0,0,0];K=[0,1,-2,0,0,0,0]
system={"variables":[{"id":"u","dimension":L}],"equations":[{"id":"load","dimension":F,"evidence":"Controlled F=k*u","terms":[{"variable":"u","coefficient_si":10,"dimension":K}],"rhs_si":0}]}
loads=[i/80*6 for i in range(81)]
solution=solve_independent_load_series(system,{"load":loads})
values=[r["values_si"]["u"] for r in solution["phases"]]
assert max(abs(v-.6*i/80) for i,v in enumerate(values))<1e-10
intent={"actions":[{"kind":"translate","target":"slider","params":{"easing":"linear","keyframes":[{"at":0,"value":[0,values[0],0]},{"at":1,"value":[0,values[-1],0]}]}}],"assumptions":["Controlled linear quasi-static displacement, not automatically inferred physics."]}
lesson,audit,behavior,binding,final_plan,final_graph=compile_code_motion(plan,graph,intent)
assert final_graph==graph and final_plan==plan and audit["geometry_definitions_preserved"]
assert_locked(ledger)
progress=measure_progress(ledger,final_graph)
(OUT/"fixture.json").write_text(json.dumps({"lesson":{"world_code":lesson["world_code"]}},indent=2))
(OUT/"expected-contracts.json").write_text(json.dumps({"fixture":[]}))
(OUT/"integration-report.json").write_text(json.dumps({"pins":pins,"fixture_scope":"hand-authored controlled inputs, not autonomous PDF generation","source_projection":recon,"heldout":heldout,"placement":placement,"cad_receipts":cad,"bore_topology":topology["topology"],"bore_winding":topology["orientation"],"state_solution":solution,"motion_audit":audit,"ledger":ledger,"progress":progress,"scientific_certification":False},indent=2))
print("Controlled integrated fixture compiled",len(lesson["world_code"]), "characters")
