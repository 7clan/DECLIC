import pytest
from app.structural_scene3d import Blueprint,Graph,assemble_payload
def plan():
    return Blueprint.model_validate({"systems":[{"id":"system","name":"System","function":"Move","parent_system_id":None}],"components":[{"id":"base","name":"Base","function":"Support","system_id":"system","connects_to":["moving"],"source_basis":"Reference"},{"id":"moving","name":"Moving","function":"Move","system_id":"system","connects_to":["base"],"source_basis":"Reference"}],"missing_if_omitted_critique":["Without the support the mechanism is incomplete"]})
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
    assert m["spatial_dependency_valid"] is True
    assert assemble_payload(plan(),g)["world_code"]
    assert m["runtime_instantiation"] is None
    g.parts.pop(0)
    m=assembly_yield(plan(),g)
    assert m["component_id_yield"]==.5
    assert m["physical_specification_yield"]==.5
    assert m["missing_ids"]==["moving"]


def test_functional_loop_does_not_require_spatial_parent_loop():
    p=plan()
    assert p.components[0].connects_to==["moving"]
    assert p.components[1].connects_to==["base"]
    g=graph()
    from app.structural_scene3d import Part,assembly_yield
    g.parts.append(Part(id="pivot",helper=True,parent_id="base",local_offset=(0,0,0)))
    g.parts[0].parent_id="pivot"
    raw=assemble_payload(p,g)["world_code"]
    assert raw.index('"id":"base"')<raw.index('"id":"pivot"')<raw.index('"id":"moving"')
    m=assembly_yield(p,g)
    assert m["component_id_yield"]==1
    assert m["spatial_helper_ids"]==["pivot"]
    assert m["undeclared_ids"]==[]
    assert m["spatial_dependency_valid"]

def test_helper_cannot_smuggle_undeclared_geometry_or_replace_declared_part():
    from app.structural_scene3d import Part,Shape
    g=graph()
    g.parts.append(Part(id="extra",helper=True,parent_id=None,local_offset=(0,0,0),shapes=[Shape(kind="box")]))
    with pytest.raises(ValueError,match="empty spatial helper"):assemble_payload(plan(),g)
    g=graph();g.parts[0].helper=True
    with pytest.raises(ValueError,match="replaced with a helper"):assemble_payload(plan(),g)

def test_invalid_functional_interface_is_not_silently_accepted():
    p=plan().model_dump()
    p["components"][0]["connects_to"]=["unknown"]
    with pytest.raises(ValueError,match="functional connection"):Blueprint.model_validate(p)

def test_spatial_cycle_still_fails():
    g=graph();g.parts[1].parent_id="moving"
    with pytest.raises(ValueError,match="cyclic"):assemble_payload(plan(),g)


def test_missing_repair_preserves_existing():
    from app.structural_scene3d import MissingPartsPatch,Part,merge_missing_parts,assembly_yield
    g=graph();moving=g.parts.pop(0)
    g.motion_code="parts.base.rotation.y=p"
    before=g.model_dump()
    moving.parent_id="pivot"
    patch=MissingPartsPatch(missing_parts=[moving],auxiliary_pivots=[Part(id="pivot",helper=True,parent_id="base",local_offset=(0,0,0))])
    repaired=merge_missing_parts(plan(),g,patch)
    assert g.model_dump()==before
    assert repaired.parts[0].model_dump()==before["parts"][0]
    assert repaired.motion_code==g.motion_code
    assert repaired.steps==g.steps
    assert assembly_yield(plan(),repaired)["component_id_yield"]==1
    assert assemble_payload(plan(),repaired)["world_code"]

def test_repair_rejects_existing_id():
    from app.structural_scene3d import MissingPartsPatch,merge_missing_parts
    g=graph();g.parts.pop(0)
    with pytest.raises(ValueError,match="overwrite"):
        merge_missing_parts(plan(),g,MissingPartsPatch(missing_parts=[g.parts[0]]))

def test_repair_rejects_nonempty_pivot():
    from app.structural_scene3d import MissingPartsPatch,Part,Shape,merge_missing_parts
    g=graph();moving=g.parts.pop(0)
    patch=MissingPartsPatch(missing_parts=[moving],auxiliary_pivots=[Part(id="pivot",helper=True,parent_id=None,local_offset=(0,0,0),shapes=[Shape(kind="box")])])
    with pytest.raises(ValueError,match="empty transform"):
        merge_missing_parts(plan(),g,patch)

