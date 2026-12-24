import copy
import json
import pytest
from pydantic import ValidationError
from app.behavior_patch import BehaviorPatchProposal,apply_patch,schema_scope,physical_scope,normalize_telemetry,digest
from app.spatial_interfaces import BehaviorProposal

def model():
    return {"state_variables":[{"id":"angle","unit":"rad","domain":[0,6.28],"rate_per_second":6.28,"cyclic":True}],
            "constraints":[{"id":"rotation","type":"driven_rotation","target_component_id":"driver","params":{"state_var_id":"angle","axis":[0,0,1]}},
            {"id":"link","type":"two_anchor_connection","target_component_id":"rod","params":{"anchor_a_id":"a","anchor_b_id":"b","local_endpoint_a":[0,.2,0],"local_endpoint_b":[0,-.2,0],"stretch_mode":"rigid"}}],
            "events":[{"id":"gate","effect":"visibility_toggle","target_component_id":"gatepart","effect_params":{"active":True,"inactive":False}}],
            "telemetry_targets":[{"metric":"angular_displacement","source_id":"angle","expected_behavior":"Rotation"}]}
def errors(raw):
    with pytest.raises(ValidationError) as exc:BehaviorProposal.model_validate(raw)
    return exc.value.errors(include_url=False,include_context=False,include_input=False)

def test_schema_patch_preserves_unrelated_items_even_with_collateral_request():
    raw=model();before=copy.deepcopy(raw)
    gate=copy.deepcopy(raw["events"][0]);gate["predicate"]={"inputs":["angle"],"expression":"angle > 0"}
    link=copy.deepcopy(raw["constraints"][1]);link["params"]["local_endpoint_a"]=[0,.1,0]
    p=BehaviorPatchProposal.model_validate({"upsert_events":[gate],"upsert_constraints":[link]})
    merged,audit=apply_patch(raw,p,schema_scope(raw,errors(raw)))
    BehaviorProposal.model_validate(merged)
    assert raw==before and merged["constraints"]==raw["constraints"]
    assert audit["rejected"][0]["id"]=="link"
    assert any(x["id"]=="link" and x["sha256"]==digest(raw["constraints"][1]) for x in audit["preserved"])

def test_telemetry_normalization_unique_and_ambiguous():
    raw=model();merged,audit=normalize_telemetry(raw,["driver","rod"])
    assert merged["telemetry_targets"][0]["source_id"]=="rotation"
    assert raw["telemetry_targets"][0]["source_id"]=="angle"
    assert audit[0]["status"]=="normalized_unique_rotation_driver"
    raw["constraints"].append(dict(raw["constraints"][0],id="rotation2"))
    merged,audit=normalize_telemetry(raw,["driver","rod"])
    assert merged==raw and audit[0]["candidate_ids"]==["rotation","rotation2"]

def test_physical_scope_permits_implicated_link_but_not_unrelated_rotation():
    raw=model();p=BehaviorPatchProposal.model_validate({"upsert_constraints":raw["constraints"]})
    scope=physical_scope(raw,{},{"diagnostics":[{"constraint_id":"link"}]},{},{})
    merged,audit=apply_patch(raw,p,scope)
    assert audit["rejected"][0]["id"]=="rotation"
    assert audit["edits"][0]["id"]=="link"

def test_explicit_interface_requests_preserve_prior_requests():
    raw=model();raw["proposed_spatial_interfaces"]={"new_anchors":[{"id":"a","component_id":"driver","local_point":[1,0,0]}]}
    scope=physical_scope(raw,{}, {},{}, {})
    patch=BehaviorPatchProposal.model_validate({"proposed_spatial_interfaces":{"new_anchors":[{"id":"b","component_id":"rod","local_point":[0,0,0]}]}})
    merged,audit=apply_patch(raw,patch,scope)
    assert merged["proposed_spatial_interfaces"]["new_anchors"][0]==raw["proposed_spatial_interfaces"]["new_anchors"][0]
    assert len(merged["proposed_spatial_interfaces"]["new_anchors"])==2

