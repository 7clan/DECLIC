import json,math
from app.library_structural import prepare_geometry,compile_lesson,bind_states,ImagePrompt,page_images
from app.structural_scene3d import Blueprint
from app.physical_behavior import PhysicalBehaviorModel
from app.scientific_library import evaluate

def fixture():
    plan=Blueprint.model_validate({"systems":[{"id":"system","name":"Test","function":"Test","parent_system_id":None}],"components":[{"id":"object","name":"Object","function":"Changes position","system_id":"system","source_basis":"fixture","geometry_intent":"curved_profile","silhouette_profile":"Ring"}],"missing_if_omitted_critique":["object"]})
    raw={"parts":[{"id":"object","parent_id":None,"local_offset":[0,0,0],"module_code":"group.add(new THREE.Mesh(new THREE.TorusGeometry(1,.2),new THREE.MeshBasicMaterial()));","label":"Object"}],"motion_code":"throw Error('untrusted motion should not execute')","steps":[{"title":"Test","narration":"Observe the computed state."}]}
    plan,graph,_=prepare_geometry(plan,raw)
    behavior=PhysicalBehaviorModel.model_validate({"state_variables":[{"id":"position","unit":"m","domain":[0,1],"rate_per_second":1,"cyclic":False}],"constraints":[{"id":"move","type":"custom_expression","target_component_id":"object","params":{"inputs":["position"],"target_property":"position.x","expression":"position"}}],"events":[],"telemetry_targets":[]})
    w=evaluate({"calls":[{"id":"curve","capability":"expression","operation":{"expression":"p**2","unit":"m"}}]})
    return plan,graph,behavior,w

def test_geometry_module_preserved_and_library_owns_state():
    plan,graph,behavior,w=fixture()
    lesson,audit=compile_lesson(plan,graph,behavior,w,[{"state_id":"position","track_id":"curve"}])
    raw=json.loads(lesson["world_code"][len("return api.assembleGraph("):-2])
    assert raw["parts"][0]["module_code"]==graph.parts[0].module_code
    assert raw["motion_code"]==""
    assert raw["behavior"]["library_state_tracks"]["position"][40]==.25
    assert audit["bindings"][0]["status"]=="bound"
    assert not audit["scientific_certification"]

def test_wrong_units_are_not_silently_applied():
    _,_,behavior,w=fixture()
    w["receipts"][0]["unit"]="s"
    tracks,audit=bind_states(behavior,w,[{"state_id":"position","track_id":"curve"}])
    assert not tracks and audit["unbound_native_states"]==["position"]
    assert audit["bindings"][0]["status"]=="unresolved"

def test_original_page_image_identity():
    import fitz
    doc=fitz.open();doc.new_page().insert_text((20,20),"page 1");doc.new_page().insert_text((20,20),"page 2")
    images=page_images(doc.tobytes(),[{"document_id":"other","page":0},{"document_id":"owned","page":1}],"owned")
    assert len(images)==1 and images[0]["page"]==2
    assert len(images[0]["sha256"])==64
    p=ImagePrompt("source",images)
    assert str(p)=="source" and len(p.declic_images)==1

def test_repeated_known_discovery_does_not_discard_valid_geometry():
    from app.library_structural import geometry_candidate,reconcile_geometry
    plan,graph,_,_=fixture()
    raw=graph.model_dump(mode="json")
    raw["discovered_components"]=[{"id":"object","name":"Already declared"}]
    candidate,proposals=geometry_candidate(raw)
    updated,retained,report=reconcile_geometry(plan,candidate,proposals)
    assert updated==plan and retained.parts==graph.parts
    assert report["discoveries"]["complete"]
    assert report["discoveries"]["unmatched_discovery_proposals"][0]["reason"]=="already_locked"