def test_repair_rejects_invalid_reference():
    from app.structural_scene3d import MissingPartsPatch,merge_missing_parts
    g=graph();moving=g.parts.pop(0);moving.parent_id="unknown"
    with pytest.raises(ValueError,match="invalid spatial reference"):
        merge_missing_parts(plan(),g,MissingPartsPatch(missing_parts=[moving]))


def test_constructor_discovery_appends_without_mutating_spatial_graph():
    from app.structural_scene3d import Blueprint,Graph,Discovery,promote_discoveries,assemble_payload,assembly_yield
    original=Blueprint.model_validate({"systems":[{"id":"system","name":"System","function":"Support","parent_system_id":None}],"components":[{"id":"body","name":"Body","function":"Main body","system_id":"system","source_basis":"Source"}],"missing_if_omitted_critique":["Support needed"]})
    graph=Graph.model_validate({"parts":[{"id":"body","parent_id":"mount","local_offset":[0,0,0],"shapes":[{"kind":"box"}]},{"id":"mount","parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"box"}]}],"steps":[{"title":"Support","narration":"Support"}]})
    discovery=Discovery(id="mount",name="Mount",function="Supports body",system_id="system",connects_to=["body"],source_basis="Inferred from geometry",justification="Provides required support")
    before=graph.model_dump()
    reconciled=promote_discoveries(original,graph,[discovery])
    assert graph.model_dump()==before
    assert len(original.components)==1
    assert reconciled.components[0]==original.components[0]
    assert reconciled.components[-1].origin=="constructor_discovered"
    assert assembly_yield(reconciled,graph)["undeclared_ids"]==[]
    assert "mount" in assemble_payload(reconciled,graph)["world_code"]
    for bad in [discovery.model_copy(update={"connects_to":["mount"]}),discovery.model_copy(update={"system_id":"unknown"}),discovery.model_copy(update={"id":"body"})]:
        with pytest.raises(ValueError):promote_discoveries(original,graph,[bad])
    with pytest.raises(ValueError):promote_discoveries(original,graph,[])
    graph.parts[1].shapes=[]
    with pytest.raises(ValueError,match="no geometry"):promote_discoveries(original,graph,[discovery])

def test_critic_cannot_relabel_provenance():
    from app.structural_scene3d import Blueprint,preserve_provenance
    b=Blueprint.model_validate({"systems":[{"id":"s","name":"System","function":"Support","parent_system_id":None}],"components":[{"id":"a","name":"Body","function":"Support","system_id":"s","source_basis":"Source","origin":"constructor_discovered","justification":"Required support"}],"missing_if_omitted_critique":["Support needed"]})
    revised=b.model_copy(deep=True)
    revised.components[0].origin="blueprint";revised.components[0].justification=""
    restored=preserve_provenance(b,revised)
    assert restored.components[0].origin=="constructor_discovered"
    assert restored.components[0].justification=="Required support"


def test_empty_geometry_fill_preserves_all_locked_fields_and_valid_siblings():
    from app.structural_scene3d import assembly_yield,EmptyGeometryPatch,merge_empty_geometry
    g=graph();g.parts[0].shapes=[];g.parts[0].label="locked label";before=g.model_dump_json()
    assert assembly_yield(plan(),g)["empty_physical_component_ids"]==["moving"]
    p=EmptyGeometryPatch.model_validate({"geometry_fills":[{"component_id":"moving","shapes":[{"kind":"sphere"}],"justification":"Source geometry"},{"component_id":"base","shapes":[{"kind":"cone"}],"justification":"Unrequested"}]})
    new,a=merge_empty_geometry(plan(),g,p)
    assert g.model_dump_json()==before and new.parts[1]==g.parts[1]
    assert new.parts[0].label=="locked label" and new.parts[0].parent_id==g.parts[0].parent_id
    assert len(a["preserved"])==1 and len(a["locked_fields_preserved"])==1 and len(a["rejected"])==1
    assert not a["remaining_empty_ids"] and assemble_payload(plan(),new)["world_code"]

def test_empty_geometry_patch_cannot_edit_pose_or_accept_duplicate():
    from app.structural_scene3d import EmptyGeometryPatch,merge_empty_geometry
    g=graph();g.parts[0].shapes=[]
    fill={"component_id":"moving","shapes":[{"kind":"box"}],"justification":"Test"}
    with pytest.raises(ValueError):EmptyGeometryPatch.model_validate({"geometry_fills":[dict(fill,parent_id=None)]})
    p=EmptyGeometryPatch.model_validate({"geometry_fills":[fill,fill]})
    new,a=merge_empty_geometry(plan(),g,p)
    assert new==g and len(a["rejected"])==2

def test_undeclared_empty_parent_classification_preserves_hierarchy_and_geometry():
    from app.structural_scene3d import Part,classify_spatial_assembly_groups,assembly_yield
    g=graph()
    g.parts.append(Part(id="container",helper=False,parent_id=None,local_offset=(1,2,3),label="container",expose=True))
    g.parts[1].parent_id="container"
    before=g.model_dump(mode="json")
    normalized,audit=classify_spatial_assembly_groups(plan(),g)
    assert audit["classified"][0]["id"]=="container"
    assert audit["classified"][0]["classification"]=="spatial_assembly_group"
    assert normalized.parts[-1].helper and not normalized.parts[-1].expose
    assert normalized.parts[-1].local_offset==(1,2,3)
    assert normalized.parts[:2]==g.parts[:2]
    assert g.model_dump(mode="json")==before
    assert assembly_yield(plan(),normalized)["undeclared_ids"]==[]
    assert assemble_payload(plan(),normalized)["world_code"]

def test_empty_leaf_and_declared_physical_parent_are_not_reclassified():
    from app.structural_scene3d import Part,classify_spatial_assembly_groups,assembly_yield
    g=graph();g.parts[1].shapes=[]
    g.parts.append(Part(id="empty_leaf",parent_id=None,local_offset=(0,0,0)))
    normalized,audit=classify_spatial_assembly_groups(plan(),g)
    assert not audit["classified"]
    assert assembly_yield(plan(),normalized)["empty_physical_component_ids"]==["base"]
    assert assembly_yield(plan(),normalized)["undeclared_ids"]==["empty_leaf"]

def _discovery(id,links=None):
    return {"id":id,"name":id,"function":"Additional physical interface","system_id":"system","connects_to":links or ["base"],"source_basis":"Source figure","justification":"Constructed component supports an existing interface"}

def test_incremental_discovery_preserves_valid_siblings_and_archives_unmatched():
    from app.structural_scene3d import Part,Shape,reconcile_discovery_items,assembly_yield
    p=plan();g=graph()
    for id in ("extra_a","extra_b"):
        g.parts.append(Part(id=id,parent_id=None,local_offset=(0,0,0),shapes=[Shape(kind="box")]))
    raw=g.model_dump(mode="json")
    merged,a=reconcile_discovery_items(p,g,{"discovered_components":[_discovery("extra_a"),_discovery("imaginary"),{**_discovery("extra_b"),"system_id":"unknown"}]})
    assert a["promoted_ids"]==["extra_a"] and a["remaining_undeclared_ids"]==["extra_b"]
    assert a["unmatched_discovery_proposals"][0]["id"]=="imaginary"
    assert a["rejected_discovery_proposals"][0]["id"]=="extra_b"
    final,b=reconcile_discovery_items(merged,g,{"discovered_components":[_discovery("extra_b"),{**_discovery("extra_a"),"name":"overwrite"}]})
    assert b["complete"] and final.components[:len(merged.components)]==merged.components
    assert b["unmatched_discovery_proposals"][0]["reason"]=="already_locked"
    assert g.model_dump(mode="json")==raw and assembly_yield(final,g)["undeclared_ids"]==[]

def test_discovery_does_not_promote_empty_leaf_or_unresolved_sibling_reference():
    from app.structural_scene3d import Part,Shape,reconcile_discovery_items
    p=plan();g=graph()
    g.parts.extend([Part(id="empty",parent_id=None,local_offset=(0,0,0)),Part(id="extra",parent_id=None,local_offset=(0,0,0),shapes=[Shape(kind="sphere")])])
    merged,a=reconcile_discovery_items(p,g,[_discovery("empty"),_discovery("extra",["base","empty"])])
    assert merged==p and a["remaining_undeclared_ids"]==["empty","extra"]
    assert len(a["rejected_discovery_proposals"])==2

def test_discovery_resolves_valid_mutual_references_in_same_pass():
    from app.structural_scene3d import Part,Shape,reconcile_discovery_items
    p=plan();g=graph()
    for id in ("a","b"):g.parts.append(Part(id=id,parent_id=None,local_offset=(0,0,0),shapes=[Shape(kind="box")]))
    final,a=reconcile_discovery_items(p,g,[_discovery("a",["base","b"]),_discovery("b",["moving","a"])])
    assert a["complete"] and len(final.components)==4

def test_discovery_invalid_item_does_not_poison_valid_sibling():
    from app.structural_scene3d import Part,Shape,reconcile_discovery_items
    p=plan();g=graph()
    for id in ("a","b"):g.parts.append(Part(id=id,parent_id=None,local_offset=(0,0,0),shapes=[Shape(kind="box")]))
    final,a=reconcile_discovery_items(p,g,[_discovery("a"),{"id":"b","name":None}])
    assert a["promoted_ids"]==["a"] and a["remaining_undeclared_ids"]==["b"]
    assert a["rejected_discovery_proposals"][0]["schema_errors"]

def test_functional_interface_audit_uses_world_scale_and_advisory_gaps():
    from app.structural_scene3d import functional_interface_audit
    p=plan();g=graph()
    def frame(id,x):
        return {"id":id,"matrix_world":[1,0,0,0,0,1,0,0,0,0,1,0,x,0,0,1],"local_bounds":{"min":[-.5]*3,"max":[.5]*3}}
    a=functional_interface_audit(p,g,[frame("base",0),frame("moving",3)])
    assert a["gap_review_count"]==1 and a["bounded_interface_candidates"]==0
    assert a["functional_connections"][0]["aabb_gap"]==2
    assert a["isolated_single_primitive_ids"]==["base","moving"]
    assert functional_interface_audit(p,g,[frame("base",0),frame("moving",1)])["bounded_interface_candidates"]==1

def test_refinement_guard_preserves_original_components_and_interface_ids():
    from app.structural_scene3d import preserve_refinement_interfaces
    p=plan();r=p.model_copy(deep=True)
    r.components[0].connects_to=[];r.components.pop()
    guarded,a=preserve_refinement_interfaces(p,r)
    assert guarded==p and a["restored_component_ids"]==["moving"]
    assert a["retained_interface_count"]==2 and a["proposed_interface_count"]==0

def test_silhouette_complexity_is_source_intent_not_universal_mesh_count():
    from app.structural_scene3d import silhouette_geometry_audit,Blueprint,Graph
    p=Blueprint.model_validate({"systems":[{"id":"s","name":"s","function":"s","parent_system_id":None}],"components":[{"id":"part","name":"part","function":"f","system_id":"s","source_basis":"figure","silhouette_profile":"Tapered curved profile","geometry_intent":"curved_profile"}],"missing_if_omitted_critique":["part"]})
    g=Graph.model_construct(parts=[__import__("app.structural_scene3d",fromlist=["Part"]).Part(id="part",parent_id=None,local_offset=(0,0,0),shapes=[__import__("app.structural_scene3d",fromlist=["Shape"]).Shape(kind="sphere")])])
    assert silhouette_geometry_audit(p,g)["diagnostics"][0]["code"]=="single_primitive_assembly"
    p.components[0].geometry_intent="simple_primitive"
    assert not silhouette_geometry_audit(p,g)["diagnostics"]

def test_partial_repair_normalizes_cosmetic_helper_and_preserves_graph():
    from app.structural_scene3d import merge_missing_parts_partial
    g=graph();moving=g.parts.pop(0);before=g.model_dump()
    moving.parent_id="pivot"
    repaired,audit=merge_missing_parts_partial(plan(),g,{"missing_parts":[moving.model_dump()],"auxiliary_pivots":[{"id":"pivot","helper":True,"parent_id":"base","local_offset":[0,0,0],"label":"cosmetic","style":{"color":"red"}}]})
    assert g.model_dump()==before
    assert repaired.parts[0].model_dump()==before["parts"][0]
    assert set(audit["accepted"])=={"moving","pivot"}
    assert audit["normalized"][0]["id"]=="pivot"
    assert assemble_payload(plan(),repaired)

def test_partial_repair_keeps_independent_component_and_rejects_dependent_helpers():
    from app.structural_scene3d import merge_missing_parts_partial
    g=graph();moving=g.parts.pop(0)
    repaired,audit=merge_missing_parts_partial(plan(),g,{"missing_parts":[moving.model_dump()],"auxiliary_pivots":[{"id":"bad","helper":True,"parent_id":"base","local_offset":[0,0,0],"shapes":[{"kind":"box"}]},{"id":"dependent","helper":True,"parent_id":"bad","local_offset":[0,0,0]}]})
    assert audit["accepted"]==["moving"]
    assert {x["id"] for x in audit["rejected"]}=={"bad","dependent"}
    assert assemble_payload(plan(),repaired)

def test_source_equation_isolation_keeps_stage_and_reports_missing_group():
    from app.behavioral_review import parse_source_items
    from app.source_equations import audit_equations,apply_equation_item_patch
    formula={"source_page":1,"source_location":"figure","formula":"x=2*y","verification":"ratio_group","explanation":"Source relationship"}
    raw={"kind":"continuous","stages":[{"id":"stage","title":"Stage","source_page":1,"source_location":"figure"}],"governing_equations":{"status":"proportional_equations","formulas":[formula]}}
    contract,items=parse_source_items(raw)
    assert len(contract.stages)==1
    assert items["equation_items"]["pending"][0]["repair_key"]=="formulas/0"
    assert audit_equations(contract.governing_equations,{},[],[1],[])["status"]=="unverifiable"
    group={"id":"ratio","source_page":1,"source_location":"figure","formula":"x=2*y","common_factor":"y","terms":[{"component_id":"x","quantity":"length_change","numerator":2,"denominator":1,"axis_index":0},{"component_id":"y","quantity":"length_change","numerator":1,"denominator":1,"axis_index":0}]}
    fixed,eq,audit=apply_equation_item_patch(raw["governing_equations"],{"edits":[{"repair_key":"formulas/0","item":{**formula,"ratio_group_id":"ratio"},"additional_ratios":[group]}]})
    assert audit["accepted"]==["formulas/0"]
    assert not eq.unresolved_items and len(eq.ratios)==1

def test_equation_item_repair_cannot_edit_valid_sibling():
    from app.source_equations import parse_equation_items,apply_equation_item_patch
    good={"source_page":1,"source_location":"figure","formula":"x=y","verification":"not_implemented","explanation":"Not measurable"}
    bad={**good,"formula":"z=2*x","verification":"ratio_group"}
    raw={"status":"proportional_equations","formulas":[good,bad]}
    contract,audit=parse_equation_items(raw)
    assert len(contract.formulas)==1 and len(contract.unresolved_items)==1
    fixed,eq,audit=apply_equation_item_patch(raw,{"edits":[{"repair_key":"formulas/0","item":{**good,"formula":"invented"}}]})
    assert fixed==raw and not audit["accepted"]

def test_delta_coverage_retries_only_unresolved_ids_and_preserves_accepted():
    from app.structural_scene3d import repair_missing_parts_delta,require_component_coverage
    p=plan();g=graph()
    third=p.components[0].model_copy(update={"id":"third","connects_to":[]})
    p.components.append(third)
    moving=g.parts.pop(0);before=g.parts[0].model_dump()
    calls=[]
    def request(missing,locked,i):
        calls.append([c.id for c in missing])
        if i==1:return {"missing_parts":[moving.model_dump()]}
        return {"missing_parts":[{"id":"third","parent_id":"base","local_offset":[0,0,0],"shapes":[{"kind":"box"}]}]}
    result,audit=repair_missing_parts_delta(p,g,request)
    assert calls==[["moving","third"],["third"]]
    assert result.parts[0].model_dump()==before and result.parts[1]==moving
    assert audit[-1]["remaining_missing_ids"]==[]
    require_component_coverage(p,result)

def test_delta_coverage_exhaustion_stops_before_behavior():
    from app.structural_scene3d import repair_missing_parts_delta,require_component_coverage,IncompleteComponentCoverageError
    g=graph();g.parts.pop(0)
    def request(missing,locked,i):raise TimeoutError("simulated")
    result,audit=repair_missing_parts_delta(plan(),g,request)
    assert len(audit)==2 and all(x["requested_ids"]==["moving"] for x in audit)
    with pytest.raises(IncompleteComponentCoverageError) as error:require_component_coverage(plan(),result)
    assert error.value.missing_ids==("moving",)

def test_equation_binding_inventory_rejects_cross_owner_and_missing_axes():
    from app.source_equations import measurement_binding_inventory,RatioEquation,equation_binding_errors,parse_equation_items,apply_equation_item_patch
    rest=[{"id":"a","local_bounds":{"min":[0,0,0],"max":[1,2,0]}},{"id":"b","local_bounds":{"min":[0,0,0],"max":[1,1,1]}}]
    anchors=[{"id":"a1","component_id":"a"},{"id":"a2","component_id":"a"},{"id":"b1","component_id":"b"},{"id":"b2","component_id":"b"}]
    inv=measurement_binding_inventory(rest,anchors)
    assert inv["components"]["a"]["length_change_axes"]==[0,1]
    group={"id":"ratio","source_page":1,"source_location":"figure","formula":"x=2*y","common_factor":"y","terms":[{"component_id":"a","quantity":"anchor_distance_change","numerator":2,"denominator":1,"anchor_ids":["a1","b1"]},{"component_id":"b","quantity":"anchor_distance_change","numerator":1,"denominator":1,"anchor_ids":["b1","b2"]}]}
    assert len(equation_binding_errors(RatioEquation.model_validate(group),inv))==1
    raw={"status":"proportional_equations","ratios":[group]}
    eq,audit=parse_equation_items(raw,inv)
    assert len(audit["pending"])==1 and eq.unresolved_items
    fixed={**group,"terms":[{**group["terms"][0],"anchor_ids":["a1","a2"]},group["terms"][1]]}
    changed={**fixed,"terms":[{**fixed["terms"][0],"numerator":3},fixed["terms"][1]]}
    _,eq,bad=apply_equation_item_patch(raw,{"edits":[{"repair_key":"ratios/0:ratio","item":changed}]},inv)
    assert not bad["accepted"] and eq.unresolved_items
    _,eq,good=apply_equation_item_patch(raw,{"edits":[{"repair_key":"ratios/0:ratio","item":fixed}]},inv)
    assert good["accepted"]==["ratios/0:ratio"] and not eq.unresolved_items

def test_equation_inventory_distinguishes_rest_capability_and_sampled_channels():
    from app.source_equations import measurement_binding_inventory
    rest=[{"id":"a","local_bounds":{"min":[0,0,0],"max":[1,2,3]}}]
    anchors=[{"id":"a1","component_id":"a"},{"id":"a2","component_id":"a"}]
    inv=measurement_binding_inventory(rest,anchors,{"constraints":[{"type":"spatial_expression","target_component_id":"a"}]},[{"components":{"a":{"position":[0,0,0],"scale":[1,1,1]}},"anchor_positions":{"a1":[0,0,0]}}])
    assert inv["basis"]=="measured_samples"
    assert inv["components"]["a"]["length_change_axes"]==[]
    assert inv["components"]["a"]["owned_anchor_ids"]==["a1"]

def test_quantity_review_does_not_accept_volume_as_link_length():
    from app.source_equations import EquationContract,EquationQuantityReview,quantity_compatibility,audit_equations
    group={"id":"q","source_page":1,"source_location":"diagram","formula":"V2/V1","common_factor":"v","terms":[{"component_id":i,"quantity":"length_change","numerator":1,"denominator":1,"axis_index":0} for i in ("a","b")]}
    contract=EquationContract.model_validate({"status":"proportional_equations","ratios":[group]})
    review=EquationQuantityReview.model_validate({"findings":[{"ratio_id":"q","source_page":1,"source_location":"diagram","mapping_supported":True,"reason":"Fixture review","terms":[{"term_index":i,"component_id":cid,"source_variable":v,"source_quantity":"volume","mapping_explanation":"Volume, not length"} for i,(cid,v) in enumerate([("a","V2"),("b","V1")])]}]})
    contract=contract.model_copy(update={"quantity_review":review})
    result=audit_equations(contract,{},[],[1],[])
    assert result["status"]=="unverifiable"
    assert result["checks"][0]["repairable_by_motion"] is False
    assert len(quantity_compatibility(contract.ratios[0],review)["reasons"])==2
    assert result["checks"][0]["formula"]=="V2/V1"


def test_duplicate_anchor_namespaces_preserve_points_and_scope_references():
    from app.structural_scene3d import NamedAnchor,normalize_duplicate_anchors,anchor_inventory,normalize_behavior_anchor_refs,normalize_equation_anchor_refs
    g=graph()
    g.parts[0].named_anchors=[NamedAnchor(id="pin",local_point=(0,1,0))]
    g.parts[1].named_anchors=[NamedAnchor(id="pin",local_point=(0,2,0)),NamedAnchor(id="unique",local_point=(1,0,0))]
    original=g.model_dump(mode="json")
    h,audit=normalize_duplicate_anchors(g)
    aliases=audit["anchor_namespaces"]
    assert g.model_dump(mode="json")==original
    assert audit["renamed_count"]==2 and audit["geometry_and_points_preserved"]
    assert {r["id"]:r["local_point"] for r in anchor_inventory(h)}=={"moving__pin":[0,1,0],"base__pin":[0,2,0],"unique":[1,0,0]}
    assert normalize_duplicate_anchors(h)[0]==h
    assert not normalize_duplicate_anchors(h)[1]["anchor_namespaces"]
    raw={"anchors":[{"id":"pin","component_id":"base","local_point":[0,2,0]}],
         "constraints":[{"type":"guided_translation","target_component_id":"moving","params":{"target_anchor_id":"pin","guide_origin":"pin","driver_anchor_id":"unique"}},
                        {"type":"two_anchor_connection","target_component_id":"moving","params":{"anchor_a_id":"pin","anchor_b_id":"unique"}}],
         "proposed_spatial_interfaces":{"new_anchors":[{"id":"pin","component_id":"base"}]}}
    fixed,log=normalize_behavior_anchor_refs(raw,aliases)
    assert fixed["anchors"][0]["id"]=="base__pin"
    assert fixed["constraints"][0]["params"]["target_anchor_id"]=="moving__pin"
    assert fixed["constraints"][0]["params"]["guide_origin"]=="pin"
    assert fixed["constraints"][1]["params"]["anchor_a_id"]=="pin"
    assert fixed["proposed_spatial_interfaces"]["new_anchors"]==[]
    assert sum(r["status"]=="ambiguous_or_owner_mismatch" for r in log)==2
    eq={"ratios":[{"terms":[{"component_id":"base","anchor_ids":["pin"],"numerator":2}]}]}
    fixed,log=normalize_equation_anchor_refs(eq,aliases)
    assert fixed["ratios"][0]["terms"][0]=={"component_id":"base","anchor_ids":["base__pin"],"numerator":2}

def test_anchor_namespace_long_names_reserved_ids_and_same_owner_duplicates():
    from app.structural_scene3d import NamedAnchor,normalize_duplicate_anchors,anchor_inventory,normalize_behavior_anchor_refs
    g=graph()
    long="a"*48
    g.parts[0].named_anchors=[NamedAnchor(id=long,local_point=(0,0,0)),NamedAnchor(id="pin",local_point=(0,0,0)),NamedAnchor(id="pin",local_point=(1,0,0))]
    g.parts[1].named_anchors=[NamedAnchor(id=long,local_point=(0,1,0)),NamedAnchor(id="moving__pin",local_point=(0,0,1))]
    h,audit=normalize_duplicate_anchors(g)
    ids=[r["id"] for r in anchor_inventory(h)]
    assert len(ids)==len(set(ids))==5 and all(len(i)<=48 for i in ids)
    assert "moving__pin" in ids
    assert audit["same_owner_ambiguities"]==[{"old_id":"pin","component_id":"moving"}]
    fixed,log=normalize_behavior_anchor_refs({"constraints":[{"type":"guided_translation","target_component_id":"moving","params":{"target_anchor_id":"pin"}}]},audit["anchor_namespaces"])
    assert fixed["constraints"][0]["params"]["target_anchor_id"]=="pin"
    assert log[0]["status"]=="ambiguous_or_owner_mismatch"


def test_geometry_schema_partial_repair_locks_siblings_and_explicit_radius():
    import copy
    from app.structural_scene3d import geometry_schema_isolation,apply_geometry_schema_patch
    raw=graph().model_dump(mode="json")
    raw["parts"][0]["shapes"]=[{"kind":"hollowCylinder","radius":.15,"height":.3},{"kind":"sphere","radius":.4},
        {"kind":"hollowCylinder","radius":.2,"height":.3}]
    original=copy.deepcopy(raw)
    audit=geometry_schema_isolation(raw)
    assert audit["valid_part_ids"]==["base"] and len(audit["pending"])==2 and not audit["blocking"]
    first,second=audit["pending"]
    assert first["editable_fields"]==["inner_radius"]
    def edit(slot,item):return {"repair_key":slot["repair_key"],"item":item,"justification":"Synthetic schema fixture"}
    fixed,log=apply_geometry_schema_patch(raw,{"edits":[edit(first,{**first["item"],"inner_radius":.1}),
        edit(second,{**second["item"],"radius":.5,"inner_radius":.1})]})
    assert len(log["accepted"])==1 and len(log["rejected"])==1 and len(log["after"]["pending"])==1
    assert raw==original and fixed["parts"][1]==raw["parts"][1]
    assert fixed["parts"][0]["shapes"][1:]==raw["parts"][0]["shapes"][1:]
    remaining=log["after"]["pending"][0]
    final,log=apply_geometry_schema_patch(fixed,{"edits":[edit(remaining,{**remaining["item"],"inner_radius":.1})]})
    assert not log["after"]["pending"] and Graph.model_validate(final)
    assert final["parts"][0]["shapes"][0]==fixed["parts"][0]["shapes"][0]
    assert final["parts"][0]["named_anchors"]==raw["parts"][0]["named_anchors"]

def test_geometry_schema_rejects_stale_duplicate_and_unscoped_edits():
    from app.structural_scene3d import geometry_schema_isolation,apply_geometry_schema_patch
    raw=graph().model_dump(mode="json")
    raw["parts"][0]["shapes"]=[{"kind":"hollowCylinder","radius":.15}]
    slot=geometry_schema_isolation(raw)["pending"][0]
    valid={"repair_key":slot["repair_key"],"item":{**slot["item"],"inner_radius":.1},"justification":"Fixture"}
    for edits in ([valid,valid],[{**valid,"repair_key":"invented"}],[{**valid,"item":{"kind":"hollowCylinder","radius":.15}}]):
        same,log=apply_geometry_schema_patch(raw,{"edits":edits})
        assert same==raw and not log["accepted"] and log["rejected"]
    fixed,log=apply_geometry_schema_patch(raw,{"edits":[valid]})
    same,log=apply_geometry_schema_patch(fixed,{"edits":[valid]})
    assert same==fixed and not log["accepted"]

def test_geometry_schema_part_metadata_field_repair_keeps_valid_primitives():
    from app.structural_scene3d import geometry_schema_isolation,apply_geometry_schema_patch
    raw=graph().model_dump(mode="json")
    raw["parts"][0]["rotation"]=[0,0]
    audit=geometry_schema_isolation(raw);slot=audit["pending"][0]
    assert slot["kind"]=="part_metadata" and slot["editable_fields"]==["rotation"]
    patch={"edits":[{"repair_key":slot["repair_key"],"item":{**slot["item"],"rotation":[0,0,0]},"justification":"Fixture"}]}
    fixed,log=apply_geometry_schema_patch(raw,patch)
    assert Graph.model_validate(fixed) and fixed["parts"][0]["shapes"]==raw["parts"][0]["shapes"]
    assert fixed["parts"][1]==raw["parts"][1]

def test_geometry_schema_does_not_guess_invalid_identity_or_collections():
    from app.structural_scene3d import geometry_schema_isolation
    raw=graph().model_dump(mode="json")
    raw["parts"][1]["id"]=raw["parts"][0]["id"]
    assert geometry_schema_isolation(raw)["blocking"]
    raw=graph().model_dump(mode="json")
    raw["parts"][0]["shapes"]={}
    assert geometry_schema_isolation(raw)["blocking"]