def test_schema_patch_rejects_unrelated_interface_requests():
    raw=model();scope=schema_scope(raw,errors(raw))
    p=BehaviorPatchProposal.model_validate({"proposed_spatial_interfaces":{"new_anchors":[{"id":"a","component_id":"driver","local_point":[1,0,0]}]}})
    merged,audit=apply_patch(raw,p,scope)
    assert "proposed_spatial_interfaces" not in merged and audit["rejected"]


def test_archived_run23_incremental_replay():
    from pathlib import Path
    from scripts.behavior_patch_replay import replay
    r=replay(Path(__file__).parent/"fixtures"/"behavior-patch-run23.json")
    assert len(r["schema_errors"])==2
    assert r["constraints_unchanged"] and r["states_unchanged"]
    assert r["telemetry_normalizations"][0]["after"]=="crank_drive"
    old=r["old_full_replacement"]["endpoint_consistency"]
    new=r["incremental_repair"]["endpoint_consistency"]
    assert old["connections"][0]["world_endpoint_span"]==pytest.approx(.3)
    assert new["connections"][0]["world_endpoint_span"]==pytest.approx(.4)
    assert any(x["code"]=="rigid_endpoint_span_mismatch" for x in old["diagnostics"])
    assert not new["diagnostics"]
    unresolved=r["incremental_repair"]["unresolved_bindings"]
    assert len(unresolved)==2
    by_field={row["field"]:row for row in unresolved}
    assert by_field["guide_origin"]["value"]=="engine_block"
    assert by_field["external_bridge_anchor_ownership"]["code"]=="self_referential_bridge_endpoints"
    assert r["incremental_repair"]["dependency_inference"]["ownership_inversions"]


def test_ownership_guidance_uses_actual_frames_and_does_not_invent_owner():
    from app.behavior_patch import ownership_repair_guidance
    data=model()
    data["anchors"]=[{"id":"a","component_id":"rod","local_point":[0,0,0]}]
    data["constraints"].append({"id":"slide","type":"guided_translation","target_component_id":"follower","depends_on":["rotation","link"],"params":{"driver_anchor_id":"a"}})
    data["constraints"][1]["depends_on"]=["slide"]
    inf={"ownership_inversions":[{"constraint_id":"slide","anchor_id":"a","target_component_id":"follower","owner_component_id":"rod"}],"dependency_cycles":[{"cycle_constraint_ids":["link","slide"]}]}
    def frame(i,x):return {"id":i,"matrix_world":[1,0,0,0,0,1,0,0,0,0,1,0,x,0,0,1],"local_bounds":{"min":[-2]*3,"max":[2]*3}}
    g=ownership_repair_guidance(data,inf,[frame("driver",0),frame("rod",1)],{"rod":"follower"})
    assert len(g[0]["driver_candidates"])==1
    d=g[0]["driver_candidates"][0]
    assert d["component_id"]=="driver" and d["off_axis_local"]
    assert d["prospective_transfer_local_point"]==[1,0,0]
    assert d["transfer_request"]["from_component_id"]=="rod"
    assert g[0]["anchor_reader_ids"]==["link","slide"]
    scope=physical_scope(data,{"dependency_inference":inf},{},{"diagnostics":[{"code":"stationary_constrained_component","constraint_id":"slide"}]},{},g)
    assert set(scope["ids"]["constraints"])=={"link","slide"}
    assert scope["ownership_repair_guidance"] and scope["stationary_target_guidance"]
    g2=ownership_repair_guidance(data,inf,[frame("driver",0),frame("rod",0)])
    assert not g2[0]["driver_candidates"][0]["off_axis_local"]


