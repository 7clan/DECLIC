import math,pytest
from app.hinge_execution_audit import *
def test_child_relative_rotation_is_not_inherited_world_motion():
    parts=[{"id":"root","parent_id":None},{"id":"joint","parent_id":"root"}]
    actions=[{"kind":"hinge","target":"joint","params":{"local_axis":[0,0,1]}}]
    samples=[]
    for i in range(81):
        p=i/80;q=axisangle([0,0,1],p);r=mul(q,axisangle([0,0,1],2*p))
        samples.append({"progress":p,"graph":{"transforms":[{"id":"root","quaternion":q,"scale":[1,1,1]},{"id":"joint","quaternion":r,"scale":[1,1,1]}],"behavior":{"measurements":{"motion0":{"commanded_angle_rad":2*p}}}}})
    assert audit_hinges(parts,actions,samples)["hinges"][0]["status"]=="matches_declared_relative_rotation"
    samples[40]["graph"]["transforms"][1]["quaternion"]=(0,0,0,1)
    assert audit_hinges(parts,actions,samples)["hinges"][0]["status"]=="rotation_mismatch"
    samples[40]["graph"]["transforms"][0]["scale"]=[1,2,1]
    assert audit_hinges(parts,actions,samples)["hinges"][0]["status"]=="unverified"


def test_independent_keyframe_evaluation():
    p={"easing":"smoothstep","keyframes":[{"at":0,"value":0},{"at":.5,"value":2},{"at":1,"value":-1}]}
    assert expected_angle(p,.125)==pytest.approx(.3125)
    assert expected_angle(p,.5)==2
    assert expected_angle(p,1)==-1
    p["easing"]="linear";assert expected_angle(p,.25)==1


def test_nonzero_local_pivot_in_parent_frame():
    import math
    from app.hinge_execution_audit import pivot_parent_position,axisangle
    frame={"p":{"position":[3,4,0],"quaternion":[0,0,0,1],"scale":[1,1,1]},"c":{"position":[4,3,0],"quaternion":axisangle([0,0,1],math.pi/2),"scale":[1,1,1]}}
    assert pivot_parent_position(frame,"c","p",[1,0,0])==pytest.approx([1,0,0])


def test_scale_audit_detects_wrong_actual_geometry_despite_correct_report():
    from app.hinge_execution_audit import audit_scales
    parts=[{"id":"a","parent_id":None}]
    a={"kind":"scale","target":"a","params":{"easing":"linear","keyframes":[{"at":0,"value":[1,1,1]},{"at":1,"value":[2,2,2]}]}}
    samples=[]
    for i in range(81):
        f=1+i/80
        samples.append({"progress":i/80,"graph":{"transforms":[{"id":"a","scale":[f,f,f]}],"behavior":{"measurements":{"motion0":{"scale_factors":[f,f,f],"relative_volume_factor":f**3}}}}})
    assert audit_scales(parts,[a],samples)[0]["status"]=="matches_authored_scale"
    samples[40]["graph"]["transforms"][0]["scale"]=[1,1,1]
    assert audit_scales(parts,[a],samples)[0]["status"]=="scale_mismatch"


def test_translation_measurement_accounts_for_moving_parent():
    from app.hinge_execution_audit import audit_translations,axisangle,rotate_vector
    parts=[{"id":"parent","parent_id":None},{"id":"child","parent_id":"parent"}]
    actions=[{"kind":"translate","target":"child","params":{"easing":"linear","keyframes":[{"at":0,"value":[0,0,0]},{"at":1,"value":[2,0,0]}]}}]
    samples=[]
    for i in range(81):
        p=i/80;q=axisangle([0,0,1],p);v=rotate_vector(q,[2*p,1,0])
        samples.append({"progress":p,"graph":{"transforms":[{"id":"parent","position":[p,0,0],"quaternion":q,"scale":[1,1,1]},{"id":"child","position":[p+v[0],v[1],v[2]],"quaternion":q,"scale":[1,1,1]}],"behavior":{"measurements":{"motion0":{"parent_local_offset":[2*p,0,0]}}}}})
    assert audit_translations(parts,actions,samples)[0]["status"]=="matches_authored_translation"
    samples[40]["graph"]["transforms"][1]["position"][1]+=.2
    assert audit_translations(parts,actions,samples)[0]["status"]=="translation_mismatch"


def test_transport_audit_detects_wrong_marker_position():
    from app.hinge_execution_audit import audit_transport
    parts=[{"id":"a","named_anchors":[{"id":"start","local_point":[0,0,0]},{"id":"end","local_point":[2,0,0]}]}]
    actions=[{"kind":"marker_transport","target":"m","params":{"easing":"linear","keyframes":[{"at":0,"value":0},{"at":1,"value":1}],"waypoint_anchor_ids":["start","end"]}}]
    samples=[]
    for i in range(81):
        p=i/80
        samples.append({"progress":p,"graph":{"transforms":[{"id":"a","position":[0,p,0],"quaternion":[0,0,0,1],"scale":[1,1,1]},{"id":"m","position":[2*p,p,0]}],"behavior":{"measurements":{"motion0":{"path_fraction":p,"path_length":2}}}}})
    assert audit_transport(parts,actions,samples)[0]["status"]=="matches_declared_polyline"
    samples[40]["graph"]["transforms"][1]["position"][1]+=1
    assert audit_transport(parts,actions,samples)[0]["status"]=="transport_mismatch"


def test_marker_outside_all_owner_bounds_is_not_inside_passage():
    from app.hinge_execution_audit import audit_marker_envelope
    parts=[{"id":"pipe","shapes":[{"kind":"box"}]},{"id":"m","shapes":[{"kind":"sphere"}]}]
    actions=[{"kind":"marker_transport","target":"m","radius":.05}]
    samples=[{"progress":i/80,"graph":{"parts":[{"id":"pipe","min":[0,0,0],"max":[1,1,1]}],"transforms":[{"id":"m","position":[.5 if i<40 else 1.2,.5,.5],"scale":[1,1,1]}]}} for i in range(81)]
    r=audit_marker_envelope(parts,actions,samples)[0]
    assert r["outside_every_owner_aabb_phases"]==list(range(40,81))
    assert r["outside_every_owner_aabb_by_declared_scaled_radius_phases"]==list(range(40,81))
    assert r["inside_physical_passage"]=="unverified"


def test_nan_phase_and_duplicate_transform_are_not_measurements():
    samples=[{"progress":i/80,"graph":{"transforms":[{"id":"a"}]}} for i in range(81)]
    validate_samples(samples)
    samples[40]["progress"]=float("nan")
    with pytest.raises(ValueError,match="Incomplete"):validate_samples(samples)
    samples[40]["progress"]=.5;samples[40]["graph"]["transforms"].append({"id":"a"})
    with pytest.raises(ValueError,match="Duplicate"):validate_samples(samples)
