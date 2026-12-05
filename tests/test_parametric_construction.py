import math,pytest
from app.structural_scene3d import Blueprint,Graph
from app.parametric_construction import compile_program
from app.port_translation_solver import solve_ports

def blueprint():
    return Blueprint.model_validate({"systems":[{"id":"s","name":"System","function":"support","parent_system_id":None}],"components":[{"id":k,"name":k,"function":"part","source_basis":"source","system_id":"s"} for k in ("a","b")],"missing_if_omitted_critique":["both"]})
def program():
    return {"parts":[{"id":"a","operations":[{"op":"extrude","color":"#777777","outline":[[0,0],[3,0],[3,2],[0,2]],"holes":[[[1,.5],[1,1.5],[2,1.5],[2,.5]]],"depth":.2}]},{"id":"b","parent_id":"a","local_offset":[3,0,0],"operations":[{"op":"loft","color":"#557788","sections":[{"y":0,"radii":[1,.8],"inner_radii":[.5,.3]},{"y":2,"center":[.5,0],"radii":[.8,.6],"inner_radii":[.4,.2]}]}]}],"fixed_ids":["a"],"steps":[{"title":"Test","narration":"A generic construction"}]}
def test_typed_compilation_and_determinism():
    p=blueprint();raw=program();g,r=compile_program(p,raw)
    assert r["operations"]=={"extrude":1,"loft":1}
    assert "api.extrude" in g.parts[0].module_code and "api.loft" in g.parts[1].module_code
    assert compile_program(p,raw)==(g,r)
    raw["parts"][1]["operations"][0]["sections"][1]["y"]=-1
    with pytest.raises(ValueError):compile_program(p,raw)
def test_code_not_allowed_and_coverage_required():
    p=blueprint();raw=program()
    raw["parts"][0]["module_code"]="unexpected"
    with pytest.raises(ValueError):compile_program(p,raw)
    raw=program();raw["parts"].pop()
    with pytest.raises(ValueError):compile_program(p,raw)
def matrix(x,y,z,rot=False):
    return ([0,1,0,0,-1,0,0,0,0,0,1,0] if rot else [1,0,0,0,0,1,0,0,0,0,1,0])+[x,y,z,1]
def fixture():
    g,_=compile_program(blueprint(),program())
    g=Graph.model_validate({**g.model_dump(mode="json"),"parts":[{**p.model_dump(mode="json"),"rotation":[0,0,math.pi/2] if p.id=="a" else [0,0,0]} for p in g.parts]})
    contract={"interfaces":[{"id":"joint","relation":"coincident","ports":[{"owner":"a","anchor_id":"pa"},{"owner":"b","anchor_id":"pb"}],"tolerance":.01}]}
    m={"rest_frames":[{"id":"a","matrix_world":matrix(0,0,0,True)},{"id":"b","matrix_world":matrix(0,3,0,True)}],"anchors":[{"component_id":"a","id":"pa","world_point":[0,1,0],"within_local_aabb":True},{"component_id":"b","id":"pb","world_point":[0,3,0],"within_local_aabb":True}]}
    return g,contract,m
def test_solver_preserves_shapes_and_fixed_parent_rotation():
    g,c,m=fixture();out,r=solve_ports(g,c,m,["a"])
    assert r["status"]=="candidate"
    assert out.parts[0]==g.parts[0]
    assert out.parts[1].local_offset==pytest.approx((1,0,0))
    assert out.parts[1].module_code==g.parts[1].module_code
    assert out.parts[1].rotation==g.parts[1].rotation
    assert r["residuals"][0]["predicted_after"]<1e-8
def test_inconsistent_fixed_constraints_not_forced():
    g,c,m=fixture();out,r=solve_ports(g,c,m,["a","b"])
    assert out==g and r["status"]=="inconsistent_constraints"
def test_outside_mesh_port_not_used():
    g,c,m=fixture();m["anchors"][1]["within_local_aabb"]=False
    out,r=solve_ports(g,c,m,["a"])
    assert out==g and r["status"]=="no_eligible_contacts"