def test_unknown_physical_part_reconciled_without_replacing_geometry():
    from app.library_structural import geometry_candidate,reconcile_geometry
    from app.structural_scene3d import reconcile_discovery_items,assemble_payload
    plan,graph,_,_=fixture()
    raw=graph.model_dump(mode="json")
    raw["parts"].append({**raw["parts"][0],"id":"extra","label":"Extra"})
    candidate,proposals=geometry_candidate(raw)
    updated,retained,report=reconcile_geometry(plan,candidate,proposals)
    assert report["discoveries"]["remaining_undeclared_ids"]==["extra"]
    assert retained.parts==candidate.parts
    patch={"discovered_components":[{"id":"extra","name":"Extra","function":"Fixture interface","system_id":"system","connects_to":["object"],"source_basis":"illustrative fixture","justification":"Explicit additional component"}]}
    final,audit=reconcile_discovery_items(updated,retained,patch)
    assert audit["complete"] and retained.parts==candidate.parts
    assert assemble_payload(final,retained)["world_code"]

def test_infer_units_from_actual_archived_expression():
    import math
    from app.scientific_library import evaluate
    from app.library_units import infer_expression_unit,matching_units
    w=evaluate({"parameters":[{"id":"omega","value":2*math.pi,"unit":"rad/s","provenance":"illustrative"}],"calls":[{"id":"crank_motion","capability":"expression","operation":{"expression":"omega*t"}}],"duration_seconds":2})
    assert w["track_units"]["crank_motion"]=="rad"
    assert w["receipts"][-1]["unit_provenance"]=="derived_from_input_units"
    assert math.isclose(w["tracks"]["crank_motion"][-1],4*math.pi)
    assert infer_expression_unit("3*p",{}) is None
    assert infer_expression_unit("a+b",{"a":"m","b":"s"}) is None
    assert not matching_units("deg","rad")
    assert matching_units("rad/s*s","rad")
def test_declared_outer_unit_is_propagated():
    w=evaluate({"calls":[{"id":"q","capability":"expression","unit":"rad","operation":{"expression":"2*pi*p"}}]})
    assert w["track_units"]["q"]=="rad"
def test_measured_anchor_coordinates():
    from app.library_structural import measured_anchor_inventory
    from app.structural_scene3d import NamedAnchor
    _,graph,_,_=fixture()
    graph.parts[0].named_anchors=[NamedAnchor(id="pin",local_point=(1,2,3))]
    rows=measured_anchor_inventory(graph,[{"id":"object","matrix_world":[1,0,0,0,0,1,0,0,0,0,1,0,4,5,6,1],"local_bounds":{"min":[0,0,0],"max":[2,3,4]}}])
    assert rows[0]["world_point"]==[5,7,9] and rows[0]["within_local_aabb"]

def test_refinement_locks_workspace_and_preserves_other_geometry():
    from app.library_refinement import apply_refinement
    import copy
    plan,graph,behavior,w=fixture()
    library={"blueprint":plan.model_dump(mode="json"),"graph":graph.model_dump(mode="json"),"behavior":behavior.model_dump(mode="json"),"workspace":w,"state_binding_audit":{"bindings":[{"state_id":"position","track_id":"curve","status":"bound"}]}}
    original=copy.deepcopy(library)
    part=graph.parts[0].model_dump(mode="json")
    part["module_code"]=part["module_code"].replace("TorusGeometry(1,.2)","TorusGeometry(1,.3)")
    lesson,audit=apply_refinement(library,{"parts":[{"part":part,"reason":"illustrative geometry fixture"}]})
    assert library==original
    assert audit["changed_part_ids"]==["object"]
    assert audit["state_binding_audit"]["bindings"][0]["status"]=="bound"
    assert audit["graph"]["steps"]==original["graph"]["steps"]
    assert "TorusGeometry(1,.3)" in lesson["world_code"]
