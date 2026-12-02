import pytest
from app.physical_behavior import PhysicalBehaviorModel,behavior_diagnostics,check_expression

def fixture():
    return {"state_variables":[{"id":"drive","unit":"rad","domain":[0,12.566370614],"rate_per_second":1,"cyclic":True}],
            "anchors":[{"id":"fixed","component_id":"guide","local_point":[0,0,0]},{"id":"moving","component_id":"slider","local_point":[0,0,0]},{"id":"pin","component_id":"rotor","local_point":[1,0,0]}],
            "constraints":[{"id":"rotate","type":"driven_rotation","target_component_id":"rotor","params":{"state_var_id":"drive","axis":[0,0,1]}},
                           {"id":"slide","type":"guided_translation","target_component_id":"slider","depends_on":["rotate"],"params":{"mode":"link_projection","guide_origin":"fixed","guide_axis":[0,1,0],"target_anchor_id":"moving","driver_anchor_id":"pin","link_length":4}},
                           {"id":"bridge","type":"two_anchor_connection","target_component_id":"link","depends_on":["slide","rotate"],"params":{"anchor_a_id":"pin","anchor_b_id":"moving","local_endpoint_a":[0,-2,0],"local_endpoint_b":[0,2,0]}}],
            "events":[{"id":"pulse","state_var_id":"drive","active_intervals":[[13,14],[12,13],[1,2],[0,0]],"target_component_id":"rotor","effect":"emissive_pulse","effect_params":{}}],
            "telemetry_targets":[{"metric":"joint_separation","source_id":"bridge","expected_behavior":"Approximately zero"}]}

def test_order_and_event_reachability():
    m=PhysicalBehaviorModel.model_validate(fixture())
    d=behavior_diagnostics(m,["guide","slider","rotor","link"])
    assert d["constraint_order"]==["rotate","slide","bridge"]
    assert d["unresolved_bindings"]==[]
    assert [x["status"] for x in d["event_intervals"]]==["unreachable","partially_reachable","reachable","instant_only"]
    assert d["runtime_execution"]=="available_standalone"

def test_unknown_binding_and_cycle_reported_not_silently_fixed():
    raw=fixture();raw["constraints"][0]["depends_on"]=["bridge"]
    raw["constraints"][1]["params"]["driver_anchor_id"]="nonexistent"
    d=behavior_diagnostics(PhysicalBehaviorModel.model_validate(raw),["guide","slider","rotor","link"])
    assert d["dependency_error"]
    assert d["unresolved_bindings"][0]["value"]=="nonexistent"

def test_params_are_typed_and_reject_unknown_fields():
    raw=fixture();raw["constraints"][0]["params"]["axis"]=[0,0,0]
    with pytest.raises(ValueError):PhysicalBehaviorModel.model_validate(raw)
    raw=fixture();raw["constraints"][0]["params"]["typo"]=1
    with pytest.raises(ValueError):PhysicalBehaviorModel.model_validate(raw)

@pytest.mark.parametrize("expression",["__import__('os')","drive.__class__","drive[0]","open('x')","lambda:1","sin(drive,2)","unknown+1"])
def test_expression_disallows_nonmath(expression):
    with pytest.raises(ValueError):check_expression(expression,["drive"])

def test_safe_expression_contract():
    check_expression("1 + 0.2 * sin(drive) + sqrt(4)",["drive"])

def test_reversed_interval_requires_explicit_split():
    raw=fixture();raw["events"][0]["active_intervals"]=[[4,1]]
    with pytest.raises(ValueError):PhysicalBehaviorModel.model_validate(raw)

def test_schema_exports_discriminated_primitives():
    schema=PhysicalBehaviorModel.model_json_schema()
    assert schema["additionalProperties"] is False
    assert schema["properties"]["constraints"]["items"]["discriminator"]["propertyName"]=="type"
    assert schema["properties"]["events"]["items"]["discriminator"]["propertyName"]=="effect"


