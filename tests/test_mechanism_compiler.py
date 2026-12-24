import copy,math,pytest
from app.mechanism_compiler import MechanismGraph,compile_relationships,MechanismCompileError,scoped_declaration_change

def frame(i,x=0,y=0,z=0,angle=0):
    c,s=math.cos(angle),math.sin(angle)
    return {"id":i,"matrix_world":[c,s,0,0,-s,c,0,0,0,0,1,0,x,y,z,1]}
def A(i,c,p):return {"id":i,"component_id":c,"local_point":p}
def R(i,c,kind,**fields):return {"id":i,"component_id":c,"kind":kind,"source_note":"Fixture-defined physical relationship",**fields}
def joint(i,c,a,b):return {"id":i,"kind":"pin_joint","anchor_a_id":a,"anchor_b_id":b,"source_note":"Fixture physical pin"}
def state(i="phase",unit="normalized",domain=(0,1)):
    return {"id":i,"unit":unit,"domain":domain,"rate_per_second":1,"cyclic":False}
def fixture(kind):
    if kind=="slider":
        frames=[frame("ground"),frame("driver"),frame("follower",y=4),frame("link")]
        anchors=[A("origin","ground",[0,0,0]),A("pin","driver",[1,0,0]),A("tip","follower",[0,0,0]),A("end_a","link",[0,-2,0]),A("end_b","link",[0,2,0])]
        relations=[R("rotate","driver","rotary_actuator",axis_local=[0,0,1],angle_state_id="phase",angle_per_state_unit=720,angle_unit="deg",offset_rad=math.pi/2),
            R("slide","follower","prismatic_slider",guide_anchor_id="origin",moving_anchor_id="tip",axis=[0,1,0],axis_space="world"),
            joint("joint_a","link","end_a","pin"),joint("joint_b","link","end_b","tip")]
    elif kind=="fourbar":
        frames=[frame("base"),frame("driver"),frame("coupler",x=1),frame("rocker",x=3,angle=.6)]
        anchors=[A("ground","base",[3,0,0]),A("pin","driver",[1,0,0]),A("coupler_root","coupler",[0,0,0]),A("coupler_end","coupler",[0,3,0]),A("rocker_root","rocker",[0,0,0]),A("rocker_end","rocker",[0,2,0])]
        relations=[R("drive","driver","rotary_actuator",axis_local=[0,0,1],angle_state_id="phase",angle_per_state_unit=360,angle_unit="deg"),
            joint("couple_a","coupler","coupler_root","pin"),joint("couple_b","coupler","coupler_end","rocker_end"),
            joint("rock_a","rocker","rocker_root","ground")]
    elif kind=="articulated":
        frames=[frame("base"),frame("end",4,1),frame("joint",1),frame("a"),frame("b",1,angle=math.atan2(1,2)),frame("c",3,1)]
        anchors=[A("base_pin","base",[0,0,0]),A("end_pin","end",[0,0,0]),A("guided_pin","joint",[0,0,0]),A("first_root","a",[0,0,0]),A("first_tip","a",[1,0,0]),A("middle_root","b",[0,0,0]),A("middle_tip","b",[math.sqrt(5),0,0]),A("last_root","c",[0,0,0]),A("last_tip","c",[1,0,0])]
        relations=[R("drive","end","prescribed_motion",channel="position.x",inputs=["phase"],expression="3.7+0.3*phase"),
            R("guide","joint","prismatic_slider",guide_anchor_id="base_pin",moving_anchor_id="guided_pin",axis=[1,0,0],axis_space="world"),
            joint("first_a","a","first_root","base_pin"),joint("first_b","a","first_tip","guided_pin"),
            joint("mid_a","b","middle_root","guided_pin"),joint("mid_b","b","middle_tip","last_root"),
            joint("last_b","c","last_tip","end_pin")]
    elif kind=="civil":
        frames=[frame("base")];anchors=[];relations=[];equations=[]
        for i,k in enumerate((1,4,7)):
            end=f"end_{i}";link=f"member_{i}";delta=f"delta_{i}"
            frames.extend([frame(end,i,1),frame(link,i)])
            anchors.extend([A(f"base_{i}","base",[i,0,0]),A(f"tip_{i}",end,[0,0,0]),A(f"root_{i}",link,[0,0,0]),A(f"upper_{i}",link,[0,1,0])])
            equations.append({"id":delta,"unit":"length","inputs":["phase"],"expression":f"{k}*phase/10"})
            relations.extend([R(f"move_{i}",end,"prescribed_motion",channel="position.y",inputs=[delta],expression=f"1+{delta}"),
                R(f"stretch_{i}",link,"elastic_member",body_end_a=f"root_{i}",body_end_b=f"upper_{i}",support_end_a=f"base_{i}",support_end_b=f"tip_{i}")])
        return {"state_variables":[state()],"governing_equations":equations,"relationships":relations},anchors,{f["id"]:None for f in frames},frames
    elif kind=="pulse":
        frames=[frame("actuator")];anchors=[]
        relations=[R("motion","actuator","continuous_stage_motion",channel="position.y",rest_value=0,active_value=2,active_intervals=[[.2,.8]],coordinate_space="normalized_progress")]
    else:raise ValueError(kind)
    raw={"state_variables":[state()],"relationships":relations,"passive_rigid_body_ids":{"slider":["link"],"fourbar":["coupler","rocker"],"articulated":["a","b","c"]}.get(kind,[])}
    if kind in ("fourbar","articulated"):
        raw["motion_planes"]=[{"component_ids":[f["id"] for f in frames],"world_normal":[0,0,1],"source_note":"Fixture-defined planar geometry"}]
    return raw,anchors,{f["id"]:None for f in frames},frames

