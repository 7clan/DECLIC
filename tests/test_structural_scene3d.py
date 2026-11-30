import pytest
from app.structural_scene3d import Blueprint,Graph,assemble_payload
def plan():
    return Blueprint.model_validate({"systems":[{"id":"system","name":"System","function":"Move","parent_system_id":None}],"components":[{"id":"base","name":"Base","function":"Support","system_id":"system","parent_id":None,"source_basis":"Reference"},{"id":"moving","name":"Moving","function":"Move","system_id":"system","parent_id":"base","source_basis":"Reference"}],"missing_if_omitted_critique":["Without the support the mechanism is incomplete"]})
def graph():
    return Graph.model_validate({"parts":[{"id":"moving","parent_id":"base","local_offset":[0,0,0],"shapes":[{"kind":"sphere"}]},{"id":"base","parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"box"}]}],"steps":[{"title":"Movement","narration":"A moving object"}]})
def test_exact_coverage_and_parent_order():
    raw=assemble_payload(plan(),graph())
    assert raw["world_code"].index('"id":"base"')<raw["world_code"].index('"id":"moving"')
    assert raw["world_code"].startswith("return api.assembleGraph(")
def test_missing_component_rejected():
    g=graph();g.parts.pop()
    with pytest.raises(ValueError,match="exactly once"):assemble_payload(plan(),g)
def test_cycle_and_invalid_geometry():
    g=graph();g.parts[0].shapes=[]
    with pytest.raises(ValueError,match="no geometry"):assemble_payload(plan(),g)
    g=graph();g.parts[1].attachment={"target_id":"moving"} # use validated object instead
    from app.structural_scene3d import Attachment
    g.parts[1].attachment=Attachment(target_id="moving",face="top")
    with pytest.raises(ValueError,match="cyclic"):assemble_payload(plan(),g)
