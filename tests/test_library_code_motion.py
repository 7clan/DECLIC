import json,copy,pytest
from test_library_structural import fixture
from app.library_code_motion import compile_code_motion
def motion():
    return {"actions":[{"kind":"hinge","target":"object","params":{"local_axis":[0,0,1],"keyframes":[{"at":0,"value":0},{"at":1,"value":1}]}}]}
def test_locked_geometry_and_no_executable_motion():
    plan,graph,_,_=fixture()
    lesson,audit,model,_,_,_=compile_code_motion(plan,graph,motion())
    data=json.loads(lesson["world_code"][len("return api.assembleGraph("):-2])
    assert data["parts"][0]["module_code"]==graph.parts[0].module_code
    assert data["motion_code"]=="" and data["behavior"]
    assert audit["geometry_definitions_preserved"] and not audit["ai_executable_motion_code"]
    assert model.constraints[0].type=="phase_hinge"
@pytest.mark.parametrize("mode",["code","unknown","duplicate","state","constant"])
def test_invalid_motion_data(mode):
    plan,graph,_,_=fixture();raw=motion()
    if mode=="code":raw["motion_code"]="throw Error()"
    elif mode=="unknown":raw["actions"][0]["target"]="not_a_part"
    elif mode=="duplicate":raw["actions"].append(copy.deepcopy(raw["actions"][0]))
    elif mode=="state":raw["actions"][0]["params"]["state_var_id"]="unknown"
    else:raw["actions"][0]["params"]["keyframes"][1]["value"]=0
    with pytest.raises(ValueError):compile_code_motion(plan,graph,raw)

def test_tracer_is_added_without_moving_existing_structure():
    from app.structural_scene3d import NamedAnchor
    plan,graph,_,_=fixture()
    graph.parts[0].named_anchors=[NamedAnchor(id="start",local_point=(0,0,0)),NamedAnchor(id="end",local_point=(1,0,0))]
    raw={"actions":[{"kind":"marker_transport","target":"tracer","radius":.1,"params":{"waypoint_anchor_ids":["start","end"],"keyframes":[{"at":0,"value":0},{"at":1,"value":1}]}}]}
    lesson,audit,model,_,newplan,newgraph=compile_code_motion(plan,graph,raw)
    assert newgraph.parts[0]==graph.parts[0] and len(newgraph.parts)==2
    assert model.constraints[0].target_component_id=="tracer"
    assert audit["added_illustrative_tracers"][0]["id"]=="tracer"
    raw["actions"][0]["target"]="object"
    with pytest.raises(ValueError):compile_code_motion(plan,graph,raw)

def test_explicit_waypoint_annotations_preserve_original_mesh_and_pose():
    plan,graph,_,_=fixture()
    raw={"proposed_waypoints":[{"id":"start","component_id":"object","local_point":[0,0,0],"justification":"Illustrative local start on explicit fixture"},{"id":"end","component_id":"object","local_point":[1,0,0],"justification":"Illustrative local end on explicit fixture"}],"actions":[{"kind":"marker_transport","target":"marker","radius":.1,"params":{"waypoint_anchor_ids":["start","end"],"keyframes":[{"at":0,"value":0},{"at":1,"value":1}]}}]}
    lesson,audit,model,_,_,newgraph=compile_code_motion(plan,graph,raw)
    assert newgraph.parts[0].model_dump(exclude={"named_anchors"})==graph.parts[0].model_dump(exclude={"named_anchors"})
    assert len(graph.parts[0].named_anchors)==0
    assert len(audit["proposed_waypoint_receipts"])==2
    raw["proposed_waypoints"][0]["component_id"]="unknown"
    with pytest.raises(ValueError):compile_code_motion(plan,graph,raw)

def test_proposed_waypoint_bounds_are_measured_not_assumed():
    plan,graph,_,_=fixture()
    raw={"proposed_waypoints":[{"id":"start","component_id":"object","local_point":[0,0,0],"justification":"Explicit controlled point"},{"id":"end","component_id":"object","local_point":[1,0,0],"justification":"Explicit controlled point"}],"actions":[{"kind":"marker_transport","target":"marker","radius":.1,"params":{"waypoint_anchor_ids":["start","end"],"keyframes":[{"at":0,"value":0},{"at":1,"value":1}]}}]}
    _,audit,_,_,_,_=compile_code_motion(plan,graph,raw,[{"id":"object","local_bounds":{"min":[-.5,-.5,-.5],"max":[.5,.5,.5]}}])
    assert [x["within_local_aabb"] for x in audit["proposed_waypoint_receipts"]]==[True,False]


