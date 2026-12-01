import math
import pytest
from app.motion_diagnostics import guide_motion
from app.behavioral_review import SourceProcess,BehavioralCritique,evaluate_process,combine_review

def scene(gain=1,orthogonal=False,local=False):
    data={"constraints":[{"id":"guide","type":"guided_translation","target_component_id":"slider","params":{"guide_origin":"origin","guide_axis":[0,1,0],"guide_space":"origin_local" if local else "world","driver_anchor_id":"pin","target_anchor_id":"tip"}}]}
    frames=[]
    for i in range(81):
        t=2*math.pi*i/80
        p=[math.cos(t),0 if orthogonal else math.sin(t),math.sin(t) if orthogonal else 0]
        frames.append({"progress":i/80,"anchor_positions":{"origin":[0,0,0],"pin":p,"tip":[0,gain*math.sin(t),0]},"guide_axes":{"guide":[0,1,0]} if local else {}})
    return data,frames

def test_negligible_and_aligned_guides():
    data,frames=scene(.0001,True)
    rows,flags=guide_motion(data,frames)
    assert rows[0]["gain"]==pytest.approx(.00005)
    assert rows[0]["projection_efficiency"]==0
    assert {x["code"] for x in flags}=={"negligible_motion_propagation","low_guide_axis_projection"}
    data,frames=scene()
    assert not guide_motion(data,frames)[1]

def test_orthogonal_driver_can_have_real_nonlinear_response():
    data,frames=scene(1,True)
    assert not guide_motion(data,frames)[1]

def test_local_axis_requires_actual_observation():
    data,frames=scene(.0001,True,True)
    assert len(guide_motion(data,frames)[1])==2
    for f in frames:f.pop("guide_axes")
    rows,flags=guide_motion(data,frames)
    assert "projection_efficiency" not in rows[0]
    assert [x["code"] for x in flags]==["negligible_motion_propagation"]
    frames[0]["anchor_positions"].pop("tip")
    assert not guide_motion(data,frames)[1]

def contract():
    def req(i,metric,component,**kw):
        return {"id":i,"component_id":component,"metric":metric,"expected":"Source requirement","source_page":2,"source_location":"figure","source_basis":"explicit",**kw}
    return SourceProcess.model_validate({"kind":"staged","global_requirements":[req("turn","rotation_travel_rad","rotor",minimum_rotation_rad=4*math.pi)],
        "stages":[{"id":"a","title":"A","source_page":2,"source_location":"figure","phase_window":[0,.5],"mapping_basis":"source order, normalized illustrative mapping","requirements":[req("move_a","position_excursion","slider")]},
                  {"id":"b","title":"B","source_page":2,"source_location":"figure","phase_window":[.5,1],"mapping_basis":"source order","requirements":[req("move_b","position_excursion","slider")]}]})

def observed(turns=2,amplitude=1):
    frames=[]
    for i in range(81):
        phase=i/80;t=phase*turns*2*math.pi
        frames.append({"progress":phase,"components":{"rotor":{"quaternion":[0,0,math.sin(t/2),math.cos(t/2)]},"slider":{"position":[0,amplitude*math.sin(t),0]}}})
    return frames

def test_source_cycle_requires_measured_rotation_and_full_stages():
    c=contract()
    good=evaluate_process(c,{},observed(),{},[2])
    assert good["behavioral_status"]=="sampled_requirements_supported"
    bad=evaluate_process(c,{},observed(1),{},[2])
    assert bad["behavioral_status"]=="incorrect"
    assert bad["checks"][0]["observed_rotation_travel_rad"]==pytest.approx(2*math.pi)
    assert evaluate_process(c,{},observed()[:-1],{},[2])["behavioral_status"]!="sampled_requirements_supported"
    claimed=BehavioralCritique(behavioral_status="matched")
    assert combine_review("matched",bad,claimed)["behavioral_status"]=="incorrect"

def test_negligible_motion_blocks_source_match_even_with_nonzero_samples():
    r=evaluate_process(contract(),{},observed(amplitude=.0001),{"diagnostics":[{"code":"negligible_motion_propagation","target_component_id":"slider"}]},[2])
    assert r["behavioral_status"]=="incorrect"
    assert all(x["status"]=="contradicted" for x in r["checks"][1:])

