from app.deterministic_scientific_engine import compile_intent
import pytest
def fixture():
    def body(i,offset,anchors=[]):
        return {"id":i,"name":i,"function":"controlled geometry","parent":None,"offset":offset,"page":1,"evidence":"controlled test","shapes":[{"kind":"box","size":[1,1,1]}],"anchors":anchors}
    return {"title":"bridge fixture","explanation":"controlled test","assumptions":["illustrative"],"bodies":[body("a",[0,0,0],[{"id":"aa","local_point":[0,0,0]}]),body("b",[0,1,0],[{"id":"bb","local_point":[0,0,0]}]),body("link",[0,0,0])],"actions":[{"kind":"bridge","target":"link","params":{"anchor_a_id":"aa","anchor_b_id":"bb","local_endpoint_a":[0,0,0],"local_endpoint_b":[0,1,0],"stretch_mode":"rigid"}}]}
def test_bridge():
    d=fixture();r=compile_intent(d,{1});assert r["behavior"]["constraints"][0]["type"]=="two_anchor_connection"
    d["actions"][0]["params"]["anchor_b_id"]="absent"
    with pytest.raises(ValueError):compile_intent(d,{1})
def test_deform():
    d=fixture();d["actions"]=[{"kind":"deform","target":"link","params":{"inputs":["lesson_phase"],"expression":"0.1*lesson_phase*y*y","displacement_axis":[1,0,0],"max_displacement":1}}]
    r=compile_intent(d,{1});assert r["behavior"]["constraints"][0]["type"]=="spatial_expression"


def test_all_executable_motion_operations_are_advertised():
    from app.deterministic_scientific_engine import SceneIntent,motion_capability_menu,MOTION_GUIDANCE
    mapping=SceneIntent.model_json_schema()["properties"]["actions"]["items"]["discriminator"]["mapping"]
    assert set(mapping)==set(MOTION_GUIDANCE)
    menu=motion_capability_menu()
    assert {line.split(":",1)[0] for line in menu.splitlines()}==set(mapping)
    assert "bridge:" in menu and "deform:" in menu