def test_lenient_patch_keeps_valid_events_and_retries_only_failed_link():
    from app.behavior_patch import parse_lenient_patch,retry_scope
    raw=model()
    raw["constraints"][1]["params"]["local_endpoint_b"]=[0,.2,0]
    valid=copy.deepcopy(raw["events"][0]);valid["predicate"]={"inputs":["angle"],"expression":"angle > 0"}
    bad=copy.deepcopy(raw["constraints"][1])
    frames=[{"id":"rod","local_bounds":{"min":[-1,-1,-1],"max":[1,1,1]}}]
    scope=schema_scope(raw,errors(raw))
    patch,rejected=parse_lenient_patch({"upsert_constraints":[bad],"upsert_events":[valid]},frames)
    merged,audit=apply_patch(raw,patch,scope)
    assert len(audit["edits"])==1 and audit["edits"][0]["id"]=="gate"
    assert len(rejected)==1 and rejected[0]["id"]=="link"
    assert rejected[0]["errors"][0]["loc"][:2]==["upsert_constraints",0]
    assert "distinct points" in rejected[0]["errors"][0]["msg"]
    assert rejected[0]["target_rest_frame"]==frames[0]
    assert len(errors(merged))==1
    narrow=retry_scope(scope,rejected)
    fixed=copy.deepcopy(bad);fixed["params"]["local_endpoint_b"]=[0,-.2,0]
    collateral=copy.deepcopy(valid);collateral["predicate"]["expression"]="angle < 0"
    p,rejected2=parse_lenient_patch({"upsert_constraints":[fixed],"upsert_events":[collateral]})
    result,audit2=apply_patch(merged,p,narrow)
    assert not rejected2 and result["events"]==merged["events"]
    assert audit2["rejected"][0]["id"]=="gate"
    BehaviorProposal.model_validate(result)

def test_lenient_duplicate_and_bad_nested_interface_do_not_erase_valid_siblings():
    from app.behavior_patch import parse_lenient_patch
    raw=model()
    good=copy.deepcopy(raw["constraints"][0])
    bad={"id":"bad","component_id":"driver","local_point":[0,0]}
    anchor={"id":"good","component_id":"driver","local_point":[1,0,0]}
    p,rejected=parse_lenient_patch({"upsert_constraints":[good,good],"proposed_spatial_interfaces":{"new_anchors":[bad,anchor]},"duration_seconds":-1})
    assert not p.upsert_constraints
    assert [a.id for a in p.proposed_spatial_interfaces.new_anchors]==["good"]
    assert len(rejected)==4

def test_lenient_retry_whitelist_limits_new_ids():
    from app.behavior_patch import parse_lenient_patch,retry_scope
    raw=model();scope=physical_scope(raw,{}, {},{}, {})
    bad={"id":"new","type":"driven_rotation","target_component_id":"driver","params":{"state_var_id":"angle","axis":[0,0,0]}}
    p,rejected=parse_lenient_patch({"upsert_constraints":[bad]})
    narrowed=retry_scope(scope,rejected)
    corrected=copy.deepcopy(bad);corrected["params"]["axis"]=[0,0,1]
    p,invalid=parse_lenient_patch({"upsert_constraints":[corrected,dict(corrected,id="other")],"justification":"Explicit correction"})
    merged,audit=apply_patch(raw,p,narrowed)
    assert [e["id"] for e in audit["edits"]]==["new"]
    assert [e["id"] for e in audit["rejected"]]==["other"]