@pytest.mark.parametrize("kind",["slider","fourbar","articulated","civil","pulse"])
def test_declaration_lowers_to_deterministic_runtime(kind):
    raw,anchors,parents,frames=fixture(kind);before=copy.deepcopy(raw)
    model,ir,report=compile_relationships(raw,anchors,parents,frames)
    assert raw==before and not report["diagnostics"]["executable_physics_errors"]
    assert not report["diagnostics"]["conflicting_channel_writers"]
    assert compile_relationships(raw,anchors,parents,frames)[1]==ir
    assert len(ir.get("coupled_groups",[]))==(1 if kind in ("slider","fourbar","articulated") else 0)
    if kind=="slider":
        assert ir["constraints"][0]["params"]["ratio"]==4*math.pi
        assert len([x for x in ir["constraints"] if x["type"]=="two_anchor_connection"])==1
        assert len([x for x in ir["constraints"] if x["type"]=="fixed_distance"])==2
        assert next(x for x in ir["constraints"] if x["id"]=="slide")["params"]["projection_seed"]["branch"]==1

def test_bad_external_joint_not_guessed_and_missing_references_precise():
    raw,anchors,parents,frames=fixture("slider")
    raw["relationships"][2]["anchor_b_id"]="end_b"
    with pytest.raises(MechanismCompileError,match="distinct body owners"):compile_relationships(raw,anchors,parents,frames)
    raw["relationships"][2]["anchor_b_id"]="unknown"
    with pytest.raises(MechanismCompileError,match="unknown"):compile_relationships(raw,anchors,parents,frames)

def test_repair_cannot_delete_locked_relationship_or_joint():
    raw,anchors,parents,frames=fixture("slider")
    _,_,report=compile_relationships(raw,anchors,parents,frames)
    original=MechanismGraph.model_validate(raw);bad=copy.deepcopy(raw);bad["relationships"].pop()
    with pytest.raises(MechanismCompileError):scoped_declaration_change(original,MechanismGraph.model_validate(bad),report,{"ids":{"constraints":["rotate"]}})

def test_duplicate_writers_rejected_as_compiler_conflict():
    raw,anchors,parents,frames=fixture("pulse")
    raw["relationships"].append(R("other","actuator","prescribed_motion",channel="position.y",inputs=["phase"],expression="phase"))
    with pytest.raises(MechanismCompileError,match="conflicting_channel_writers"):compile_relationships(raw,anchors,parents,frames)


def test_passive_revolute_non_origin_pin_has_no_rotation_writer():
    raw,anchors,parents,frames=fixture("slider")
    raw["relationships"][2].update(kind="revolute_joint",axis_world=[0,0,1])
    raw["relationships"][3].update(kind="revolute_joint",axis_world=[0,0,1])
    _,ir,report=compile_relationships(raw,anchors,parents,frames)
    assert [c["target_component_id"] for c in ir["constraints"] if c["type"]=="driven_rotation"]==["driver"]
    assert len([c for c in ir["constraints"] if c["type"]=="two_anchor_connection"])==1
    assert set(report["passive_joint_ids"])=={"joint_a","joint_b"}
    assert report["automatic_coupled_groups"][0]["plane_normal"]==[0,0,1]