def test_derived_predicate_and_spatial_dag():
    from app.physical_behavior import compile_behavior
    raw=fixture()
    raw["derived_state_variables"]=[{"id":"voltage","unit":"V","inputs":["drive"],"expression":"5*sin(drive)"}]
    raw["events"].append({"id":"conduct","predicate":{"inputs":["voltage"],"expression":"voltage > 0.7"},"target_component_id":"rotor","effect":"visibility_toggle","effect_params":{}})
    raw["constraints"].append({"id":"wave","type":"spatial_expression","target_component_id":"link","params":{"inputs":["drive"],"expression":"0.1*sin(x-drive)","displacement_axis":[0,1,0],"max_displacement":0.2}})
    m=PhysicalBehaviorModel.model_validate(raw)
    payload=compile_behavior(m,["guide","slider","rotor","link"])
    seq=payload["execution_order"]
    assert seq.index("drive")<seq.index("voltage")<seq.index("conduct")
    assert payload["derived_state_variables"][0]["ir"][0]=="bin"
    assert payload["constraints"][-1]["params"]["ir"][0]=="bin"

def test_derived_cycle_and_predicate_unknown_input():
    raw=fixture()
    raw["derived_state_variables"]=[{"id":"v","unit":"V","inputs":["w"],"expression":"w+1"},{"id":"w","unit":"V","inputs":["v"],"expression":"v+1"}]
    d=behavior_diagnostics(PhysicalBehaviorModel.model_validate(raw),["guide","slider","rotor","link"])
    assert d["dependency_error"]

def test_predicate_cannot_access_objects():
    raw=fixture()
    raw["events"][0].pop("state_var_id");raw["events"][0].pop("active_intervals")
    raw["events"][0]["predicate"]={"inputs":["drive"],"expression":"drive.__class__ == 1"}
    with pytest.raises(ValueError):PhysicalBehaviorModel.model_validate(raw)


@pytest.mark.parametrize("mode",["direct_state","link_projection"])
def test_guide_modes_are_mutually_exclusive(mode):
    raw=fixture()
    p=raw["constraints"][1]["params"]
    p["mode"]=mode
    p["state_var_id"]="drive";p["amplitude"]=1
    with pytest.raises(ValueError):PhysicalBehaviorModel.model_validate(raw)
    if mode=="direct_state":
        p.pop("driver_anchor_id");p.pop("link_length")
    else:
        p.pop("state_var_id");p.pop("amplitude")
    m=PhysicalBehaviorModel.model_validate(raw)
    from app.physical_behavior import compile_behavior
    assert compile_behavior(m,["guide","slider","rotor","link"])["constraints"][1]["params"]["mode"]==mode


def test_compile_error_exposes_missing_anchor_and_wrong_owner():
    import json
    from app.physical_behavior import compile_behavior
    raw=fixture()
    raw["constraints"][1]["params"]["guide_origin"]="guide"
    raw["constraints"][1]["params"]["target_anchor_id"]="pin"
    m=PhysicalBehaviorModel.model_validate(raw)
    with pytest.raises(ValueError) as exc:
        compile_behavior(m,["guide","slider","rotor","link"])
    details=json.loads(str(exc.value).split(": ",1)[1])
    errors={e["field"]:e for e in details["unresolved_bindings"]}
    assert errors["guide_origin"]["value"]=="guide"
    assert "fixed" in errors["guide_origin"]["allowed_ids"]
    assert errors["target_anchor_owner"]["actual_component_id"]=="rotor"
    assert errors["target_anchor_owner"]["expected_component_id"]=="slider"
    assert errors["target_anchor_owner"]["allowed_ids"]==["moving"]
    assert details["dependency_cycle"] is None