def test_component_telemetry_resolves_compatible_actor_and_quarantines_unrelated():
    from app.physical_behavior import compile_behavior,behavior_diagnostics
    from app.spatial_interfaces import BehaviorProposal
    raw=model()
    raw["events"][0]["predicate"]={"inputs":["angle"],"expression":"angle > 0"}
    # Telemetry resolution requires an independently valid physical fixture.
    raw["anchors"]=[{"id":"a","component_id":"driver","local_point":[0,0,0]},{"id":"b","component_id":"gatepart","local_point":[0,1,0]}]
    raw["telemetry_targets"]=[{"metric":"joint_separation","source_id":"rod","expected_behavior":"Link"},
                              {"metric":"joint_separation","source_id":"gatepart","expected_behavior":"Unrelated"},
                              {"metric":"event_activation_count","source_id":"gatepart","expected_behavior":"Gate"},
                              {"metric":"angular_displacement","source_id":"driver","expected_behavior":"Rotation"}]
    m=BehaviorProposal.model_validate(raw);parts=["driver","rod","gatepart"]
    merged,a=normalize_telemetry(raw,parts)
    assert [t["source_id"] for t in merged["telemetry_targets"]]==["link","gatepart","gate","rotation"]
    d=behavior_diagnostics(m,parts)
    assert not d["executable_physics_errors"] and len(d["telemetry_binding_warnings"])==1
    ir=compile_behavior(m,parts)
    assert [t["source_id"] for t in ir["telemetry_targets"]]==["link","gate","rotation"]
    assert ir["telemetry_binding_warnings"][0]["value"]=="gatepart"
    assert m.telemetry_targets[1].source_id=="gatepart"

def test_ambiguous_component_probe_is_quarantined_and_physics_remains_strict():
    from app.physical_behavior import compile_behavior
    raw=model();raw["constraints"]=[raw["constraints"][0],dict(raw["constraints"][0],id="second")]
    raw["events"]=[];raw["telemetry_targets"]=[{"metric":"angular_displacement","source_id":"driver","expected_behavior":"Uncertain driver"}]
    m=BehaviorProposal.model_validate(raw)
    ir=compile_behavior(m,["driver"])
    assert not ir["telemetry_targets"] and ir["telemetry_binding_warnings"][0]["candidate_ids"]==["rotation","second"]
    with pytest.raises(ValueError):compile_behavior(m,["other"])

def test_reparent_patch_scope_and_static_contract_scope():
    from app.behavior_patch import parse_lenient_patch
    raw=model()
    d={"dependency_inference":{"hierarchy_induced_cycles":[{"component_id":"rod"}]}}
    process={"static_rotation_checks":[{"status":"contradicted","actor_ids":["rotation"],"state_ids":["angle"]}]}
    scope=physical_scope(raw,d,{}, {},{},process=process)
    assert scope["ids"]["state_variables"]==["angle"] and scope["ids"]["constraints"]==["rotation"]
    p,rejected=parse_lenient_patch({"proposed_spatial_interfaces":{"reparent_requests":[{"component_id":"rod","new_parent_id":None,"justification":"Independent motion"},{"component_id":"driver","new_parent_id":"rod","justification":"Unrelated"}]}})
    merged,audit=apply_patch(raw,p,scope)
    assert not rejected and [r["component_id"] for r in merged["proposed_spatial_interfaces"]["reparent_requests"]]==["rod"]
    assert audit["rejected"][0]["id"]=="driver"

def test_atomic_cross_primitive_replacement_scope_and_preservation():
    from app.behavior_patch import parse_lenient_patch
    raw=model()
    raw["events"][0]["predicate"]={"inputs":["angle"],"expression":"angle > 0"}
    raw["constraints"].append({"id":"indicator","type":"custom_expression","target_component_id":"indicatorpart","params":{"inputs":["angle"],"target_property":"visible","expression":"angle > 0"}})
    scope=schema_scope(raw,errors(raw))
    replacement={"id":"indicator","target_component_id":"indicatorpart","effect":"visibility_toggle","effect_params":{"active":True,"inactive":False},"predicate":{"inputs":["angle"],"expression":"angle > 0"}}
    patch,invalid=parse_lenient_patch({"remove_constraint_ids":["indicator"],"upsert_events":[replacement],"justification":"Appearance indicator only"})
    assert not invalid
    merged,log=apply_patch(raw,patch,scope)
    assert len(log["cross_primitive_replacements"])==1
    assert merged["constraints"]==raw["constraints"][:2] and merged["events"][0]==raw["events"][0]
    BehaviorProposal.model_validate(merged)
    assert raw["constraints"][-1]["id"]=="indicator"

