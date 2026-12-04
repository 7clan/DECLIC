import pytest
from app.structural_scene3d import Blueprint,Graph,anchor_inventory
from app.spatial_compatibility import namespace_anchors,fill_empty_parts,compile_spatial_contract,spatial_diagnostics

def fixture():
    plan=Blueprint.model_validate({"systems":[{"id":"s","name":"S","function":"support","parent_system_id":None}],"components":[{"id":k,"name":k,"function":"part","source_basis":"source","system_id":"s"} for k in ("one","two")],"missing_if_omitted_critique":["both"]})
    graph=Graph.model_validate({"parts":[{"id":"one","parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"box"}],"named_anchors":[{"id":"axis","local_point":[1,2,3]}]},{"id":"two","parent_id":"one","local_offset":[1,0,0],"named_anchors":[{"id":"axis","local_point":[0,0,0]}]}],"steps":[{"title":"Step","narration":"A scene"}]})
    return plan,graph

def test_owner_scoped_ids_keep_coordinates_and_geometry():
    p,g=fixture()
    fixed,edits=namespace_anchors(g)
    assert len(edits)==2 and len(anchor_inventory(fixed))==2
    for a,b in zip(g.parts,fixed.parts):
        assert a.model_dump(exclude={"named_anchors"})==b.model_dump(exclude={"named_anchors"})
        assert a.named_anchors[0].local_point==b.named_anchors[0].local_point
    again,changes=namespace_anchors(fixed)
    assert again==fixed and changes==[]

def test_fill_only_empty_physical_parts():
    p,g=fixture()
    fixed,_=namespace_anchors(g)
    filled,report=fill_empty_parts(p,fixed,{"geometry_fills":[{"component_id":"one","shapes":[{"kind":"sphere"}],"justification":"invalid overwrite"},{"component_id":"two","shapes":[{"kind":"sphere"}],"justification":"illustrative source form"}]})
    assert filled.parts[0]==fixed.parts[0]
    assert filled.parts[1].model_dump(exclude={"shapes","module_code"})==fixed.parts[1].model_dump(exclude={"shapes","module_code"})
    assert report["remaining_empty_ids"]==[]
    assert len(report["rejected"])==1
    assert compile_spatial_contract(p,filled)[0]["world_code"]

def test_ambiguous_same_owner_rejected():
    p,g=fixture()
    data=g.model_dump(mode="json");data["parts"][0]["named_anchors"].append({"id":"axis","local_point":[3,2,1]})
    with pytest.raises(ValueError,match="Ambiguous"):namespace_anchors(Graph.model_validate(data))

def test_existing_motion_not_rewritten():
    p,g=fixture()
    with pytest.raises(ValueError,match="precede motion"):namespace_anchors(g.model_copy(update={"motion_code":"parts.one.position.x=p;"}))