def test_compile_error_exposes_closed_dependency_cycle():
    import json
    from app.physical_behavior import compile_behavior
    raw=fixture()
    raw["constraints"][0]["depends_on"]=["bridge"]
    with pytest.raises(ValueError) as exc:
        compile_behavior(PhysicalBehaviorModel.model_validate(raw),["guide","slider","rotor","link"])
    details=json.loads(str(exc.value).split(": ",1)[1])
    cycle=details["dependency_cycle"]
    assert cycle[0]==cycle[-1]
    # A cycle witness can be shorter than the entire strongly connected group.
    explicit={c["id"]:c.get("depends_on",[]) for c in raw["constraints"]}
    assert all(b in explicit[a] for a,b in zip(cycle,cycle[1:]))
    groups=details["dependency_inference"]["dependency_cycles"]
    assert any(set(g["cycle_constraint_ids"])=={"rotate","slide","bridge"} for g in groups)
    assert not details["unresolved_bindings"]


def test_inferred_dependencies_through_ancestors_and_observer():
    from app.physical_behavior import compile_behavior
    raw=fixture()
    raw["constraints"][1]["depends_on"]=[]
    raw["constraints"][2]["depends_on"]=[]
    raw["anchors"][2]["component_id"]="pin_carrier"
    raw["constraints"].append({"id":"observe","type":"fixed_distance","target_component_id":"rotor","params":{"anchor_a_id":"pin","anchor_b_id":"moving","distance":4,"mode":"observe"}})
    parents={"guide":None,"slider":None,"rotor":None,"mid":"rotor","pin_carrier":"mid","link":None}
    ir=compile_behavior(PhysicalBehaviorModel.model_validate(raw),parents,parents)
    seq=ir["execution_order"]
    assert seq.index("rotate")<seq.index("slide")<seq.index("bridge")
    assert not ir["dependency_inference"]["requires_repair"]
    assert not ir["dependency_inference"]["multiple_writers"]
    assert ir["dependency_inference"]["write_signatures"]["observe"]==[]

def test_historical_ownership_inversion_projection():
    # Ownership and ancestry projection of archived run 46532024850.
    from app.behavior_dependencies import infer_dependencies
    data={"anchors":[{"id":"chamber_top","component_id":"combustion_chamber"},{"id":"piston_pin","component_id":"piston"},{"id":"crank_pin","component_id":"connecting_rod"}],
          "constraints":[{"id":"crank_rotation","type":"driven_rotation","target_component_id":"crankshaft","params":{}},
          {"id":"piston_slide","type":"guided_translation","target_component_id":"piston","params":{"guide_origin":"chamber_top","target_anchor_id":"piston_pin","driver_anchor_id":"crank_pin"}},
          {"id":"rod_connection","type":"two_anchor_connection","target_component_id":"connecting_rod","params":{"anchor_a_id":"piston_pin","anchor_b_id":"crank_pin"}}],"events":[]}
    parents={"engine_block":None,"combustion_chamber":"engine_block","piston":"engine_block","connecting_rod":"piston","crankshaft":"engine_block"}
    explicit={"crank_rotation":[],"piston_slide":["crank_rotation"],"rod_connection":["piston_slide","crank_rotation"]}
    preview,d=infer_dependencies(data,parents,explicit)
    cycle=d["dependency_cycles"][0]
    assert cycle["cycle_constraint_ids"]==["piston_slide","rod_connection"]
    assert cycle["classification"]=="anchor_ownership_inversion"
    assert d["ownership_inversions"][0]["anchor_id"]=="crank_pin"
    assert d["execution_status"]=="unresolved_preview"
    assert preview["rod_connection"]==["crank_rotation","piston_slide"]
    assert preview["piston_slide"]==["crank_rotation"]

def test_property_writers_and_event_channels():
    from app.physical_behavior import compile_behavior
    raw=fixture()
    raw["constraints"].append({"id":"shift","type":"custom_expression","target_component_id":"rotor","params":{"inputs":["drive"],"target_property":"position.x","expression":"drive"}})
    ir=compile_behavior(PhysicalBehaviorModel.model_validate(raw),["guide","slider","rotor","link"])
    assert not ir["dependency_inference"]["multiple_writers"]
    raw["constraints"].append({"id":"twist","type":"custom_expression","target_component_id":"rotor","params":{"inputs":["drive"],"target_property":"rotation.x","expression":"drive"}})
    ir=compile_behavior(PhysicalBehaviorModel.model_validate(raw),["guide","slider","rotor","link"])
    assert any(c["writers"]==["rotate","twist"] and not c["ordered"] for c in ir["dependency_inference"]["multiple_writers"])