def test_atomic_replacement_rejects_bare_removal_and_locked_id():
    raw=model()
    scope=schema_scope(raw,errors(raw))
    patch=BehaviorPatchProposal.model_validate({"remove_constraint_ids":["rotation"],"upsert_events":[{"id":"rotation","target_component_id":"driver","effect":"visibility_toggle","effect_params":{"active":True,"inactive":False},"predicate":{"inputs":["angle"],"expression":"angle > 0"}}],"justification":"test"})
    merged,log=apply_patch(raw,patch,scope)
    assert not log["cross_primitive_replacements"] and merged["constraints"]==raw["constraints"] and merged["events"]==raw["events"]
    scope["ids"]["constraints"]=["rotation"]
    merged,log=apply_patch(raw,BehaviorPatchProposal(remove_constraint_ids=["rotation"]),scope)
    assert merged["constraints"]==raw["constraints"] and log["rejected"]

def test_atomic_replacement_rejects_dangling_typed_reference():
    raw=model()
    raw["constraints"][1]["depends_on"]=["rotation"]
    scope=physical_scope(raw,{},{"diagnostics":[{"constraint_id":"rotation"}]},{},{})
    patch=BehaviorPatchProposal.model_validate({"remove_constraint_ids":["rotation"],"upsert_events":[{"id":"rotation","target_component_id":"driver","effect":"visibility_toggle","effect_params":{"active":True,"inactive":False},"predicate":{"inputs":["angle"],"expression":"angle > 0"}}],"justification":"test"})
    merged,log=apply_patch(raw,patch,scope)
    assert not log["cross_primitive_replacements"] and merged["constraints"]==raw["constraints"]
    assert "typed references" in log["rejected"][0]["reason"]

def test_atomic_replacement_invalid_destination_does_not_remove_source():
    from app.behavior_patch import parse_lenient_patch
    raw=model();scope=physical_scope(raw,{},{"diagnostics":[{"constraint_id":"rotation"}]},{},{})
    patch,invalid=parse_lenient_patch({"remove_constraint_ids":["rotation"],"upsert_events":[{"id":"rotation","effect":"visibility_toggle"}],"justification":"test"})
    merged,log=apply_patch(raw,patch,scope)
    assert invalid and log["rejected"] and merged["constraints"]==raw["constraints"]

def test_atomic_state_to_derived_keeps_clock_and_references():
    raw=model();raw["events"][0]["predicate"]={"inputs":["angle"],"expression":"angle > 0"}
    raw["state_variables"].append({"id":"aux","unit":"rad","domain":[0,6.28],"rate_per_second":6.28,"cyclic":True})
    scope=physical_scope(raw,{},{"diagnostics":[{"state_id":"aux"}]},{},{})
    patch=BehaviorPatchProposal.model_validate({"remove_state_ids":["aux"],"upsert_derived_state_variables":[{"id":"aux","unit":"rad","inputs":["angle"],"expression":"angle","domain":[0,6.28]}],"justification":"Auxiliary state derives from independent clock"})
    merged,log=apply_patch(raw,patch,scope)
    assert len(log["cross_primitive_replacements"])==1 and merged["state_variables"]==raw["state_variables"][:1]
    BehaviorProposal.model_validate(merged)