def test_event_activation_without_observable_effect_is_unverified():
    c=SourceProcess.model_validate({"kind":"continuous","global_requirements":[{"id":"gate","component_id":"lamp","metric":"event_active","expected":"Lamp lit","source_page":2,"source_location":"figure","source_basis":"explicit","event_effect":"emissive_pulse"}]})
    data={"events":[{"id":"on","target_component_id":"lamp","effect":"emissive_pulse","effect_params":{}}]}
    frames=[{"progress":i/80,"components":{"lamp":{"material":[0,0,0]}},"events":{"on":{"active":True}}} for i in range(81)]
    r=evaluate_process(c,data,frames,{},[2])
    assert r["checks"][0]["status"]=="unverifiable"

def test_background_requirement_and_missing_source_not_certified():
    c=contract();c.global_requirements[0].source_basis="background"
    assert evaluate_process(c,{},observed(),{},[2])["behavioral_status"]=="unverifiable"
    assert evaluate_process(None,{},observed(),{},[2])["behavioral_status"]=="unverifiable"


def test_static_cycle_deficit_before_sampling_and_units():
    from app.behavioral_review import static_rotation_checks
    c=contract()
    data={"state_variables":[{"id":"theta","unit":"deg","domain":[0,360],"cyclic":True,"rate_per_second":360}],
          "constraints":[{"id":"turn","type":"driven_rotation","target_component_id":"rotor","params":{"state_var_id":"theta","ratio":1}}]}
    rows=static_rotation_checks(c,data,[2])
    assert rows[0]["code"]=="static_rotation_span_deficit"
    assert rows[0]["declared_local_command_span_rad"]==pytest.approx(2*math.pi)
    assert rows[0]["state_ids"]==["theta"]
    data["state_variables"][0]["domain"]=[0,720]
    assert static_rotation_checks(c,data,[2])[0]["status"]=="declared_span_sufficient"
    data["clock_mode"]="physical_time"
    assert static_rotation_checks(c,data,[2])[0]["status"]=="unverifiable"


def test_source_contract_disjoint_minima_and_reconciliation():
    from app.behavioral_review import audit_source_contract,SourceContractReview,reconcile_source_review
    c=contract()
    c.global_requirements[0].minimum_rotation_rad=2*math.pi
    for s in c.stages:
        r=c.global_requirements[0].model_copy(deep=True);r.id=s.id+"_rotation";r.minimum_rotation_rad=2*math.pi
        s.requirements.append(r)
    a=audit_source_contract(c,[2])
    assert a["diagnostics"][0]["code"]=="source_contract_internal_contradiction"
    assert a["rotation_allocations"][0]["stage_minimum_sum_rad"]==pytest.approx(4*math.pi)
    corrected=c.model_copy(deep=True);corrected.global_requirements[0].minimum_rotation_rad=4*math.pi
    selected,decision=reconcile_source_review(c,SourceContractReview(revised_contract=corrected,review_notes=["Sum stage evidence"]),[2])
    assert selected==corrected and decision["status"]=="source_review_reconciled"
    assert decision["extraction_disagreements"]
    c.stages[1].phase_window=(.25,1)
    assert not any(x["code"]=="source_contract_internal_contradiction" for x in audit_source_contract(c,[2])["diagnostics"])

def test_stage_negligible_motion_and_signed_direction():
    c=contract()
    r=c.stages[0].requirements[0]
    r.expected_direction="negative";r.direction_axis=(0,1,0);r.direction_basis="Illustrated axis"
    frames=observed()
    for i,f in enumerate(frames):
        f["components"]["slider"]["position"]=[0,i/80 if i<=40 else .5+1e-6*(i-40),0]
    report=evaluate_process(c,{},frames,{},[2])
    by_id={x["requirement_id"]:x for x in report["checks"]}
    assert by_id["move_a"]["code"]=="stage_direction_mismatch"
    assert by_id["move_b"]["code"]=="negligible_stage_motion"
    r.expected_direction="positive"
    assert evaluate_process(c,{},frames,{},[2])["checks"][1]["direction_status"]=="supported_by_samples"
    r.direction_axis=None
    assert evaluate_process(c,{},frames,{},[2])["checks"][1]["status"]=="unverifiable"