def test_refinement_cannot_change_root_scientific_clock():
    from app.library_refinement import apply_refinement
    import pytest
    plan,graph,behavior,w=fixture()
    library={"blueprint":plan.model_dump(mode="json"),"graph":graph.model_dump(mode="json"),"behavior":behavior.model_dump(mode="json"),"workspace":w,"state_binding_audit":{"bindings":[]}}
    changed=behavior.model_dump(mode="json");changed["duration_seconds"]=2
    with pytest.raises(ValueError,match="clocks are frozen"):
        apply_refinement(library,{"parts":[],"behavior":changed,"behavior_reason":"invalid"})

def test_namespace_aliases_preserve_geometry_and_rewrite_spatial_references():
    from app.library_structural import normalize_identity_prefixes,geometry_candidate
    plan,graph,_,_=fixture()
    d=plan.model_dump(mode="json")
    d["components"][0]["id"]="comp_object"
    d["missing_if_omitted_critique"]=["comp_object"]
    plan=Blueprint.model_validate(d)
    raw=graph.model_dump(mode="json")
    raw["parts"][0]["id"]="part_object"
    raw["parts"].append({**raw["parts"][0],"id":"helper_child","parent_id":"part_object","helper":True,"shapes":[],"module_code":"","label":""})
    candidate,proposals=geometry_candidate(raw)
    fixed,_,audit=normalize_identity_prefixes(plan,candidate,proposals)
    assert audit["aliases"]=={"part_object":"comp_object"}
    assert fixed.parts[1].parent_id=="comp_object"
    assert fixed.parts[0].module_code==candidate.parts[0].module_code
    assert candidate.parts[0].id=="part_object"
    # Ambiguous suffixes must remain unresolved.
    raw["parts"].append({**raw["parts"][0],"id":"component_object"})
    candidate,proposals=geometry_candidate(raw)
    assert not normalize_identity_prefixes(plan,candidate,proposals)[2]["aliases"]

def test_explicit_progress_event_normalizes_only_redundant_unitless_clock():
    from app.library_structural import normalize_progress_events
    raw={"clock_mode":"normalized_domain","state_variables":[{"id":"phase","domain":[0,1],"unit":"dimensionless"},{"id":"angle","domain":[0,1],"unit":"rad"}],"events":[{"id":"show","coordinate_space":"normalized_progress","state_var_id":"phase","active_intervals":[[0,.5]]},{"id":"other","coordinate_space":"normalized_progress","state_var_id":"angle","active_intervals":[[0,.5]]}]}
    fixed,edits=normalize_progress_events(raw)
    assert "state_var_id" not in fixed["events"][0] and len(edits)==1
    assert fixed["events"][1]==raw["events"][1] and raw["events"][0]["state_var_id"]=="phase"
    raw["clock_mode"]="physical_time"
    assert normalize_progress_events(raw)==(raw,[])

def test_intent_compiler_normalizes_typed_dependencies_and_law_signature():
    from app.scientific_intent_compiler import normalize_intent
    raw={"state_variables":[{"id":"phase","unit":"normalized","domain":[0,1]}],"derived_state_variables":[{"id":"angle","unit":"rad"}],"constraints":[{"id":"rotate","depends_on":["angle","other"],"params":{"state_var_id":"angle"}}],"events":[],"telemetry_targets":[],"library_plan":{"calls":[{"id":"angle","capability":"law","inputs":{"amplitude":{},"omega":{},"phase":{},"offset":{}}}]},"state_bindings":[]}
    fixed,edits=normalize_intent(raw)
    assert fixed["behavior"]["constraints"][0]["depends_on"]==["other"]
    assert fixed["behavior"]["state_variables"][0]["unit"]=="1"
    assert fixed["library_plan"]["calls"][0]["capability"]=="sinusoid"
    assert raw["constraints"][0]["depends_on"]==["angle","other"]
    assert len(edits)==4