def test_reverse_duplicate_shared_joint_is_rejected():
    raw,anchors,parents,frames=fixture("fourbar")
    raw["relationships"].append(joint("duplicate","rocker","rocker_end","coupler_end"))
    with pytest.raises(MechanismCompileError,match="Declare each physical joint once"):compile_relationships(raw,anchors,parents,frames)

def test_passive_joint_rejects_actuation_fields():
    raw,_,_,_=fixture("slider")
    raw["relationships"][2]["angle_state_id"]="phase"
    with pytest.raises(ValueError):MechanismGraph.model_validate(raw)

def test_linear_actuator_is_one_guide_writer_and_preserves_rest_offset():
    raw={"state_variables":[state()],"relationships":[
        R("lift","follower","linear_actuator",slider_id="slide",inputs=["phase"],expression="-0.2*sin(pi*phase)**2"),
        R("slide","follower","prismatic_slider",guide_anchor_id="origin",moving_anchor_id="tip",axis=[0,1,0],axis_space="world")]}
    anchors=[A("origin","base",[0,0,0]),A("tip","follower",[0,-.25,0])]
    parents={"base":None,"follower":None};frames=[frame("base"),frame("follower",y=1.5)]
    _,ir,report=compile_relationships(raw,anchors,parents,frames)
    assert len(ir["constraints"])==1
    guide=ir["constraints"][0];assert guide["id"]=="slide" and guide["params"]["mode"]=="direct_state"
    assert guide["params"]["offset"]==1.25
    assert guide["params"]["state_var_id"]==ir["derived_state_variables"][0]["id"]
    assert "slide" in report["relationship_to_runtime"]["lift"]
    raw["relationships"].append(R("other_lift","follower","linear_actuator",slider_id="slide",inputs=["phase"],expression="phase"))
    with pytest.raises(MechanismCompileError,match="Multiple actuators"):compile_relationships(raw,anchors,parents,frames)

def test_unactuated_isolated_prismatic_slider_is_not_silently_animated():
    raw,anchors,parents,frames=fixture("slider")
    raw["passive_rigid_body_ids"]=[]
    raw["relationships"]=raw["relationships"][:2]
    with pytest.raises(MechanismCompileError,match="No rigid link"):compile_relationships(raw,anchors,parents,frames)


@pytest.mark.parametrize("kind",["slider","fourbar","articulated","civil","pulse"])
def test_role_inference_independent_of_missing_or_overinclusive_legacy_hint(kind):
    raw,anchors,parents,frames=fixture(kind)
    expected=compile_relationships(raw,anchors,parents,frames)[1]
    raw.pop("passive_rigid_body_ids",None)
    _,ir,report=compile_relationships(raw,anchors,parents,frames)
    assert ir==expected
    raw["passive_rigid_body_ids"]=list(parents)+["unknown_legacy_hint"]
    _,ir2,report2=compile_relationships(raw,anchors,parents,frames)
    assert ir2==expected
    assert "unknown_legacy_hint" in report2["body_role_inference"]["ignored_hint_ids"]
    assert report["passive_rigid_body_ids"]==report2["passive_rigid_body_ids"]

def test_exact_component_origins_are_resolved_but_not_guessed_bearings():
    raw,anchors,parents,frames=fixture("slider")
    raw["relationships"][1]["guide_anchor_id"]="ground"
    _,ir,report=compile_relationships(raw,anchors,parents,frames)
    assert report["component_origin_resolution"]["normalizations"][0]["to_anchor_id"]=="origin"
    raw["relationships"][1]["guide_anchor_id"]="ground"
    anchors=[a for a in anchors if a["id"]!="origin"]
    _,ir,report=compile_relationships(raw,anchors,parents,frames)
    assert len(report["component_origin_resolution"]["new_anchors"])==1
    guide=next(c for c in ir["constraints"] if c["id"]=="slide")
    origin=next(a for a in ir["anchors"] if a["id"]==guide["params"]["guide_origin"])
    assert origin["component_id"]=="ground" and origin["local_point"]==[0,0,0]
    raw["relationships"][2]["anchor_b_id"]="driver"
    with pytest.raises(MechanismCompileError,match="not a coincident physical bearing"):
        compile_relationships(raw,anchors,parents,frames)

