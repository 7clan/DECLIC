import json,copy,pytest
from test_library_structural import fixture
from app.library_code_motion import compile_code_motion
def motion():
    return {"actions":[{"kind":"hinge","target":"object","params":{"local_axis":[0,0,1],"keyframes":[{"at":0,"value":0},{"at":1,"value":1}]}}]}
def test_locked_geometry_and_no_executable_motion():
    plan,graph,_,_=fixture()
    lesson,audit,model,_=compile_code_motion(plan,graph,motion())
    data=json.loads(lesson["world_code"][len("return api.assembleGraph("):-2])
    assert data["parts"][0]["module_code"]==graph.parts[0].module_code
    assert data["motion_code"]=="" and data["behavior"]
    assert audit["geometry_definitions_preserved"] and not audit["ai_executable_motion_code"]
    assert model.constraints[0].type=="phase_hinge"
@pytest.mark.parametrize("mode",["code","unknown","duplicate","state","constant"])
def test_invalid_motion_data(mode):
    plan,graph,_,_=fixture();raw=motion()
    if mode=="code":raw["motion_code"]="throw Error()"
    elif mode=="unknown":raw["actions"][0]["target"]="not_a_part"
    elif mode=="duplicate":raw["actions"].append(copy.deepcopy(raw["actions"][0]))
    elif mode=="state":raw["actions"][0]["params"]["state_var_id"]="unknown"
    else:raw["actions"][0]["params"]["keyframes"][1]["value"]=0
    with pytest.raises(ValueError):compile_code_motion(plan,graph,raw)
