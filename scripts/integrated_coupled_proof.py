"""Controlled coupled nonlinear two-interface fixture. No PDF or AI claims."""
import json,math
from pathlib import Path
from app.structural_scene3d import Blueprint,Graph
from app.scientific_feature_ledger import compile_plan,assert_locked
from app.cad_feature_tree import compile_cad_parts
from app.source_feature_compiler import calibrate_metric_scale
from app.dimensioned_linear_solver import integrate_linear_state
from app.assembly_safety import solve_prismatic_displacement
from app.library_code_motion import compile_code_motion,bind_solved_motion_tracks
from app.library_structural import geometry_contract_candidate,geometry_repair_candidate
OUT=Path("integrated-construction-proof")
pins=json.loads(Path("integration-pins.json").read_text())
scale=calibrate_metric_scale([{"id":"width","a":[0,0],"b":[30,0],"distance_m":3,"evidence":"Controlled metric reference"},{"id":"depth","a":[0,0],"b":[0,20],"distance_m":2,"evidence":"Controlled metric reference"}])
assert scale["metres_per_page_point"] is not None
q=scale["metres_per_page_point"]
components=[];parts=[];features=[]
for label,x,color in (("a",-2.1,"#c88139"),("b",2.1,"#4278b5")):
    guide="guide_"+label;pin="pin_"+label
    components.extend([{"id":guide,"name":"Guide "+label,"function":"Fixed sliding guide","system_id":"s","source_basis":"Controlled explicit assembly","connects_to":[pin]},{"id":pin,"name":"Pin "+label,"function":"Axially moving body","system_id":"s","source_basis":"Controlled explicit assembly"}])
    outline=[[p*q for p in r] for r in [[-15,-10],[15,-10],[15,5],[10,10],[-15,10]]]
    plate={"features":[{"id":"profile","op":"extrude_profile","profile":outline,"height":.6},{"id":"tool","op":"frustum","radius_bottom":.7,"radius_top":.7,"height":2,"segments":12},{"id":"bore","op":"subtract","inputs":["profile","tool"]}],"roots":["bore"],"color":"#7697ac"}
    shaft={"features":[{"id":"body","op":"frustum","radius_bottom":.45,"radius_top":.45,"height":1.8,"segments":12}],"roots":["body"],"color":color}
    parts.extend([{"id":guide,"parent_id":None,"local_offset":[x,0,0],"cad_tree":plate},{"id":pin,"parent_id":None,"local_offset":[x,0,0],"cad_tree":shaft}])
    features.append({"id":"motion_"+label,"owners":[pin],"kind":"motion","requirement":"Follow explicit coupled state displacement","page":1,"evidence":"Controlled declared nonlinear state coupling","basis":"inferred_illustrative","operation":"not_applicable"})
plan=Blueprint.model_validate({"systems":[{"id":"s","name":"Coupled fixture","function":"Two constrained translations with conserved sum","parent_system_id":None}],"components":components,"missing_if_omitted_critique":["Both guides stay fixed; the two pins move together according to one state model."]})
plan,ledger=compile_plan(plan,{"features":features},{1})
(graph,proposals),cad=geometry_contract_candidate(json.dumps({"parts":parts,"steps":[{"title":"Coupled nonlinear state transfer","narration":"Controlled mathematical displacement example; not a PDF-derived physical law."}]}))
assert not proposals and len(cad)>=4
# A repair proposed for one part must not replace already compiled valid CAD.
import copy
original={"parts":copy.deepcopy(parts),"steps":[{"title":"Coupled nonlinear state transfer","narration":"Controlled mathematical displacement example; not a PDF-derived physical law."}]}
broken=copy.deepcopy(original)
broken["parts"][-1]["cad_tree"]["roots"]=["missing_root"]
repair=copy.deepcopy(original)
repair["parts"][0].pop("cad_tree")
repair["parts"][0]["shapes"]=[{"kind":"box","size":[1,1,1]}]
(repaired,_),repair_notes=geometry_repair_candidate(json.dumps(repair),{"raw_responses":[json.dumps(broken)]})
assert repaired==graph,"Scoped CAD repair altered valid geometry"
assert any("preserved_compiled_feature" in n for n in repair_notes)
(OUT/"scoped-cad-repair.json").write_text(json.dumps({"notes":repair_notes,"graph_equal_to_intended":True,"scope":"Controlled targeted repair"},indent=2))
L=[1,0,0,0,0,0,0];R=[1,0,-1,0,0,0,0];K=[-1,0,-1,0,0,0,0]
system={"states":[{"id":"a","dimension":L,"initial_si":.6},{"id":"b","dimension":L,"initial_si":0}],"rates":[{"state":k,"constant_dimension":R,"constant_si":0,"evidence":"Controlled coupled rate","terms":[]} for k in ("a","b")],"duration_seconds":1,"substeps_per_phase":2}
terms=[{"state":k,"powers":{"a":2},"coefficient_si":c,"dimension":K,"evidence":"Controlled quadratic transfer"} for k,c in (("a",-2),("b",2))]
solution=integrate_linear_state(system,nonlinear_terms=terms)
tracks={k:[] for k in ("a","b")}
for row in solution["phases"]:
    a,b=(row["values_si"][k] for k in ("a","b"))
    assert abs(a-.6/(1+1.2*row["time_seconds"]))<1e-8 and abs(a+b-.6)<1e-10
    for k,value in (("a",a-.6),("b",b)):
        r=solve_prismatic_displacement([0,0,0],[0,value,0],[0,1,0])
        assert r["translation"] is not None
        tracks[k].append(r["translation"])
bound=bind_solved_motion_tracks(solution,[{"target":"pin_"+k,"state":k,"kind":"translate","factor":1,"axis":[0,1,0],"tolerance":.001,"evidence":"Controlled explicitly declared scene-unit conversion"} for k in ("a","b")],[20,40,60])
trajectory=bound["trajectory"]
assert bound["actions"] is not None
assert all(math.dist(x,y)<1e-10 for k in ("a","b") for x,y in zip(tracks[k],bound["expected_tracks"]["pin_"+k]))
intent={"actions":bound["actions"],"assumptions":["Controlled illustrative nonlinear state transfer with conserved sum, not an inferred physical device."]}
lesson,audit,behavior,binding,final_plan,final_graph=compile_code_motion(plan,graph,intent)
assert final_graph==graph and final_plan==plan and audit["geometry_definitions_preserved"]
assert_locked(ledger)
(OUT/"coupled.json").write_text(json.dumps({"lesson":{"world_code":lesson["world_code"]}},indent=2))
expected=json.loads((OUT/"expected-contracts.json").read_text());expected["coupled"]=[]
(OUT/"expected-contracts.json").write_text(json.dumps(expected))
(OUT/"coupled-report.json").write_text(json.dumps({"pins":pins,"metric_scale":scale,"cad_receipts":cad,"solution":solution,"expected_tracks":tracks,"trajectory":trajectory,"ledger":ledger,"scope":"Controlled explicit nonlinear coupled motion; no automatic source inference","scientific_certification":False},indent=2))
print("Coupled fixture compiled",trajectory["key_count"],"common keyframes")