def test_generic_scc_without_ownership_inversion():
    from app.behavior_dependencies import infer_dependencies
    data={"anchors":[{"id":"a0","component_id":"a"},{"id":"b0","component_id":"b"},{"id":"base0","component_id":"base"}],"constraints":[
        {"id":"move_a","type":"two_anchor_connection","target_component_id":"a","params":{"anchor_a_id":"base0","anchor_b_id":"b0"}},
        {"id":"move_b","type":"two_anchor_connection","target_component_id":"b","params":{"anchor_a_id":"base0","anchor_b_id":"a0"}}],"events":[]}
    _,d=infer_dependencies(data,{"a":None,"b":None,"base":None},{"move_a":[],"move_b":[]})
    assert d["dependency_cycles"][0]["classification"]=="coupled_closed_loop"
    assert d["dependency_cycles"][0]["classification_status"]=="suspected_not_scientifically_verified"


def test_normalized_progress_event_and_legacy_unit_warning():
    from app.physical_behavior import compile_behavior
    raw=fixture()
    event=raw["events"][0]
    event["active_intervals"]=[[.48,.52]]
    legacy=behavior_diagnostics(PhysicalBehaviorModel.model_validate(raw),["guide","slider","rotor","link"])
    assert legacy["event_coordinate_diagnostics"][0]["code"]=="suspected_normalized_interval_on_unnormalized_state"
    event["coordinate_space"]="state_variable"
    assert not behavior_diagnostics(PhysicalBehaviorModel.model_validate(raw),["guide","slider","rotor","link"])["event_coordinate_diagnostics"]
    event["coordinate_space"]="normalized_progress"
    with pytest.raises(ValueError):PhysicalBehaviorModel.model_validate(raw)
    event.pop("state_var_id")
    m=PhysicalBehaviorModel.model_validate(raw)
    d=behavior_diagnostics(m,["guide","slider","rotor","link"])
    assert not d["unresolved_bindings"] and not d["event_coordinate_diagnostics"]
    assert d["event_intervals"][0]["domain"]==[0.,1.]
    assert compile_behavior(m,["guide","slider","rotor","link"])["events"][0]["coordinate_space"]=="normalized_progress"
    event["active_intervals"]=[[.5,1.1]]
    with pytest.raises(ValueError):PhysicalBehaviorModel.model_validate(raw)

def test_ordered_absolute_writer_conflict_is_not_resolved_by_order_alone():
    from app.behavior_dependencies import infer_dependencies
    data={"anchors":[],"events":[],"constraints":[{"id":i,"type":"driven_rotation","target_component_id":"part","params":{}} for i in ("a","b")]}
    _,report=infer_dependencies(data,{},{"a":[],"b":["a"]})
    assert report["requires_repair"]
    assert report["conflicting_channel_writers"][0]["reason"]=="absolute_overwrite"


def test_coincident_joint_schema_and_binding():
    from app.physical_behavior import compile_behavior
    raw=fixture()
    pin={"id":"coincidence","type":"fixed_distance","target_component_id":"slider","params":{"anchor_a_id":"pin","anchor_b_id":"moving","distance":0,"mode":"observe"}}
    raw["constraints"].append(pin)
    assert compile_behavior(PhysicalBehaviorModel.model_validate(raw),["guide","rotor","slider","link"])
    pin["params"]["anchor_b_id"]="pin"
    with pytest.raises(ValueError):PhysicalBehaviorModel.model_validate(raw)
    pin["params"]["anchor_b_id"]="moving";pin["params"]["mode"]="move_target";pin["target_component_id"]="rotor"
    m=PhysicalBehaviorModel.model_validate(raw)
    assert any(x["field"]=="coincident_joint_owner" for x in behavior_diagnostics(m,["guide","rotor","slider","link"])["executable_physics_errors"])