def test_signed_rotation_and_reference_frame():
    c=contract()
    r=c.global_requirements[0];r.expected_direction="negative";r.direction_axis=(0,0,1);r.direction_basis="Source-defined reference"
    assert evaluate_process(c,{},observed(),{},[2])["checks"][0]["code"]=="stage_direction_mismatch"
    r.expected_direction="positive"
    assert evaluate_process(c,{},observed(),{},[2])["checks"][0]["direction_status"]=="supported_by_samples"
    r.direction_reference_component_id="missing"
    assert evaluate_process(c,{},observed(),{},[2])["checks"][0]["direction_status"]=="unverifiable"

def test_brief_event_is_not_required_throughout_stage():
    c=SourceProcess.model_validate({"kind":"staged","stages":[{"id":"a","title":"Trigger","source_page":2,"source_location":"figure","phase_window":[0,1],"mapping_basis":"source order","requirements":[{"id":"pulse","component_id":"lamp","metric":"event_active","expected":"One pulse","source_page":2,"source_location":"figure","source_basis":"explicit","event_effect":"emissive_pulse","event_observation":"at_least_once"}]}]})
    data={"events":[{"id":"pulse","target_component_id":"lamp","effect":"emissive_pulse","effect_params":{}}]}
    frames=[{"progress":i/80,"components":{"lamp":{"material":[int(i==40),0,0]}},"events":{"pulse":{"active":i==40}}} for i in range(81)]
    assert evaluate_process(c,data,frames,{},[2])["checks"][0]["status"]=="supported_by_samples"
    c.stages[0].requirements[0].event_observation="throughout"
    assert evaluate_process(c,data,frames,{},[2])["checks"][0]["status"]=="contradicted"


def test_noncanonical_direction_is_flagged_not_silently_inverted():
    from app.behavioral_review import audit_source_contract
    c=contract();r=c.stages[0].requirements[0]
    r.expected_direction="negative";r.direction_axis=(0,-1,0);r.direction_basis="Source vertical"
    issues=audit_source_contract(c,[2])["diagnostics"]
    assert any(x["code"]=="noncanonical_signed_direction_axis" and x["requirement_id"]==r.id for x in issues)
    rows=evaluate_process(c,{},observed(),{},[2])["checks"]
    row=next(x for x in rows if x["requirement_id"]==r.id)
    assert row["direction_status"]=="unverifiable"
    assert r.direction_axis==(0,-1,0) and r.expected_direction=="negative"

def test_source_reviewer_selects_distinct_available_model_without_silent_fallback():
    from app.source_review_routing import select_source_review_model
    models=[{"name":"models/gemini-3.1-flash-lite","supportedGenerationMethods":["generateContent"]},{"name":"models/gemini-2.5-flash","supportedGenerationMethods":["generateContent"]},{"name":"models/gemini-image-flash","supportedGenerationMethods":["generateContent"]}]
    assert select_source_review_model("gemini-3.1-flash-lite",models)=="gemini-2.5-flash"
    assert select_source_review_model("gemini-3.1-flash-lite",models,"gemini-3.1-flash-lite") is None
    assert select_source_review_model("gemini-3.1-flash-lite",models,"unavailable") is None

def test_missing_numeric_stage_allocations_remain_unresolved():
    from app.behavioral_review import SourceContractReview,reconcile_source_review
    c=contract()
    _,decision=reconcile_source_review(c,SourceContractReview(revised_contract=c.model_copy(deep=True),review_notes=["Reviewed"]),[2])
    assert decision["status"]=="source_review_unresolved"


def test_instantaneous_event_includes_exact_boundary_but_not_wrong_stage():
    c=SourceProcess.model_validate({"kind":"staged","stages":[{"id":"after","title":"After","source_page":2,"source_location":"diagram","phase_window":[.5,.75],"mapping_basis":"source order","requirements":[{"id":"pulse","component_id":"lamp","metric":"event_active","expected":"Trigger","source_page":2,"source_location":"diagram","source_basis":"explicit","event_effect":"emissive_pulse","event_observation":"at_least_once"}]}]})
    data={"events":[{"id":"pulse","target_component_id":"lamp","effect":"emissive_pulse","effect_params":{}}]}
    def frames(phase):
        return [{"progress":i/80,"components":{"lamp":{"material":[int(i/80==phase),0,0]}},"events":{"pulse":{"active":i/80==phase}}} for i in range(81)]
    row=evaluate_process(c,data,frames(.5),{},[2])["checks"][0]
    assert row["status"]=="supported_by_samples" and row["boundary_matching_phases"]==[.5]
    assert evaluate_process(c,data,frames(.25),{},[2])["checks"][0]["status"]=="contradicted"
    c.stages[0].requirements[0].event_observation="throughout"
    assert evaluate_process(c,data,frames(.5),{},[2])["checks"][0]["status"]=="contradicted"