def test_explicit_different_id_same_target_replacement():
    raw=model();raw["events"][0]["predicate"]={"inputs":["angle"],"expression":"angle > 0"}
    raw["constraints"].append({"id":"bad_visibility","type":"custom_expression","target_component_id":"driver","params":{"inputs":["angle"],"target_property":"visible","expression":"angle > 0"}})
    scope=schema_scope(raw,errors(raw))
    patch=BehaviorPatchProposal.model_validate({"remove_constraint_ids":["bad_visibility"],"replacement_ids":{"bad_visibility":"new_deform"},"upsert_constraints":[{"id":"new_deform","type":"spatial_expression","target_component_id":"driver","params":{"inputs":["angle"],"expression":"0.1*y*sin(angle)","displacement_axis":[0,1,0],"max_displacement":0.2}}],"justification":"Physical deformation rather than visibility"})
    merged,log=apply_patch(raw,patch,scope)
    assert log["cross_primitive_replacements"][0]["replacement_id"]=="new_deform"
    assert merged["constraints"][:2]==raw["constraints"][:2]
    BehaviorProposal.model_validate(merged)

def test_primitive_examples_validate_against_actual_schema():
    from app.behavior_patch import primitive_repair_examples
    examples=primitive_repair_examples({"semantic_repair_hints":["Visibility error"]})
    assert {x["type"] for x in examples}=={"spatial_expression","driven_rotation","guided_translation","directed_transport"}
    BehaviorPatchProposal.model_validate({"upsert_constraints":examples})

def test_inferred_unique_target_replacement_and_ambiguous_rejection():
    raw=model();raw["events"][0]["predicate"]={"inputs":["angle"],"expression":"angle > 0"}
    scope=physical_scope(raw,{}, {}, {}, {},process={"semantic_mechanism_checks":[{"target_component_id":"gatepart","action_family":"articulation","actor_ids":["gate"],"diagnostics":["missing_required_behavior_primitive"]}]})
    drive={"id":"hinge","type":"driven_rotation","target_component_id":"gatepart","params":{"state_var_id":"angle","axis":[0,0,1]}}
    payload={"remove_event_ids":["gate"],"upsert_constraints":[drive],"justification":"Physical articulation"}
    merged,log=apply_patch(raw,BehaviorPatchProposal.model_validate(payload),scope)
    assert log["inferred_replacement_pairs"]=={"gate":"hinge"} and merged["events"]==[]
    assert log["cross_primitive_replacements"][0]["replacement_id"]=="hinge"
    payload["upsert_constraints"].append({**drive,"id":"hinge2"})
    merged,log=apply_patch(raw,BehaviorPatchProposal.model_validate(payload),scope)
    assert not log["inferred_replacement_pairs"] and merged["events"]==raw["events"] and merged["constraints"]==raw["constraints"]

def test_consolidation_only_diagnosed_existing_writer():
    raw=model();raw["constraints"].append({**raw["constraints"][0],"id":"duplicate"})
    conflict={"code":"conflicting_channel_writers","writers":["duplicate","rotation"],"component_id":"driver","channels":["rotation","rotation"],"ordered":False}
    scope=physical_scope(raw,{"dependency_inference":{"conflicting_channel_writers":[conflict]}},{},{},{})
    patch=BehaviorPatchProposal.model_validate({"remove_constraint_ids":["duplicate"],"consolidate_into":{"duplicate":"rotation"},"justification":"Retain one equivalent rotation writer"})
    merged,log=apply_patch(raw,patch,scope)
    assert log["writer_consolidations"][0]["survivor_id"]=="rotation" and merged["constraints"]==raw["constraints"][:2]
    merged,log=apply_patch(raw,patch,physical_scope(raw,{},{},{},{}))
    assert merged["constraints"]==raw["constraints"] and not log["writer_consolidations"]

