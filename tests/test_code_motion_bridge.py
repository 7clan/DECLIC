import pytest
from app.library_code_motion import compile_code_motion
from app.structural_scene3d import Blueprint,Graph
def fixture():
    rows=[("a",[0,0,0],[{"id":"aa","local_point":[0,0,0]}]),("b",[0,1,0],[{"id":"bb","local_point":[0,0,0]}]),("link",[0,0,0],[])]
    p=Blueprint.model_validate({"systems":[{"id":"s","name":"test","function":"test","parent_system_id":None}],"components":[{"id":i,"name":i,"function":"test","system_id":"s","source_basis":"controlled fixture"} for i,_,_ in rows],"missing_if_omitted_critique":["parts"]})
    g=Graph.model_validate({"parts":[{"id":i,"parent_id":None,"local_offset":o,"shapes":[{"kind":"box","size":[1,1,1]}],"named_anchors":a} for i,o,a in rows],"steps":[{"title":"test","narration":"controlled test"}]})
    return p,g
def test_bridge():
    p,g=fixture();raw={"actions":[{"kind":"bridge","target":"link","params":{"anchor_a_id":"aa","anchor_b_id":"bb","local_endpoint_a":[0,0,0],"local_endpoint_b":[0,1,0],"stretch_mode":"rigid"}}]}
    _,a,m,_,_,_=compile_code_motion(p,g,raw);assert a["geometry_definitions_preserved"] and m.constraints[0].type=="two_anchor_connection"
    raw["actions"][0]["params"]["anchor_b_id"]="absent"
    with pytest.raises(ValueError):compile_code_motion(p,g,raw)
def test_deform():
    p,g=fixture();raw={"actions":[{"kind":"deform","target":"link","params":{"inputs":["lesson_phase"],"expression":"0.1*lesson_phase*y*y","displacement_axis":[1,0,0],"max_displacement":1}}]}
    _,a,m,_,_,_=compile_code_motion(p,g,raw);assert a["geometry_definitions_preserved"] and m.constraints[0].type=="spatial_expression"


def test_all_executable_motion_operations_are_advertised():
    from app.library_code_motion import MotionIntent,motion_capability_menu,MOTION_GUIDANCE
    mapping=MotionIntent.model_json_schema()["properties"]["actions"]["items"]["discriminator"]["mapping"]
    assert set(mapping)==set(MOTION_GUIDANCE)
    menu=motion_capability_menu()
    assert {line.split(":",1)[0] for line in menu.splitlines()}==set(mapping)
    assert "bridge:" in menu and "deform:" in menu