def test_critic_semantic_aliases_normalize_strictly():
    c=BehavioralCritique.model_validate({"behavioral_status":"partial_match","findings":[{"status":"contradicted","evidence":"Mismatch","suggested_fix":"Correct"},{"status":"satisfied","evidence":"Observed","suggested_fix":"None"}]})
    assert c.behavioral_status=="partial" and [x.status for x in c.findings]==["incorrect","matched"]
    with pytest.raises(ValueError):BehavioralCritique.model_validate({"behavioral_status":"maybe"})

def test_availability_cascade_only_model_unavailable_errors():
    import httpx
    from app.source_review_routing import try_source_review_models
    def error(code,message):
        request=httpx.Request("POST","https://example.invalid")
        return httpx.HTTPStatusError("test",request=request,response=httpx.Response(code,request=request,json={"error":{"message":message}}))
    def request(model):
        if model=="a":raise error(404,"not found")
        if model=="b":raise error(400,"model is not supported for generateContent")
        return "validated"
    result,route=try_source_review_models(["a","b","c"],request)
    assert result=="validated" and route["selected_model"]=="c"
    assert [x["http_status"] for x in route["attempts"]]==[404,400,200]
    for code in (400,401,403,429):
        def fail(model):raise error(code,"invalid request")
        result,route=try_source_review_models(["a","b"],fail)
        assert result is None and len(route["attempts"])==1 and route["status"]=="request_failed"

def test_source_repair_locks_valid_requirements_and_stage_headers():
    from app.behavioral_review import parse_source_items,apply_source_item_patch
    good={"id":"valid","component_id":"part","metric":"position_excursion","expected":"Moves","source_page":2,"source_location":"figure","source_basis":"explicit"}
    bad={**good,"id":"broken","metric":"material_change","event_effect":"color_shift"}
    raw={"kind":"staged","stages":[{"id":"s","title":"Stage","source_page":2,"source_location":"figure","phase_window":[0,1],"mapping_basis":"source order","requirements":[good,bad]}]}
    partial,a=parse_source_items(raw)
    assert a["valid_requirement_count"]==1 and len(a["pending"])==1
    key=a["pending"][0]["repair_key"]
    fixed={k:v for k,v in bad.items() if k!="event_effect"}
    data,contract,log=apply_source_item_patch(raw,{"requirement_edits":[{"repair_key":key,"requirement":fixed},{"repair_key":a["valid_requirements"][0]["repair_key"],"requirement":good}]})
    assert log["after"]["complete"] and len(log["accepted"])==1 and len(log["rejected"])==1
    assert data["stages"][0]["requirements"][0]==good
    assert log["before"]["valid_stage_headers"]==log["after"]["valid_stage_headers"]

def test_source_stage_header_repair_retains_original_nested_requirements():
    from app.behavioral_review import parse_source_items,apply_source_item_patch
    req={"id":"r","component_id":"part","metric":"position_excursion","expected":"Moves","source_page":2,"source_location":"figure","source_basis":"explicit"}
    stage={"id":"s","title":"Stage","source_page":2,"source_location":"figure","phase_window":[1,0],"mapping_basis":"source order","requirements":[req]}
    raw={"kind":"staged","stages":[stage]}
    _,a=parse_source_items(raw)
    data,contract,log=apply_source_item_patch(raw,{"stage_edits":[{"repair_key":a["pending"][0]["repair_key"],"stage":{**stage,"phase_window":[0,1],"requirements":[]}}]})
    assert log["after"]["complete"] and data["stages"][0]["requirements"]==[req]

