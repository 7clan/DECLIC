import pytest
from app.structural_scene3d import Blueprint,Graph
from app.library_component_refinement import patch_component,component_candidates,preserve_interfaces
def sample():
    p=Blueprint.model_validate({"systems":[{"id":"system","name":"System","function":"Move","parent_system_id":None}],"components":[{"id":"base","name":"Base","function":"Support","system_id":"system","connects_to":["moving"],"source_basis":"Reference"},{"id":"moving","name":"Moving","function":"Move","system_id":"system","connects_to":["base"],"source_basis":"Reference"}],"missing_if_omitted_critique":["Support is necessary"]})
    g=Graph.model_validate({"parts":[{"id":"base","parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"box"}]},{"id":"moving","parent_id":"base","local_offset":[1,0,0],"shapes":[{"kind":"sphere"}]}],"steps":[{"title":"Movement","narration":"A moving object"}]})
    return p,g
def test_scoped_patch_preserves_inventory_and_pose():
    p,g=sample()
    assert set(component_candidates(p,g))=={"base","moving"}
    raw={"component_id":"moving","shapes":[{"kind":"box"}],"module_code":"","justification":"Illustrative test replacement"}
    h=patch_component(p,g,"moving",raw)
    assert g.parts[0]==h.parts[0]
    assert g.parts[1].model_dump(exclude={"shapes","module_code"})==h.parts[1].model_dump(exclude={"shapes","module_code"})
    assert g.parts[1].shapes!=h.parts[1].shapes
    with pytest.raises(ValueError):patch_component(p,g,"base",raw)
def test_interface_guard():
    a={"rest_frames":[{"id":"a","matrix_world":[1.]*16,"local_bounds":{"min":[0,0,0],"max":[1,1,1]}}],"anchors":[{"id":"joint","within_local_aabb":True}]}
    import copy
    b=copy.deepcopy(a)
    assert preserve_interfaces(a,b)
    b["rest_frames"][0]["matrix_world"][12]=2
    with pytest.raises(ValueError,match="Rest frame moved"):preserve_interfaces(a,b)
    b=copy.deepcopy(a);b["anchors"][0]["within_local_aabb"]=False
    with pytest.raises(ValueError,match="anchor"):preserve_interfaces(a,b)