def test_intent_compiler_rejects_wrong_units_and_derived_state_writer():
    import pytest
    from app.scientific_intent_compiler import compile_intent
    from app.library_structural import normalize_progress_events,bind_states
    _,graph,behavior,_=fixture()
    b=behavior.model_dump(mode="json")
    d={"behavior":b,"library_plan":{"calls":[{"id":"curve","capability":"expression","operation":{"expression":"p**2","unit":"s"}}]},"state_bindings":[{"state_id":"position","track_id":"curve"}]}
    with pytest.raises(ValueError,match="TRACK_BINDING"):
        compile_intent(d,graph,normalize_progress_events,bind_states)
    d["library_plan"]["calls"][0]["operation"]["unit"]="m"
    result=compile_intent(d,graph,normalize_progress_events,bind_states)
    assert result[-1]["tracks"]["curve"][40]==.25
    b["derived_state_variables"]=[{"id":"derived","unit":"m","inputs":["position"],"expression":"position"}]
    d["state_bindings"][0]["state_id"]="derived"
    with pytest.raises(ValueError,match="STATE_OWNERSHIP"):
        compile_intent(d,graph,normalize_progress_events,bind_states)

def test_intent_compiler_does_not_guess_unknown_dependency_or_missing_plan():
    import pytest
    from app.scientific_intent_compiler import compile_intent,normalize_intent
    from app.library_structural import normalize_progress_events,bind_states
    _,graph,behavior,_=fixture()
    raw=behavior.model_dump(mode="json")
    with pytest.raises(ValueError,match="NUMERICAL_INTENT"):
        compile_intent(raw,graph,normalize_progress_events,bind_states)
    raw["constraints"][0]["depends_on"]=["unknown"]
    assert normalize_intent(raw)[0]["behavior"]["constraints"][0]["depends_on"]==["unknown"]
    with pytest.raises(ValueError,match="PHYSICAL_INTENT"):
        compile_intent(raw,graph,normalize_progress_events,bind_states)

def test_geometry_preflight_repair_changes_only_failed_module():
    import pytest
    from app.library_structural import patch_failed_geometry_module
    _,graph,_,_=fixture()
    before=graph.model_dump(mode="json")
    new=patch_failed_geometry_module(graph,"object",{"component_id":"object","module_code":"group.add(new THREE.Mesh(new THREE.SphereGeometry(1),new THREE.MeshBasicMaterial()));"})
    fixed=new.model_dump(mode="json")
    assert graph.model_dump(mode="json")==before
    assert fixed["parts"][0]["module_code"]!=before["parts"][0]["module_code"]
    fixed["parts"][0]["module_code"]=before["parts"][0]["module_code"]
    assert fixed==before
    with pytest.raises(ValueError):patch_failed_geometry_module(graph,"object",{"component_id":"wrong","module_code":"bad"})
    with pytest.raises(ValueError):patch_failed_geometry_module(graph,"object",{"component_id":"object","module_code":"bad","local_offset":[1,2,3]})

def test_shared_dependency_resolver_promotes_only_equivalent_derived_writer():
    from app.scientific_dependencies import resolve_dependencies,promote_equivalent_derived
    from app.physical_behavior import PhysicalBehaviorModel
    from app.scientific_library import evaluate
    import pytest
    model=PhysicalBehaviorModel.model_validate({"state_variables":[{"id":"progress","unit":"1","domain":[0,1],"rate_per_second":.2,"cyclic":True}],"derived_state_variables":[{"id":"input_value","unit":"m","inputs":["progress"],"expression":"1+2*progress","domain":[1,3]},{"id":"output_value","unit":"m","inputs":["input_value"],"expression":"2*input_value","domain":[2,6]}],"constraints":[],"events":[],"telemetry_targets":[],"clock_mode":"normalized_domain","duration_seconds":5})
    plan={"calls":[{"id":"calculated","capability":"expression","operation":{"expression":"2*input_value","unit":"m"}}]}
    binding=[{"state_id":"output_value","track_id":"calculated"}]
    resolved,edits=resolve_dependencies(model,plan,binding)
    assert [x["state_id"] for x in edits]==["progress","input_value","output_value"]
    w=evaluate(resolved)
    assert w["tracks"]["calculated"]==w["tracks"]["output_value"]
    promoted,audit=promote_equivalent_derived(model,binding,w)
    assert {s.id for s in promoted.state_variables}=={"progress","output_value"}
    assert [s.id for s in promoted.derived_state_variables]==["input_value"]
    assert audit[0]["max_sample_error"]==0 and not audit[0]["continuous_equivalence"]
    assert len(model.derived_state_variables)==2 and len(plan["calls"])==1
    w["tracks"]["calculated"][40]+=1
    with pytest.raises(ValueError,match="STATE_OWNERSHIP"):promote_equivalent_derived(model,binding,w)
    with pytest.raises(ValueError,match="library-owned state"):resolve_dependencies(model,plan,[{"state_id":"input_value","track_id":"calculated"}])

