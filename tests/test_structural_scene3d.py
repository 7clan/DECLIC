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
    g=graph()
    from app.structural_scene3d import Attachment
    g.parts[1].attachment=Attachment(target_id="moving",face="top")
    with pytest.raises(ValueError,match="cyclic"):assemble_payload(plan(),g)


def test_source_mapping_audit_is_advisory_and_reports_gaps():
    from app.structural_scene3d import Critique,mapping_diagnostics
    critique=Critique.model_validate({"feature_mapping":[{"source_page":2,"source_feature":"support","source_location":"figure bottom","component_ids":["base"],"status":"matched","render_evidence":"front p=.5","proposed_fix":""},{"source_page":3,"source_feature":"connector","source_location":"figure center","component_ids":[],"status":"missing","render_evidence":"not visible in any angle","proposed_fix":"add connector"},{"source_page":99,"source_feature":"unknown","source_location":"unverified","component_ids":["invented"],"status":"unverifiable","render_evidence":"no evidence","proposed_fix":""}],"findings":[],"revised_blueprint":plan().model_dump()})
    d=mapping_diagnostics(plan(),critique,[2,3])
    assert d["unreviewed_physical_ids"]==["moving"]
    assert d["unknown_component_ids"]==["invented"]
    assert d["invalid_source_pages"]==[99]
    assert d["unresolved_features"]==["connector","unknown"]


def test_yield_distinguishes_id_coverage_parent_and_geometry():
    from app.structural_scene3d import assembly_yield
    g=graph();g.parts[0].parent_id=None
    m=assembly_yield(plan(),g)
    assert m["component_id_yield"]==1
    assert m["parent_mismatch_ids"]==["moving"]
    assert m["runtime_instantiation"] is None
    g.parts.pop(0)
    m=assembly_yield(plan(),g)
    assert m["component_id_yield"]==.5
    assert m["physical_specification_yield"]==.5
    assert m["missing_ids"]==["moving"]
