import copy,json
import numpy as np
import pytest
from app.automatic_rigid_relationships import Plan,compile_relationships
from app.structural_scene3d import Blueprint,Graph

def fixture():
    bp=Blueprint.model_validate({"systems":[{"id":"s","name":"s","function":"test","parent_system_id":None}],"components":[{"id":k,"name":k,"function":"rigid test","system_id":"s","source_basis":"fixture"} for k in ["base","rod"]],"missing_if_omitted_critique":["both"]})
    g=Graph.model_validate({"parts":[{"id":"base","parent_id":None,"local_offset":[0,0,0],"module_code":"group.add(api.cylinder([0,0,0],[1,0,0],.1,0x123456));"},{"id":"rod","parent_id":"base","local_offset":[0,0,0],"module_code":"group.add(api.cylinder([0,0,0],[2,0,0],.1,0x123456));"}],"steps":[{"title":"test","narration":"Illustrative motion"}]})
    measured={"status":"measured","rest_frames":[{"id":k,"matrix_world":np.eye(4).flatten(order="F").tolist()} for k in ["base","rod"]],"anchors":[],"measured_spans":[{"id":"base","a":[0,0,0],"b":[1,0,0]},{"id":"rod","a":[0,0,0],"b":[2,0,0]}]}
    e=lambda k,i,end:{"kind":"measured_span_end","body":k,"span_index":i,"end":end}
    evidence={"page":1,"basis":"test source"}
    d={"mode":"rigid_kinematics","reason":"illustrative test","fixed_bodies":["base"],"joints":[{"id":"h","kind":"hinge","a":e("base",0,"a"),"b":e("rod",1,"a"),"axis_a":[0,0,1],"axis_b":[0,0,1],"driver":[{"p":0,"radians":0},{"p":1,"radians":1}],"evidence":evidence}],"source_spans":[{"a":e("rod",1,"a"),"b":e("rod",1,"b"),"source_length":2,"source_unit":"m","scene_units_per_source_unit":1,"evidence":evidence}]}
    return bp,g,measured,d,[{"page":0}]

def test_typed_relationships_compile_without_geometry_change():
    b,g,m,d,s=fixture()
    lesson,audit=compile_relationships(b,g,m,Plan.model_validate(d),s)
    payload=json.loads(lesson["world_code"][len("return api.assembleGraph("):-2])
    assert payload["motion_mode"]=="declarative_rigid_pose_tracks"
    assert len(payload["declarative_pose_tracks"]["rod"])==81
    assert payload["parts"][1]["module_code"]==g.parts[1].module_code
    assert audit["phase_count"]==81 and max(audit["joint_max_separations"].values())<1e-7
    assert audit["source_span_validation"][0]["matches"]

@pytest.mark.parametrize("defect",["dimension","owner","page","no_driver","unsupported"])
def test_reject_unjustified_relationships(defect):
    b,g,m,d,s=fixture()
    if defect=="dimension":d["source_spans"][0]["source_length"]=3
    elif defect=="owner":d["joints"][0]["b"]["span_index"]=0
    elif defect=="page":d["joints"][0]["evidence"]["page"]=9
    elif defect=="no_driver":d["joints"][0]["driver"]=[]
    else:d["mode"]="unsupported"
    with pytest.raises(ValueError):compile_relationships(b,g,m,Plan.model_validate(d),s)