def test_semantic_mechanism_detects_appearance_substitution_and_missing_transport():
    from app.behavioral_review import semantic_mechanism_checks
    common={"source_page":2,"source_location":"figure","source_basis":"explicit","metric":"event_active"}
    c=SourceProcess.model_validate({"kind":"continuous","global_requirements":[
      {**common,"id":"d","component_id":"body","expected":"Deformation","action_family":"deformation"},
      {**common,"id":"a","component_id":"gate","expected":"Opening","action_family":"articulation"},
      {**common,"id":"t","component_id":"marker","expected":"Transport","action_family":"transport"}]})
    data={"constraints":[{"id":"turn","target_component_id":"body","type":"driven_rotation","params":{}}],
          "events":[{"id":"hide","target_component_id":"gate","effect":"visibility_toggle"}]}
    rows=semantic_mechanism_checks(c,data,[],[2])
    assert len(rows)==3 and all("missing_required_behavior_primitive" in r["diagnostics"] for r in rows)
    assert "semantic_primitive_mismatch" in rows[0]["diagnostics"]
    assert "semantic_primitive_mismatch" not in rows[2]["diagnostics"]

def test_semantic_small_articulation_advisory_not_unimplemented():
    from app.behavioral_review import semantic_mechanism_checks
    c=SourceProcess.model_validate({"kind":"continuous","global_requirements":[{"source_page":2,"source_location":"figure","source_basis":"explicit","metric":"rotation_travel_rad","id":"a","component_id":"gate","expected":"Small motion","action_family":"articulation"}]})
    data={"constraints":[{"id":"turn","target_component_id":"gate","type":"driven_rotation","params":{}}]}
    frames=[{"progress":0,"components":{"gate":{"quaternion":[0,0,0,1]}}},{"progress":1,"components":{"gate":{"quaternion":[0,0,math.sin(.01),math.cos(.01)]}}}]
    r=semantic_mechanism_checks(c,data,frames,[2])[0]
    assert r["diagnostics"]==["small_rotation_review"]
    assert r["status"]=="primitive_and_nonzero_cycle_motion_observed"

def test_physical_source_illustration_separation_is_item_scoped():
    from app.behavioral_review import parse_source_items,apply_source_item_patch
    base={"id":"r","component_id":"part","source_page":2,"source_location":"figure","source_basis":"explicit","metric":"material_change","expected":"Color shift representing contraction","action_family":"appearance"}
    raw={"kind":"continuous","global_requirements":[base]}
    _,a=parse_source_items(raw,physical_contract=True)
    assert len(a["pending"])==1
    fixed={**base,"metric":"deformation_change","action_family":"deformation","physical_expected":"Contraction","illustration_convention":"Color shift"}
    data,contract,b=apply_source_item_patch(raw,{"requirement_edits":[{"repair_key":a["pending"][0]["repair_key"],"requirement":fixed}]},physical_contract=True)
    assert b["after"]["complete"] and contract.global_requirements[0].physical_expected=="Contraction"

def test_actor_coverage_flags_omissions_and_respects_source_static():
    from app.behavioral_review import SourceProcess,component_mechanism_coverage,ActorCoveragePatch,merge_actor_coverage
    from app.structural_scene3d import Blueprint
    plan=Blueprint.model_validate({"systems":[{"id":"sys","name":"System","function":"Function","parent_system_id":None}],
        "components":[{"id":i,"name":i,"function":"source role","system_id":"sys","source_basis":"page 2"} for i in ("body","other","base")],
        "missing_if_omitted_critique":["parts"]})
    common={"source_page":2,"source_location":"figure","source_basis":"explicit","metric":"deformation_change","action_family":"deformation","physical_expected":"Deform","expected":"Deform"}
    source=SourceProcess.model_validate({"kind":"continuous","global_requirements":[{**common,"id":"r","component_id":"body"}],
        "actor_dispositions":[{"component_id":"base","status":"static","source_page":2,"source_location":"figure","reason":"Fixed support"}]})
    audit=component_mechanism_coverage(source,plan,[2])
    assert audit["gap_count"]==1 and audit["diagnostics"][0]["component_id"]=="other"
    patch=ActorCoveragePatch.model_validate({"actor_dispositions":[{"component_id":"other","status":"active","action_families":["deformation"],"source_page":2,"source_location":"figure","reason":"Moves independently"}],
        "additions":[{"requirement":{**common,"id":"r2","component_id":"other"}}]})
    merged,log=merge_actor_coverage(source,plan,patch,[2])
    assert log["after"]["complete"] and merged.global_requirements[0]==source.global_requirements[0]