def test_dependency_resolver_never_invents_missing_parameters():
    from app.scientific_dependencies import resolve_dependencies
    from app.physical_behavior import PhysicalBehaviorModel
    from app.scientific_library import evaluate
    model=PhysicalBehaviorModel.model_validate({"state_variables":[{"id":"progress","unit":"1","domain":[0,1],"rate_per_second":1,"cyclic":False}],"constraints":[],"events":[],"telemetry_targets":[]})
    plan={"calls":[{"id":"curve","capability":"expression","operation":{"expression":"unknown*progress","unit":"1"}}]}
    resolved,edits=resolve_dependencies(model,plan,[])
    assert [x["state_id"] for x in edits]==["progress"]
    w=evaluate(resolved)
    assert any("unknown" in x.get("reason","") for x in w["receipts"] if x["status"]=="unresolved")

def test_phase_motion_contract_and_dependencies():
    import pytest
    from app.physical_behavior import PhysicalBehaviorModel,compile_behavior
    common={"state_variables":[{"id":"cycle","unit":"1","domain":[0,1],"rate_per_second":1,"cyclic":False}],"anchors":[{"id":"start","component_id":"frame","local_point":[0,0,0]},{"id":"end","component_id":"frame","local_point":[2,0,0]}],"events":[],"telemetry_targets":[]}
    constraints=[
      {"id":"contract","target_component_id":"body","type":"phase_scale","params":{"keyframes":[{"at":0,"value":[1,1,1]},{"at":.5,"value":[.8,.7,.8]},{"at":1,"value":[1,1,1]}]}},
      {"id":"hinge","target_component_id":"flap","type":"phase_hinge","params":{"state_var_id":"cycle","local_axis":[0,0,1],"keyframes":[{"at":0,"value":0},{"at":1,"value":1.2}]}},
      {"id":"flow","target_component_id":"marker","type":"phase_transport","params":{"waypoint_anchor_ids":["start","end"],"keyframes":[{"at":0,"value":0},{"at":1,"value":1}]}}]
    b=PhysicalBehaviorModel.model_validate({**common,"constraints":constraints})
    ir=compile_behavior(b,["frame","body","flap","marker"])
    assert ir["execution_order"].index("cycle")<ir["execution_order"].index("hinge")
    for key,value in [("local_axis",[0,0,0]),("keyframes",[{"at":0,"value":0},{"at":0,"value":1}])]:
        import copy
        bad=copy.deepcopy(constraints);bad[1]["params"][key]=value
        with pytest.raises(ValueError):PhysicalBehaviorModel.model_validate({**common,"constraints":bad})
    with pytest.raises(ValueError):compile_behavior(b,["frame","body","flap"])
    import copy
    bad=copy.deepcopy(constraints);bad[2]["params"]["waypoint_anchor_ids"]=["start","start"]
    with pytest.raises(ValueError):PhysicalBehaviorModel.model_validate({**common,"constraints":bad})