def test_motion_only_scope_keeps_anchors_and_hierarchy_frozen():
    from app.behavior_patch import motion_only_scope
    raw=model()
    scope={"stage":"physical","ids":{"state_variables":[],"derived_state_variables":[],"constraints":[],"events":[]},"allow_new":[],"telemetry_indices":[],"scalars":[],"interfaces":True,"reparent_component_ids":["driver"]}
    coverage={"component_mechanism_coverage":{"diagnostics":[{"component_id":"driver","status":"active_omitted","disposition":{"status":"active"}}]}}
    frozen=motion_only_scope(raw,scope,coverage)
    assert not frozen["interfaces"] and frozen["reparent_component_ids"]==[]
    assert frozen["ids"]["constraints"]==["rotation"]
    assert frozen["ids"]["state_variables"]==["angle"]
    assert scope["interfaces"] and not scope["ids"]["constraints"]
    patch=BehaviorPatchProposal.model_validate({"proposed_spatial_interfaces":{"new_anchors":[{"id":"new_anchor","component_id":"driver","local_point":[0,0,0],"justification":"test"}]},"justification":"test"})
    result,audit=apply_patch(raw,patch,frozen)
    assert not result.get("proposed_spatial_interfaces")
    assert any(r["group"]=="new_anchors" for r in audit["rejected"])

def test_joint_scope_routes_both_canonical_owners_without_ownership_inversion():
    from app.behavior_patch import rigid_joint_repair_guidance,physical_scope,motion_only_scope
    raw={"constraints":[{"id":"bridge","type":"two_anchor_connection","target_component_id":"link","params":{}},{"id":"drive","type":"driven_rotation","target_component_id":"driver","params":{}},{"id":"slide","type":"guided_translation","target_component_id":"follower","params":{}},{"id":"unrelated","type":"driven_rotation","target_component_id":"elsewhere","params":{}}]}
    resolved={**raw,"anchors":[{"id":"a","component_id":"driver","local_point":[0,1,0]},{"id":"b","component_id":"follower","local_point":[0,0,0]}]}
    endpoint={"connections":[{"constraint_id":"bridge","target_component_id":"link","stretch_mode":"rigid","anchor_ids":["a","b"],"declared_lengths":[{"constraint_id":"slide","length":2}]}],"sampled":{"connections":[{"constraint_id":"bridge","metrics":{"joint_separation_b":{"peak_relative":.625,"samples":81}}}],"diagnostics":[]},"diagnostics":[]}
    d={"dependency_inference":{"ownership_inversions":[]},"unresolved_bindings":[]}
    scope=physical_scope(raw,d,endpoint,{}, {},resolved_data=resolved)
    assert set(scope["ids"]["constraints"])=={"bridge","drive","slide"}
    assert scope["rigid_joint_repair_guidance"][0]["canonical_anchors"]==resolved["anchors"]
    assert motion_only_scope(raw,scope,{})["interfaces"] is False
    endpoint["sampled"]["connections"][0]["metrics"]["joint_separation_b"]["peak_relative"]=0
    assert not rigid_joint_repair_guidance(resolved,endpoint,{})


def test_upgrade24_reference_cluster_and_new_missing_symbol():
    from app.behavior_reference_graph import reference_graph,repair_clusters,binding_delta
    raw={"events":[{"id":"event_a","effect":"particle_flow","target_component_id":"marker","effect_params":{"transport_id":"flow"}}],"constraints":[]}
    before=reference_graph(raw,["marker"],[])
    assert before["unresolved"][0]["required_type"]=="directed_transport"
    raw["constraints"]=[{"id":"flow","type":"directed_transport","target_component_id":"marker","params":{"waypoint_anchor_ids":["missing","missing2"]}}]
    after=reference_graph(raw,["marker"],[])
    delta=binding_delta(before,after)
    assert delta["resolved_count"]==1 and len(delta["introduced"])==2
    groups=repair_clusters(after)
    assert len(groups)==1 and {a["id"] for a in groups[0]["actors"]}=={"event_a","flow"}

def test_upgrade24_provisional_anchor_not_canonical_until_reconciled():
    from app.behavior_reference_graph import reference_graph
    raw={"constraints":[{"id":"flow","type":"directed_transport","target_component_id":"marker","params":{"waypoint_anchor_ids":["new"]}}],
         "proposed_spatial_interfaces":{"new_anchors":[{"id":"new","component_id":"marker","local_point":[0,0,0],"justification":"Source-supported interface"}]}}
    assert reference_graph(raw,["marker"],[])["unresolved"]
    provisional=reference_graph(raw,["marker"],[],include_proposals=True)
    assert not provisional["unresolved"] and provisional["provisional_anchor_ids"]==["new"]