def test_strict_deformation_distinguishes_rigid_translation_and_true_shape_change():
    from app.behavioral_review import local_deformation_evidence,SourceProcess,semantic_mechanism_checks
    common={"local_scale":[1,1,1],"local_shape_extents":[[2,2,2]],"local_shape_distances":[0,2,3]}
    frames=[{"progress":0,"components":{"body":{**common,"vertex_excursion":0}}},{"progress":1,"components":{"body":{**common,"vertex_excursion":.2}}}]
    assert local_deformation_evidence(frames,"body")["shape_changed"] is False
    contract=SourceProcess.model_validate({"kind":"continuous","global_requirements":[{"id":"deform","component_id":"body","metric":"deformation_change","expected":"Deformation","physical_expected":"Deform","action_family":"deformation","source_page":1,"source_location":"figure","source_basis":"explicit"}]})
    data={"constraints":[{"id":"d","target_component_id":"body","type":"spatial_expression","params":{}}]}
    row=semantic_mechanism_checks(contract,data,frames,[1],strict_deformation=True)[0]
    assert "rigid_vertex_motion_not_deformation" in row["diagnostics"]
    assert "unimplemented_source_mechanism" in row["diagnostics"]
    frames[1]["components"]["body"]["local_shape_distances"]=[0,2.2,3]
    assert local_deformation_evidence(frames,"body")["shape_changed"] is True
    assert not semantic_mechanism_checks(contract,data,frames,[1],strict_deformation=True)[0]["diagnostics"]

def test_source_ratio_requires_correct_signed_relative_motion_not_just_nonzero():
    from app.source_equations import EquationContract,audit_equations
    contract=EquationContract.model_validate({"status":"proportional_equations","ratios":[{"id":"q","source_page":1,"source_location":"formula","formula":"a:b:c=2:5:8","common_factor":"load","factor_direction":"positive","terms":[{"component_id":i,"quantity":"projected_displacement","direction_axis":[1,0,0],"numerator":n,"denominator":1} for i,n in zip("abc",[2,5,8])]}]})
    def frames(vals):
        return [{"progress":t,"components":{i:{"position":[v*t,0,0]} for i,v in zip("abc",vals)}} for t in [0,.5,1]]
    for vals in ([1,1,1],[2,3,8],[-2,-5,-8],[0,0,0]):
        assert audit_equations(contract,{},frames(vals),[1],[])["status"]=="contradicted"
    assert audit_equations(contract,{},frames([.2,.5,.8]),[1],[])["status"]=="sampled_ratios_supported"
    assert audit_equations(contract,{},frames([.2,.5,.8]),[2],[])["status"]=="unverifiable"

def test_disputed_review_isolates_invalid_requirement_and_preserves_findings():
    from app.behavioral_review import SourceProcess,parse_source_review_items,reconcile_source_review_items
    req={"id":"move","component_id":"part","metric":"position_excursion","expected":"translation","source_page":1,"source_location":"figure","source_basis":"explicit"}
    original=SourceProcess.model_validate({"kind":"continuous","global_requirements":[req]})
    raw={"revised_contract":{"kind":"continuous","global_requirements":[req,{**req,"id":"bad","minimum_rotation_rad":1}]},"review_notes":["valid finding",42],"unresolved_questions":["unknown geometry"]}
    review,audit=parse_source_review_items(raw)
    assert not audit["complete"] and len(audit["contract_items"]["pending"])==1
    assert review.review_notes==["valid finding"] and len(review.revised_contract.global_requirements)==1
    selected,decision=reconcile_source_review_items(original,review,audit,[1])
    assert selected==original and decision["status"]=="source_review_unresolved" and not decision["revision_selected"]