def test_static_ancestor_with_two_mounting_pins_is_not_a_moving_link():
    raw,anchors,parents,frames=fixture("fourbar")
    parents.update(driver="base",rocker="base",coupler="base")
    anchors.extend([A("mount","base",[0,0,0]),A("driver_mount","driver",[0,0,0])])
    raw["relationships"].append(joint("ground_mount","driver","driver_mount","mount"))
    _,ir,report=compile_relationships(raw,anchors,parents,frames)
    assert report["body_role_inference"]["bodies"]["base"]["role"]=="static_frame"
    assert set(report["passive_rigid_body_ids"])=={"coupler","rocker"}

def test_guided_follower_independent_prescribed_motion_remains_conflict():
    raw,anchors,parents,frames=fixture("slider")
    raw["relationships"].append(R("extra","follower","prescribed_motion",channel="position.y",inputs=["phase"],expression="phase"))
    with pytest.raises(MechanismCompileError,match="separate prescribed transform"):
        compile_relationships(raw,anchors,parents,frames)


def test_preflight_collects_independent_findings_even_after_schema_error():
    from app.structural_scene3d import Graph
    from app.mechanism_compiler import audit_mechanism_declaration
    raw,anchors,parents,frames=fixture("slider")
    parts=[{"id":i,"parent_id":parent,"local_offset":[0,0,0],"helper":True,
            "named_anchors":[{"id":a["id"],"local_point":a["local_point"]} for a in anchors if a["component_id"]==i]} for i,parent in parents.items()]
    graph=Graph.model_validate({"parts":parts,"steps":[{"title":"Fixture","narration":"Test"}]})
    raw["relationships"][0]["axis_local"]=[0,1,0]
    raw["relationships"].append(R("bad_flow","follower","transport_path",waypoint_anchor_ids=["ground","missing"],state_id="missing_state",rate=1,rate_unit="cycles_per_state_unit"))
    raw["relationships"].append({"id":"broken","kind":"not_a_kind"})
    before=copy.deepcopy(raw)
    audit=audit_mechanism_declaration(raw,graph,frames)
    codes={x["code"] for x in audit["findings"]}
    assert {"schema_error","component_waypoint_reference","missing_anchor","missing_state","parallel_planar_driver_guide","rest_joint_gap"}<=codes
    assert audit["lowering"]["status"]=="not_attempted_invalid_schema" and raw==before


def test_upgrade26_scoped_transaction_preserves_unaffected_items():
    from app.mechanism_repair import apply_scoped_repair,digest
    raw,_,_,_=fixture("slider")
    scope={"implicated_relationship_ids":["rotate"],"implicated_equation_ids":[],"allowed_additions":[],"allowed_spatial_owner_ids":[]}
    new=copy.deepcopy(raw["relationships"][0]);new["angle_per_state_unit"]=360
    edited,receipt=apply_scoped_repair(raw,{"relationship_replacements":[new]},scope)
    assert edited["relationships"][1:]==raw["relationships"][1:]
    assert receipt["preserved_item_sha256"]["relationships"]["joint_a"]==digest(raw["relationships"][2])
    bad=copy.deepcopy(raw["relationships"][2]);bad["anchor_b_id"]="tip"
    with pytest.raises(ValueError):apply_scoped_repair(raw,{"relationship_replacements":[new,bad]},scope)
    assert raw["relationships"][0]["angle_per_state_unit"]==720

def test_upgrade26_sampled_stage_window_audit_detects_continuous_leak():
    from app.mechanism_repair import source_stage_audit
    raw={"state_variables":[state()],"relationships":[R("act","grip","linear_actuator",slider_id="slide",inputs=["phase"],expression="sin(2*pi*phase)**2")]}
    src={"stages":[{"phase_window":[.25,.5],"requirements":[{"id":"grip_req","component_id":"grip","action_family":"articulation","source_basis":"explicit"}]}]}
    audit=source_stage_audit(raw,src,[],{})
    assert audit["sample_count"]==81 and any(r["code"]=="source_stage_window_leak" for r in audit["findings"])
    raw["relationships"][0]["expression"]="sin(pi*min(1,max(0,(phase-0.25)/0.25)))**2"
    assert not source_stage_audit(raw,src,[],{})["findings"]