def test_semantic_motion_inventory_tracks_loss_without_certifying_physics():
    from app.library_structural import motion_intent_inventory,motion_repair_delta
    first={"behavior":{"constraints":[{"id":"move","type":"phase_translation","params":{}}],"events":[]},"state_bindings":[{"state_id":"x","track_id":"curve"}]}
    second={"behavior":{"constraints":[],"events":[{"id":"hide","effect":"visibility_toggle"}]},"state_bindings":[]}
    delta=motion_repair_delta(motion_intent_inventory(first),motion_intent_inventory(second))
    assert delta["removed_motion_ids"]==["move"] and delta["removed_bindings"]==[["x","curve"]]

def test_source_phase_windows_and_overlapping_writers():
    import copy,pytest
    from app.physical_behavior import PhysicalBehaviorModel,compile_behavior
    _,_,base,_=fixture()
    raw=base.model_dump(mode="json")
    raw["constraints"]=[
        {"id":"approach","type":"phase_translation","target_component_id":"object","params":{"keyframes":[{"at":0,"value":[0,0,0]},{"at":1,"value":[1,0,0]}]}},
        {"id":"attach","type":"phase_translation","target_component_id":"object","depends_on":["approach"],"params":{"keyframes":[{"at":0,"value":[1,0,0]},{"at":1,"value":[2,0,0]}]}}]
    def report(data):return compile_behavior(PhysicalBehaviorModel.model_validate(data),["object"])["dependency_inference"]
    assert report(raw)["conflicting_channel_writers"][0]["reason"]=="absolute_overwrite"
    gated=copy.deepcopy(raw)
    gated["constraints"][0]["active_windows"]=[[0,.5]]
    gated["constraints"][1]["active_windows"]=[[.5,1]]
    assert not report(gated)["conflicting_channel_writers"]
    assert report(gated)["disjoint_channel_writers"]
    gated["constraints"][1]["active_windows"]=[[.4,1]]
    assert report(gated)["conflicting_channel_writers"][0]["overlap_windows"]==[[.4,.5]]
    gated["constraints"][1]["active_windows"]=[[.4,.8],[.6,1]]
    with pytest.raises(ValueError):PhysicalBehaviorModel.model_validate(gated)

def test_conflict_repair_cannot_change_unrelated_scientific_state():
    from app.library_structural import conflict_repair_preserves
    _,_,b,_=fixture()
    a=b.model_copy(deep=True)
    a.state_variables[0].unit="s"
    assert not conflict_repair_preserves(b,a,{"move"})
    a=b.model_copy(deep=True)
    a.constraints[0].active_windows=[(0,.5)]
    assert conflict_repair_preserves(b,a,{"move"})

def test_scoped_repair_preserves_unrelated_fields_and_original():
    import copy,pytest
    from app.intent_repair import repair_scope,apply_scoped_patch
    from app.library_structural import normalize_progress_events
    _,_,base,_=fixture()
    behavior=base.model_dump(mode="json")
    behavior["constraints"].append({"id":"bad_scale","target_component_id":"object","type":"phase_scale","params":{"keyframes":[{"at":0,"value":[1,1,1]},{"at":1,"value":[0,0,0]}]}})
    raw={"behavior":behavior,"library_plan":{"parameters":[],"calls":[]},"state_bindings":[]}
    original=copy.deepcopy(raw)
    scope=repair_scope(raw,"PHYSICAL_INTENT:",normalize_progress_events)
    assert list(scope["slots"])==["constraint:bad_scale:params"]
    assert "[0.01,20]" in scope["issues"][0]["message"]
    value={"keyframes":[{"at":0,"value":[1,1,1]},{"at":1,"value":[.5,.5,.5]}]}
    patched=apply_scoped_patch(scope,{"edits":[{"slot":"constraint:bad_scale:params","value":value}]})
    assert patched["behavior"]["constraints"][0]==raw["behavior"]["constraints"][0]
    assert patched["library_plan"]==raw["library_plan"]
    assert raw==original
    assert PhysicalBehaviorModel.model_validate(patched["behavior"])
    with pytest.raises(ValueError):apply_scoped_patch(scope,{"edits":[{"slot":"library_plan","value":{}}]})
    with pytest.raises(ValueError):apply_scoped_patch(scope,{"edits":[{"slot":"constraint:bad_scale:params","value":value},{"slot":"constraint:bad_scale:params","value":value}]})