def test_pin_normalization_and_geometry_guidance_preserves_unrelated_items():
    from app.coincident_joints import normalize_pin_observations,pin_geometry_guidance,pin_sample_audit
    raw=fixture();raw["anchors"] += [{"id":"end_a","component_id":"link","local_point":[0,-2,0]},{"id":"end_b","component_id":"link","local_point":[0,2,0]}]
    for ident,a,b in (("ja","end_a","pin"),("jb","end_b","moving")):
        raw["constraints"].append({"id":ident,"type":"two_anchor_connection","target_component_id":"link","params":{"anchor_a_id":a,"anchor_b_id":b,"local_endpoint_a":[0,0,0],"local_endpoint_b":[0,0,0]}})
    fixed,rows=normalize_pin_observations(raw,raw["anchors"])
    assert len(rows)==2 and fixed["constraints"][:3]==raw["constraints"][:3]
    assert fixed["events"]==raw["events"] and fixed["state_variables"]==raw["state_variables"]
    assert fixed["constraints"][3]["params"]["mode"]=="observe" and PhysicalBehaviorModel.model_validate(fixed)
    guidance=pin_geometry_guidance(fixed,raw["anchors"],[])
    assert guidance["bridge_candidates"][0]["local_span"]==4
    assert guidance["bridge_candidates"][0]["matching_bridge_ids"]==["bridge"]
    f=[{"progress":i/80,"anchor_positions":{"end_a":[0,0,0],"pin":[0,0,0],"end_b":[0,4,0],"moving":[0,5,0]}} for i in range(81)]
    result=pin_sample_audit(fixed,f,guidance)
    assert [r["status"] for r in result["joints"]]==["closed_by_samples","open_by_samples"]
    assert result["joints"][1]["peak_separation_scene_units"]==1
    assert pin_sample_audit(fixed,f[:-1],guidance)["joints"][0]["status"]=="unverified"
    assert normalize_pin_observations(fixed,raw["anchors"])[0]==fixed

def test_degenerate_bridge_without_target_owned_anchor_is_not_guessed():
    from app.coincident_joints import normalize_pin_observations
    raw=fixture();raw["constraints"][2]["params"]["local_endpoint_b"]=[0,-2,0]
    fixed,rows=normalize_pin_observations(raw,raw["anchors"])
    assert not rows and fixed==raw
    with pytest.raises(ValueError):PhysicalBehaviorModel.model_validate(fixed)


@pytest.mark.parametrize("owners", [("link","link"),("rotor","rotor"),("rotor","link"),("link","slider")])
def test_upgrade23a_rejects_nonexternal_rigid_bridge_owners(owners):
    import json
    from app.physical_behavior import compile_behavior
    raw=fixture()
    raw["anchors"].extend([{"id":"endpoint_a","component_id":owners[0],"local_point":[0,0,0]},
                           {"id":"endpoint_b","component_id":owners[1],"local_point":[0,1,0]}])
    raw["constraints"][2]["params"].update(anchor_a_id="endpoint_a",anchor_b_id="endpoint_b")
    model=PhysicalBehaviorModel.model_validate(raw)
    with pytest.raises(ValueError) as exc:
        compile_behavior(model,["guide","slider","rotor","link"])
    detail=json.loads(str(exc.value).split(": ",1)[1])
    failure=next(x for x in detail["unresolved_bindings"] if x["field"]=="external_bridge_anchor_ownership")
    assert failure["owner"]=="bridge"
    assert failure["actual_component_ids"]==list(owners)
    assert failure["code"]=="self_referential_bridge_endpoints"
    assert "pin" in failure["allowed_ids"] and "moving" in failure["allowed_ids"]