def test_unused_waypoint_annotations_do_not_modify_route_or_geometry():
    from app.structural_scene3d import NamedAnchor
    plan,graph,_,_=fixture()
    graph.parts[0].named_anchors=[NamedAnchor(id="start",local_point=(0,0,0)),NamedAnchor(id="end",local_point=(1,0,0))]
    raw={"proposed_waypoints":[{"id":"unused","component_id":"object","local_point":[.2,.3,.4],"justification":"Unreferenced illustrative annotation"},{"id":"start","component_id":"object","local_point":[0,0,0],"justification":"Identical canonical anchor"}],"actions":[{"kind":"marker_transport","target":"tracer","radius":.1,"params":{"waypoint_anchor_ids":["start","end"],"keyframes":[{"at":0,"value":0},{"at":1,"value":1}]}}]}
    _,audit,model,_,_,newgraph=compile_code_motion(plan,graph,raw)
    assert newgraph.parts[0]==graph.parts[0]
    assert model.constraints[0].params.waypoint_anchor_ids==["start","end"] or list(model.constraints[0].params.waypoint_anchor_ids)==["start","end"]
    assert [x["id"] for x in audit["unused_waypoint_annotations"]]==["unused"]
    assert audit["proposed_waypoint_receipts"][0]["status"]=="reused_identical_canonical_anchor"
    raw["proposed_waypoints"][1]["local_point"]=[.5,0,0]
    with pytest.raises(ValueError,match="conflicts"):compile_code_motion(plan,graph,raw)


def test_sampled_solver_motion_preserves_nonlinear_intermediate_values():
    from app.library_code_motion import sampled_motion_keyframes
    values=[[0,(i/80)**2,0] for i in range(81)]
    r=sampled_motion_keyframes(values,.002)
    assert r["status"]=="sampled_trajectory_within_tolerance" and 2<r["key_count"]<=32 and r["max_sample_error"]<=.002
    assert r["keyframes"][0]["value"]==values[0] and r["keyframes"][-1]["value"]==values[-1]
    assert sampled_motion_keyframes(values,.002,2)["keyframes"] is None
    assert sampled_motion_keyframes([i/80 for i in range(81)])["key_count"]==2


def test_synchronized_tracks_keep_events_and_shared_grid():
    from app.library_code_motion import synchronized_motion_keyframes
    tracks={"a":[(i/80)**2 for i in range(81)],"b":[[0,1-(i/80)**2,0] for i in range(81)]}
    r=synchronized_motion_keyframes(tracks,{"a":.003,"b":.003},[13,39])
    assert r["status"]=="synchronized_trajectory_within_tolerance" and {13,39}<=set(r["sample_indices"])
    assert [k["at"] for k in r["tracks"]["a"]]==[k["at"] for k in r["tracks"]["b"]]
    assert max(r["max_errors"].values())<=.003
    assert synchronized_motion_keyframes(tracks,{"a":.003,"b":.003},[13,39],2)["tracks"] is None


def test_angular_unwrap_preserves_two_turns_and_reports_alias_risk():
    from app.library_code_motion import unwrap_sampled_angles
    import math
    values=[math.remainder(4*math.pi*i/80,2*math.pi) for i in range(81)]
    r=unwrap_sampled_angles(values,.2)
    assert r["angles"][-1]==pytest.approx(4*math.pi)
    assert unwrap_sampled_angles(values,.1)["angles"] is None


def test_solved_track_binding_produces_executable_motion_schema():
    from app.library_code_motion import bind_solved_motion_tracks,MotionIntent
    s={"phases":[{"phase":i/80,"values_si":{"q":i/80}} for i in range(81)]}
    b=[{"target":"a","state":"q","kind":"hinge","factor":2,"axis":[0,1,0],"pivot":[0,0,0],"tolerance":.001,"evidence":"Explicit angular conversion"},{"target":"b","state":"q","kind":"translate","factor":3,"axis":[1,0,0],"tolerance":.001,"evidence":"Explicit linear conversion"}]
    r=bind_solved_motion_tracks(s,b,[40]);m=MotionIntent.model_validate({"actions":r["actions"]})
    assert m.actions[0].params.keyframes[-1].value==2
    assert tuple(m.actions[1].params.keyframes[-1].value)==(3,0,0)