def test_quantitative_review_preserves_requirements_and_does_not_infer_from_stage_count():
    from types import SimpleNamespace
    from app.behavioral_review import SourceProcess,QuantitativeTravelReview,quantitative_completeness,merge_quantitative_travel
    contract=SourceProcess.model_validate({"kind":"staged","stages":[{"id":"a","title":"A","source_page":1,"source_location":"figure","phase_window":[0,.5]},{"id":"b","title":"B","source_page":1,"source_location":"figure","phase_window":[.5,1]}],"actor_dispositions":[{"component_id":"rotor","status":"active","action_families":["rotation"],"source_page":1,"source_location":"figure","reason":"Rotation"}]})
    plan=SimpleNamespace(components=[SimpleNamespace(id="rotor",kind="physical")])
    assert any(x["code"]=="cumulative_rotation_unquantified" for x in quantitative_completeness(contract,[1])["diagnostics"])
    req={"id":"total","component_id":"rotor","metric":"rotation_travel_rad","expected":"Derived travel","minimum_rotation_rad":3.2,"source_page":1,"source_location":"figure","source_basis":"inferred_from_source"}
    review=QuantitativeTravelReview.model_validate({"findings":[{"component_id":"rotor","status":"source_supported","source_page":1,"source_location":"figure","derivation":"Fixture source-derived value","requirement":req}]})
    result,audit=merge_quantitative_travel(contract,plan,review,[1])
    assert len(audit["accepted"])==1 and result.global_requirements[0].minimum_rotation_rad==3.2
    assert not contract.global_requirements and result.stages==contract.stages
    assert not any(x["code"]=="cumulative_rotation_unquantified" for x in audit["after"]["diagnostics"])
    assert any(x["code"]=="stage_rotation_allocation_unquantified" for x in audit["after"]["diagnostics"])

def test_quantitative_location_prefix_accepts_same_page_only():
    from types import SimpleNamespace
    from app.behavioral_review import SourceProcess,QuantitativeTravelReview,merge_quantitative_travel,source_location_match
    contract=SourceProcess.model_validate({"kind":"staged","actor_dispositions":[{"component_id":"rotor","status":"active","action_families":["rotation"],"source_page":2,"source_location":"Section 2 diagram","reason":"Rotation"}]})
    plan=SimpleNamespace(components=[SimpleNamespace(id="rotor",kind="physical")])
    req={"id":"total","component_id":"rotor","metric":"rotation_travel_rad","expected":"Source travel","minimum_rotation_rad":3.2,"source_page":2,"source_location":"Section 2 diagram","source_basis":"inferred_from_source"}
    finding={"component_id":"rotor","status":"source_supported","source_page":2,"source_location":"SECTION 2 diagram, rotation detail","derivation":"Fixture source","requirement":req}
    def merge(f):return merge_quantitative_travel(contract,plan,QuantitativeTravelReview.model_validate({"findings":[f]}),[2,3])
    result,audit=merge(finding)
    assert result.global_requirements[0].minimum_rotation_rad==3.2
    assert audit["accepted"][0]["source_location_reconciliation"]["match"]=="normalized_token_prefix"
    assert audit["accepted"][0]["source_location_reconciliation"]["requirement_location"]==req["source_location"]
    assert not merge({**finding,"requirement":{**req,"source_page":3}})[1]["accepted"]
    assert not merge({**finding,"requirement":{**req,"source_location":"Section 3 diagram"}})[1]["accepted"]
    assert source_location_match("diagram","diagram 2") is None
    assert source_location_match("section 2 diagram","section 20 diagram") is None

def test_explicit_angle_scope_consistency_distinguishes_total_from_stages():
    from app.behavioral_review import angular_derivation_consistency
    import math
    text="The full cycle is 720 degrees. Each stage travels 180 degrees or pi radians."
    assert angular_derivation_consistency(text,math.pi)["status"]=="contradicted"
    assert angular_derivation_consistency(text,4*math.pi)["status"]=="consistent"
    assert angular_derivation_consistency(text,math.pi,"a")["status"]=="consistent"
    assert angular_derivation_consistency("Entire process: 4π radians.",math.pi)["status"]=="contradicted"
    assert angular_derivation_consistency("Rotation is 3.2 rad.",3.2)["status"]=="consistent"
    assert angular_derivation_consistency("Rotation is π/2 radians.",math.pi/2)["status"]=="consistent"
    assert angular_derivation_consistency("Total travel: 3 rad or 5 rad.",3)["status"]=="ambiguous_values"
    assert angular_derivation_consistency("Each stage travels 90 degrees.",math.pi/2)["status"]=="ambiguous_scope"