def test_upgrade23a_correct_external_owners_preserve_geometry_and_compile():
    from app.physical_behavior import compile_behavior
    raw=fixture()
    compiled=compile_behavior(PhysicalBehaviorModel.model_validate(raw),["guide","slider","rotor","link"])
    bridge=next(x for x in compiled["constraints"] if x["id"]=="bridge")
    assert bridge["params"]["anchor_a_id"]=="pin"
    assert bridge["params"]["anchor_b_id"]=="moving"
    assert bridge["params"]["local_endpoint_a"]==[0,-2,0]
    assert bridge["params"]["local_endpoint_b"]==[0,2,0]


def test_upgrade23_explicit_group_compiles_upstream_driver_before_both_members():
    from app.physical_behavior import compile_behavior
    raw=fixture()
    p=raw["constraints"][1]["params"]
    p.pop("driver_anchor_id");p.pop("link_length")
    p.update(mode="closed_loop",loop_group="mechanism",seed_displacement=4)
    raw["constraints"][2]["params"].update(loop_group="mechanism")
    ir=compile_behavior(PhysicalBehaviorModel.model_validate(raw),["guide","slider","rotor","link"])
    assert ir["coupled_groups"][0]["members"]==["bridge","slide"]
    assert ir["coupled_groups"][0]["source_state_ids"]==["drive"]
    assert ir["execution_order"].index("rotate")<min(ir["execution_order"].index(k) for k in ("bridge","slide"))
    assert ir["constraints"][1]["params"]["mode"]=="closed_loop"

def test_upgrade23_explicit_four_bar_dependency_cycle_collapses_only_declared_group():
    from app.physical_behavior import compile_behavior
    raw=fixture();raw["events"]=[];raw["telemetry_targets"]=[]
    raw["anchors"]=[a for a in raw["anchors"] if a["component_id"]!="slider"]
    raw["anchors"] += [{"id":"rocker_end","component_id":"rocker","local_point":[0,2,0]},
                       {"id":"coupler_end","component_id":"link","local_point":[0,2,0]}]
    raw["constraints"]=[raw["constraints"][0],
        {"id":"coupler","type":"two_anchor_connection","target_component_id":"link","params":{"anchor_a_id":"pin","anchor_b_id":"rocker_end","local_endpoint_a":[0,-2,0],"local_endpoint_b":[0,2,0],"loop_group":"loop","plane_normal":[0,0,1]}},
        {"id":"rocker_pose","type":"two_anchor_connection","target_component_id":"rocker","params":{"anchor_a_id":"fixed","anchor_b_id":"coupler_end","local_endpoint_a":[0,0,0],"local_endpoint_b":[0,2,0],"loop_group":"loop"}}]
    ir=compile_behavior(PhysicalBehaviorModel.model_validate(raw),["guide","rotor","link","rocker"])
    assert ir["dependency_inference"]["explicitly_coupled_cycles"]
    assert ir["dependency_inference"]["execution_status"]=="coupled_solver_pending_runtime"
    assert ir["coupled_groups"][0]["source_state_ids"]==["drive"]
    assert ir["execution_order"].index("rotate")<ir["execution_order"].index("coupler")

def test_upgrade23_continuous_event_profile_requires_nonzero_interval():
    from app.physical_behavior import compile_behavior
    raw=fixture()
    raw["events"]=[{"id":"lift","target_component_id":"rotor","state_var_id":"drive","active_intervals":[[1,2]],"effect":"custom_property","effect_params":{"property":"position.y","inactive_value":0,"active_value":.2,"easing":"smoothstep_pulse"}}]
    ir=compile_behavior(PhysicalBehaviorModel.model_validate(raw),["guide","slider","rotor","link"])
    assert ir["events"][0]["effect_params"]["easing"]=="smoothstep_pulse"
    raw["events"][0]["active_intervals"]=[[1,1]]
    with pytest.raises(ValueError,match="continuous pulse"):
        compile_behavior(PhysicalBehaviorModel.model_validate(raw),["guide","slider","rotor","link"])