def test_upgrade24_promotes_only_measured_compatible_projection():
    from app.behavior_reference_graph import infer_coupled_groups
    from app.physical_behavior import PhysicalBehaviorModel,compile_behavior
    from test_physical_behavior import fixture
    import copy
    raw=fixture()
    parents={k:None for k in ["guide","slider","rotor","link"]}
    mat=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]
    frames=[{"id":k,"matrix_world":mat} for k in parents]
    out,records=infer_coupled_groups(raw,frames,parents)
    assert len(records)==1 and records[0]["measured_rigid_span"]==4
    assert raw["constraints"][1]["params"]["mode"]=="link_projection"
    ir=compile_behavior(PhysicalBehaviorModel.model_validate(out),parents,parents)
    assert ir["coupled_groups"] and ir["constraints"][1]["params"]["projection_seed"]["branch"]==1
    bad=copy.deepcopy(raw);bad["constraints"][1]["params"]["link_length"]=5
    assert infer_coupled_groups(bad,frames,parents)==(bad,[])


def test_upgrade24b1_atomic_rejected_removal_rolls_back_unpaired_additions():
    from app.behavior_patch import apply_atomic_patch,BehaviorPatchProposal,digest
    from test_physical_behavior import fixture
    import copy
    raw=fixture();before=digest(raw)
    extra=copy.deepcopy(raw["constraints"][2]);extra["id"]="competing_bridge"
    patch=BehaviorPatchProposal.model_validate({"remove_constraint_ids":["bridge"],"upsert_constraints":[extra],"justification":"Attempted replacement"})
    scope={"stage":"physical","ids":{"constraints":["bridge"]},"allow_new":["constraints"],"telemetry_indices":[],"scalars":[],"interfaces":False}
    out,report=apply_atomic_patch(raw,patch,scope)
    assert out==raw and digest(raw)==before
    assert not report["atomic_replacement_transaction"]["committed"]
    assert report["edits"]==[] and report["rolled_back_edits"]

def test_upgrade24b1_explicit_unreferenced_replacement_commits():
    from app.behavior_patch import apply_atomic_patch,BehaviorPatchProposal
    from test_physical_behavior import fixture
    import copy
    raw=fixture();raw["telemetry_targets"]=[]
    extra=copy.deepcopy(raw["constraints"][2]);extra["id"]="new_bridge"
    patch=BehaviorPatchProposal.model_validate({"remove_constraint_ids":["bridge"],"replacement_ids":{"bridge":"new_bridge"},"upsert_constraints":[extra],"justification":"Stable external endpoints"})
    scope={"stage":"physical","ids":{"constraints":["bridge"]},"allow_new":["constraints"],"telemetry_indices":[],"scalars":[],"interfaces":False}
    out,report=apply_atomic_patch(raw,patch,scope)
    assert report["atomic_replacement_transaction"]["committed"]
    assert {c["id"] for c in out["constraints"]}=={"rotate","slide","new_bridge"}

def test_upgrade24b1_physics_regression_without_dangling_ids():
    from app.behavior_reference_graph import binding_delta
    typed={"unresolved":[]}
    before={"executable_physics_errors":[{"owner":"a"}],"conflicting_channel_writers":[]}
    after={"executable_physics_errors":[{"owner":"a"},{"owner":"b"}],"conflicting_channel_writers":[{"writers":["a","b"]}]}
    d=binding_delta(typed,typed,before,after)
    assert not d["introduced"] and not d["committed"]
    assert set(d["physics"]["regressions"])=={"executable_physics_errors","conflicting_channel_writers"}