def test_scoped_numerical_repair_never_edits_motion():
    from app.intent_repair import repair_scope,apply_scoped_patch
    from app.library_structural import normalize_progress_events
    _,_,base,_=fixture()
    raw={"behavior":base.model_dump(mode="json"),"library_plan":{"calls":[]},"state_bindings":[]}
    scope=repair_scope(raw,"STATE_OWNERSHIP: conflicting tracks",normalize_progress_events)
    assert scope["kind"]=="numerical_fields"
    patched=apply_scoped_patch(scope,{"edits":[{"slot":"state_bindings","value":[{"state_id":"position","track_id":"curve"}]}]})
    assert patched["behavior"]==raw["behavior"]
    assert not raw["state_bindings"]

def test_native_lesson_clock_does_not_accept_unrelated_rate():
    from app.scientific_intent_compiler import compile_intent
    from app.library_structural import normalize_progress_events
    plan,graph,b,_=fixture()
    raw=b.model_dump(mode="json")
    raw["state_variables"][0].update(id="progress",unit="fraction")
    raw["constraints"][0]["params"].update(inputs=["progress"],expression="progress")
    envelope={"behavior":raw,"library_plan":{"calls":[{"id":"rate","capability":"expression","operation":{"expression":"2+p","unit":"1/s"}}]},"state_bindings":[{"state_id":"progress","track_id":"rate"}]}
    result,lp,bindings,edits,w=compile_intent(envelope,graph,normalize_progress_events,bind_states)
    assert result.state_variables[0].unit=="1" and not bindings
    assert w["tracks"]["rate"][40]==2.5
    assert w["unresolved_requested_clock_bindings"][0]["requested_track_id"]=="rate"
    lesson,audit=compile_lesson(plan,graph,result,w,bindings)
    assert audit["unresolved_requested_clock_bindings"]
    assert envelope["state_bindings"]==[{"state_id":"progress","track_id":"rate"}]

def test_unknown_law_family_requires_exact_unique_signature():
    from app.scientific_intent_compiler import normalize_intent
    _,_,b,_=fixture()
    inputs={k:{"value":1,"unit":"1","provenance":"illustrative","evidence":"fixture"} for k in ("vmax","substrate","km")}
    raw={"behavior":b.model_dump(mode="json"),"library_plan":{"calls":[{"id":"r","capability":"michaelis_net","inputs":inputs}]},"state_bindings":[]}
    normal,edits=normalize_intent(raw)
    assert normal["library_plan"]["calls"][0]["capability"]=="michaelis_menten"
    raw["library_plan"]["calls"][0]["capability"]="unrelated_law"
    normal,_=normalize_intent(raw)
    assert normal["library_plan"]["calls"][0]["capability"]=="unrelated_law"

def test_explicit_physical_clock_import_requires_same_duration_and_no_wrap():
    import pytest
    from app.scientific_dependencies import resolve_dependencies
    _,_,b,_=fixture()
    raw=b.model_dump(mode="json")
    raw.update(clock_mode="physical_time",duration_seconds=2)
    raw["state_variables"][0].update(unit="s",domain=[0,2],rate_per_second=1,cyclic=True)
    b=PhysicalBehaviorModel.model_validate(raw)
    plan={"duration_seconds":2,"calls":[{"id":"curve","capability":"expression","operation":{"expression":"position","unit":"s"}}]}
    resolved,edits=resolve_dependencies(b,plan,[])
    w=evaluate(resolved)
    assert w["tracks"]["position"]==pytest.approx([i/40 for i in range(81)],rel=1e-12,abs=1e-12)
    bad={**plan,"duration_seconds":3}
    with pytest.raises(ValueError):resolve_dependencies(b,bad,[])
    raw["state_variables"][0]["rate_per_second"]=2
    with pytest.raises(ValueError):resolve_dependencies(PhysicalBehaviorModel.model_validate(raw),plan,[])