def test_upgrade26_equivalent_clock_normalization_only_when_proven():
    from app.mechanism_repair import normalize_declaration
    from app.structural_scene3d import Graph
    raw={"state_variables":[state()],"relationships":[R("cue","actor","visual_indicator",appearance="emission",active_intervals=[[.25,.5]],coordinate_space="normalized_progress",state_id="phase")]}
    graph=Graph.model_validate({"parts":[{"id":"actor","parent_id":None,"local_offset":[0,0,0],"helper":True}],"steps":[{"title":"Fixture","narration":"Test"}]})
    normalized,receipt=normalize_declaration(raw,graph,[frame("actor")])
    assert normalized["relationships"][0]["state_id"] is None and len(receipt["edits"])==1
    raw["state_variables"][0]["domain"]=[0,2]
    normalized,receipt=normalize_declaration(raw,graph,[frame("actor")])
    assert normalized==raw and not receipt["edits"]


def test_upgrade261_partial_merging_and_scoped_state_patch():
    from app.mechanism_repair import apply_scoped_repair,merge_existing_fields
    raw,_,_,_=fixture("slider");before=copy.deepcopy(raw)
    scope={"implicated_relationship_ids":["rotate"],"implicated_equation_ids":[],"implicated_state_ids":["phase"],"allowed_additions":[],"allowed_spatial_owner_ids":[]}
    edited,receipt=apply_scoped_repair(raw,{"relationship_replacements":[{"id":"rotate","angle_per_state_unit":360}],"state_replacements":[{"id":"phase","rate_per_second":2}]},scope)
    assert edited["relationships"][0]=={**before["relationships"][0],"angle_per_state_unit":360}
    assert edited["state_variables"][0]=={**before["state_variables"][0],"rate_per_second":2}
    assert edited["relationships"][1:]==before["relationships"][1:] and raw==before
    assert merge_existing_fields({"a":{"x":1,"y":2},"v":[1,2]},{"a":{"x":3},"v":[4]})=={"a":{"x":3,"y":2},"v":[4]}
    with pytest.raises(ValueError):apply_scoped_repair(raw,{"relationship_replacements":[{"id":"rotate","kind":"pin_joint"}]},scope)

def test_upgrade261_measured_binding_no_name_guess_or_si_conversion():
    from app.mechanism_repair import MeasuredEquationBinding,bind_measured_symbols
    eq={"id":"result","unit":"scene_length","inputs":["phase","span"],"expression":"span*cos(phase)"}
    b=MeasuredEquationBinding(equation_id="result",symbol="span",anchor_a_id="a",anchor_b_id="b",justification="Explicit source correspondence")
    spans=[{"component_id":"body","anchor_a_id":"a","anchor_b_id":"b","value":2.5,"unit":"scene_length","basis":"measured"}]
    fixed,receipt=bind_measured_symbols(eq,[b],spans,{"phase","result"})
    assert fixed["inputs"]==["phase"] and fixed["expression"]=="2.5 * cos(phase)" and receipt[0]["value"]==2.5
    with pytest.raises(ValueError):bind_measured_symbols({**eq,"unit":"m"},[b],spans,{"phase","result"})
    with pytest.raises(ValueError):bind_measured_symbols(eq,[b],[],{"phase","result"})
    with pytest.raises(ValueError):bind_measured_symbols(eq,[b],spans,{"phase","span","result"})


def test_upgrade262_new_interfaces_project_before_binding_and_rollback():
    from app.mechanism_repair import apply_scoped_repair,full_audit,repair_transaction,digest
    from app.structural_scene3d import Graph
    graph=Graph.model_validate({"parts":[{"id":"body","parent_id":None,"local_offset":[0,0,0],"helper":True}],"steps":[{"title":"Fixture","narration":"Test"}]})
    frames=[frame("body")]
    raw={"state_variables":[state()],"governing_equations":[{"id":"length_test","unit":"scene_length","inputs":["phase"],"expression":"span*phase"}],"relationships":[R("cue","body","visual_indicator",appearance="emission",active_intervals=[[0,1]],coordinate_space="normalized_progress")]}
    scope={"implicated_relationship_ids":[],"implicated_equation_ids":["length_test"],"allowed_additions":[],"allowed_spatial_owner_ids":["body"]}
    patch={"new_anchors":[{"id":"a","component_id":"body","local_point":[0,0,0],"justification":"Explicit start"},{"id":"b","component_id":"body","local_point":[0,2,0],"justification":"Explicit end"}],"measured_equation_bindings":[{"equation_id":"length_test","symbol":"span","anchor_a_id":"a","anchor_b_id":"b","justification":"Explicit span"}]}
    before=copy.deepcopy(raw);geometry=graph.model_dump(mode="json")
    fixed,receipt=apply_scoped_repair(raw,patch,scope,graph,frames)
    assert receipt["interface_projection"]["applied"]==2
    assert receipt["measured_equation_bindings"][0]["value"]==2
    assert fixed["governing_equations"][0]["expression"]=="2.0 * phase"
    audit=full_audit(fixed,graph,frames)
    assert audit["error_count"]==0 and audit["measured_spans"][0]["value"]==2
    assert raw==before and graph.model_dump(mode="json")==geometry
    bad=copy.deepcopy(patch);bad["new_anchors"][1]["component_id"]="unknown"
    old_audit=full_audit(raw,graph,frames)
    result,_,rollback=repair_transaction(raw,bad,scope,graph,frames,None,old_audit)
    assert result==raw and not rollback["committed"] and digest(result)==digest(before)
    assert graph.model_dump(mode="json")==geometry