def test_relative_motion_audit_detects_interpolation_errors():
    from app.library_code_motion import synchronized_motion_keyframes,audit_interpolated_relative_tracks
    a=[[i/80,0,0] for i in range(81)];b=[[i/80+2,0,0] for i in range(81)]
    r=synchronized_motion_keyframes({"a":a,"b":b},{"a":.001,"b":.001})
    p={"a":"a","b":"b","relative_displacements":[[-2,0,0] for _ in a],"tolerance":.001,"evidence":"Controlled fixed relative offset"}
    assert audit_interpolated_relative_tracks(r,[p])["rows"][0]["status"]=="within_declared_tolerance"
    p["relative_displacements"][40]=[-3,0,0]
    assert audit_interpolated_relative_tracks(r,[p])["rows"][0]["violating_samples"]==[40]


def test_analytic_drive_uses_existing_bounded_expression_schema():
    from app.library_code_motion import compile_analytic_drive
    r=compile_analytic_drive("slider","1 + sin(pi*lesson_phase)",evidence="Explicit mathematical trajectory")
    assert r["params"]["target_property"]=="position.x"
    with pytest.raises(ValueError):compile_analytic_drive("slider","__import__('os')",evidence="Invalid expression")


def test_fixed_material_point_audit_detects_local_motion_and_missing_samples():
    from app.library_code_motion import audit_fixed_material_points
    p=[{"root":[0,0,0]} for _ in range(81)];p[35]["root"]=[.1,0,0]
    r=audit_fixed_material_points({"root":[0,0,0]},p)["rows"][0];assert r["violating_phases"]==[35] and r["status"]=="fixed_point_moved"
    p[10]={};assert audit_fixed_material_points({"root":[0,0,0]},p)["rows"][0]["status"]=="incomplete"


def test_measured_local_attachment_points_reveal_world_gap():
    from app.library_code_motion import audit_sampled_attachment_points
    a=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];b=a[:];b[12]=2
    samples=[{"a":a,"b":b} for _ in range(81)];c=[{"id":"joint","a":"a","b":"b","point_a":[2,0,0],"point_b":[0,0,0]}]
    assert audit_sampled_attachment_points(samples,c)["rows"][0]["max_gap"]==0
    bad=b[:];bad[12]=3;samples[40]={"a":a,"b":bad};assert audit_sampled_attachment_points(samples,c)["rows"][0]["separated_phases"]==[40]


def test_transport_path_audit_distinguishes_off_path_motion():
    from app.library_code_motion import audit_declared_transport_path
    paths=[[[0,0,0],[2,0,0],[2,2,0]] for _ in range(81)];points=[[1,0,0] for _ in range(81)];points[40]=[1,1,0]
    r=audit_declared_transport_path(points,paths);assert r["off_path_phases"]==[40] and r["max_path_distance"]==1


def test_signed_transport_progress_detects_reversal():
    from app.library_code_motion import audit_signed_transport_progress
    values=[i/80 for i in range(81)];values[40]=0
    assert audit_signed_transport_progress(values,1)["reverse_intervals"]==[39]


def test_dimensioned_binding_checks_time_and_state_conversion():
    from app.library_code_motion import bind_dimensioned_motion_tracks
    s={"state_dimensions":{"x":[1,0,0,0,0,0,0]},"duration_seconds":2,"phases":[{"phase":i/80,"time_seconds":2*i/80,"values_si":{"x":i/80}} for i in range(81)]}
    b={"target":"p","state":"x","kind":"translate","axis":[0,1,0],"factor":2,"factor_dimension":[-1,0,0,0,0,0,0],"tolerance":.001,"evidence":"Explicit scene scale"}
    r=bind_dimensioned_motion_tracks(s,[b]);assert r["state_dimensions_verified"] and r["expected_tracks"]["p"][-1]==[0,2,0]
    b["factor_dimension"]=[0]*7
    with pytest.raises(ValueError):bind_dimensioned_motion_tracks(s,[b])