def test_hybrid_motion_preserves_exact_geometry_and_bypasses_behavior():
    import pytest
    from app.library_ai_motion import compile_ai_motion
    from app.structural_scene3d import assemble_payload
    plan,graph,_,_=fixture()
    original=graph.model_dump(mode="json")
    lesson,audit=compile_ai_motion(plan,graph,{"motion_code":"parts.object.position.x += p;"})
    def payload(lesson):return json.loads(lesson["world_code"][len("return api.assembleGraph("):-2])
    assert payload(lesson)["parts"]==payload(assemble_payload(plan,graph))["parts"]
    assert payload(lesson)["motion_code"]=="parts.object.position.x += p;"
    assert payload(lesson)["motion_mode"]=="ai_authored_transform_only"
    assert "behavior" not in payload(lesson) and not audit["library_motion_enabled"]
    assert graph.model_dump(mode="json")==original
    with pytest.raises(ValueError):compile_ai_motion(plan,graph,{"motion_code":"parts.object.position.x=p;","parts":[]})

def test_geometry_master_contract_has_all_helpers_and_relevant_order():
    from app.library_geometry_contracts import CONTRACT,geometry_master_prompt
    plan,_,_,_=fixture()
    text=geometry_master_prompt(plan,"curved tube path cable")
    assert "GEOMETRY OPERATING CONTRACT v1" in text and "THREE.MeshStandardMaterial" in text
    assert all("api."+r["id"]+"(" in text and r["example"] in text for r in CONTRACT["operations"])
    assert text.index("api.sweep(points")<text.index("api.indexedMesh(vertices")

def test_truncated_lesson_metadata_keeps_every_completed_part():
    from app.library_structural import completed_geometry_prefix,repair_geometry_steps
    _,graph,_,_=fixture()
    prefix=graph.model_dump(mode="json",exclude={"placement_contract"});prefix.pop("steps");prefix["motion_code"]=""
    raw=json.dumps(prefix)[:-1]+',"steps":[{"title":"unfinished'
    recovered=completed_geometry_prefix(raw)
    assert recovered==prefix
    candidate,proposals=repair_geometry_steps(recovered,{"steps":[{"title":"Fixed metadata","narration":"Observe the component."}]})
    assert candidate.parts==graph.parts
    assert candidate.motion_code==""
    import pytest
    with pytest.raises(ValueError):repair_geometry_steps(recovered,{"steps":[{"title":"Metadata","narration":"Observe."}],"parts":[]})
    assert completed_geometry_prefix('{"parts":[{"id":"incomplete') is None
    assert completed_geometry_prefix(json.dumps({**prefix,"steps":[{"title":"Complete","narration":"Complete"}]})) is None

def test_independent_geometry_and_lesson_metadata_have_disjoint_write_ownership():
    import pytest
    from app.library_structural import geometry_draft,repair_geometry_steps
    from app.structural_scene3d import assemble_payload
    plan,g,_,_=fixture()
    raw=g.model_dump(mode="json",exclude={"steps","placement_contract"})
    raw["motion_code"]=""
    draft=geometry_draft(raw)
    with pytest.raises(ValueError):geometry_draft({**raw,"steps":[]})
    with pytest.raises(ValueError):repair_geometry_steps(draft,{"steps":[],"parts":[]})
    locked={**draft,"placement_contract":"single_owner_v1"}
    repaired,_=repair_geometry_steps(locked,{"steps":[{"title":"Independent lesson","narration":"Observe the geometry."}]})
    assert repaired.parts==g.parts
    payload=json.loads(assemble_payload(plan,repaired)["world_code"][len("return api.assembleGraph("):-2])
    assert payload["placement_contract"]=="single_owner_v1"
    assert payload["parts"][0]["module_code"]==g.parts[0].module_code
