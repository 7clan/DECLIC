import pytest
from app.relationship_first import compile_layout,audit_layout
from app.structural_scene3d import Blueprint,Graph

def scene():
    p=Blueprint.model_validate({"systems":[{"id":"s","name":"system","function":"support","parent_system_id":None}],"components":[{"id":k,"name":k,"function":"part","source_basis":"source","system_id":"s","connects_to":[v]} for k,v in [("a","b"),("b","a")]],"missing_if_omitted_critique":["both"]})
    g=Graph.model_validate({"parts":[{"id":k,"parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"box"}]} for k in ["a","b"]],"steps":[{"title":"step","narration":"scene"}]})
    d={"assembly_description":"a connected assembly","interfaces":[{"first":"a","second":"b","relation":"coincident","source_basis":"figure","description":"common point","provenance":"illustrative","world_point":[0,0,0],"tolerance":.05}]}
    return p,g,d

def test_shared_identity_is_stable_and_not_a_guessed_joint():
    p,g,d=scene();c=compile_layout(p,d)
    d["interfaces"][0].update(first="b",second="a")
    assert compile_layout(p,d)["interfaces"][0]["ports"]==c["interfaces"][0]["ports"]
    d["interfaces"][0].update(relation="functional_only",world_point=None,tolerance=None)
    assert audit_layout(compile_layout(p,d),g,{})["declared_contacts"]==0

def test_requires_complete_classification_and_provenance():
    p,g,d=scene()
    with pytest.raises(ValueError):compile_layout(p,{"assembly_description":"a","interfaces":[]})
    d["interfaces"][0]["provenance"]="unknown"
    with pytest.raises(ValueError):compile_layout(p,d)

def test_measured_gap_and_missing_ports():
    p,g,d=scene();c=compile_layout(p,d);ports=c["interfaces"][0]["ports"]
    anchors=[{"component_id":x["owner"],"id":x["anchor_id"],"world_point":[0,0,0],"local_point":[0,0,0]} for x in ports]
    frames=[{"id":k,"local_bounds":{"min":[-.5]*3,"max":[.5]*3}} for k in ["a","b"]]
    assert audit_layout(c,g,{"anchors":anchors,"rest_frames":frames})["within_tolerance"]==1
    anchors[1]["world_point"]=[.2,0,0]
    assert audit_layout(c,g,{"anchors":anchors,"rest_frames":frames})["within_tolerance"]==0
    assert audit_layout(c,g,{})["missing_ports"]==1