def test_upgrade263_symbolic_reclassification_and_seeded_patch_fuzz():
    import random
    from app.mechanism_repair import full_audit,repair_scope,repair_transaction,digest
    from app.structural_scene3d import Graph
    graph=Graph.model_validate({"parts":[{"id":"body","parent_id":None,"local_offset":[0,0,0],"helper":True}],"steps":[{"title":"Fixture","narration":"Test"}]})
    frames=[frame("body")]
    raw={"state_variables":[state()],"governing_equations":[{"id":"symbolic","unit":"length","inputs":["phase"],"expression":"x = G(q)"}],"relationships":[R("rotate","body","rotary_actuator",axis_local=[0,0,1],angle_state_id="phase",angle_per_state_unit=1,angle_unit="rad")]}
    before=full_audit(raw,graph,frames);scope=repair_scope(raw,before,graph);sha=digest(raw)
    good={"equation_reclassifications":[{"id":"symbolic","kind":"symbolic_equation","expression":"x = G(q)","source_note":"Unsolved source equation"}]}
    candidate,after,receipt=repair_transaction(raw,good,scope,graph,frames,None,before)
    assert receipt["committed"] and after["error_count"]==0 and not candidate["governing_equations"]
    assert candidate["equation_annotations"][0]["expression"]=="x = G(q)"
    assert candidate["relationships"]==raw["relationships"] and digest(raw)==sha
    rng=random.Random(263)
    for i in range(256):
        bad=copy.deepcopy(good)
        mode=rng.randrange(6)
        if mode==0:bad["equation_reclassifications"][0]["expression"]=rng.choice(["x=1","x == 2","(", "q"])
        elif mode==1:bad["equation_reclassifications"][0]["id"]="unknown"
        elif mode==2:bad["equation_reclassifications"][0]["kind"]="executable"
        elif mode==3:bad["equation_reclassifications"].append(copy.deepcopy(bad["equation_reclassifications"][0]))
        elif mode==4:bad["equation_replacements"]=[{"id":"symbolic","expression":"phase"}]
        else:bad["relationship_replacements"]=[{"id":"rotate","angle_per_state_unit":rng.random()}]
        result,_,receipt=repair_transaction(raw,bad,scope,graph,frames,None,before)
        assert not receipt["committed"] and digest(result)==sha and digest(raw)==sha

def test_upgrade263_same_anchor_and_rate_bindings_rejected():
    from app.mechanism_repair import MeasuredEquationBinding,bind_measured_symbols
    b={"equation_id":"v","symbol":"span","anchor_a_id":"a","anchor_b_id":"b","justification":"Fixture span"}
    span={"component_id":"body","anchor_a_id":"a","anchor_b_id":"b","value":2.,"unit":"scene_length","basis":"measured"}
    eq={"id":"v","unit":"scene_length/s","inputs":["phase"],"expression":"span*phase"}
    with pytest.raises(ValueError):bind_measured_symbols(eq,[MeasuredEquationBinding(**b)],[span],{"phase"})
    with pytest.raises(ValueError):bind_measured_symbols({**eq,"unit":"scene_length"},[MeasuredEquationBinding(**{**b,"anchor_b_id":"a"})],[span],{"phase"})
    with pytest.raises(ValueError):bind_measured_symbols({**eq,"expression":"v = span*phase"},[MeasuredEquationBinding(**b)],[span],{"phase"})
    with pytest.raises(ValueError):MeasuredEquationBinding(**{**b,"quantity_kind":"velocity"})
