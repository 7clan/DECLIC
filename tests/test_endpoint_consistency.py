import math
import pytest
from app.endpoint_consistency import endpoint_audit,dynamic_audit,compare_residuals

def scene(required=.8,stretch="rigid",endpoints=([0,.15,0],[0,-.2,0])):
    def m(x=0,y=0,z=0):return [1,0,0,0,0,1,0,0,0,0,1,0,x,y,z,1]
    frames=[{"id":"base","matrix_world":m(),"local_bounds":None},
            {"id":"end","matrix_world":m(y=required),"local_bounds":None},
            {"id":"link","matrix_world":m(),"local_bounds":{"min":[-.05,-.4,-.05],"max":[.05,.4,.05]}}]
    data={"anchors":[{"id":"a","component_id":"base","local_point":[0,0,0]},{"id":"b","component_id":"end","local_point":[0,0,0]}],
          "constraints":[{"id":"guide","type":"guided_translation","target_component_id":"end","params":{"driver_anchor_id":"a","target_anchor_id":"b","link_length":required}},
                         {"id":"join","type":"two_anchor_connection","target_component_id":"link","params":{"anchor_a_id":"a","anchor_b_id":"b","local_endpoint_a":endpoints[0],"local_endpoint_b":endpoints[1],"stretch_mode":stretch}}]}
    return data,frames

def frames(required,actual,count=81):
    return [{"progress":i/(count-1),"measurements":{"join":{"required_link_length":required,"actual_link_length":actual,"joint_separation_a":0,"joint_separation_b":abs(required-actual),"length_residual":required-actual}}} for i in range(count)]

def test_archive_pattern_distinguishes_endpoint_and_mesh_span():
    a,f=scene(.8);b,g=scene(1.2)
    original=endpoint_audit(a,f);refined=endpoint_audit(b,g)
    assert original["connections"][0]["world_endpoint_span"]==pytest.approx(.35)
    assert refined["connections"][0]["projected_aabb_span_upper_bound"]==pytest.approx(.8)
    assert {x["code"] for x in original["diagnostics"]}=={"rigid_endpoint_span_mismatch"}
    assert {x["code"] for x in refined["diagnostics"]}=={"rigid_endpoint_span_mismatch","rigid_mesh_span_insufficient"}
    assert dynamic_audit(b,frames(1.2,.35))["connections"][0]["metrics"]["length_residual"]["peak_absolute"]==pytest.approx(.85)
    r=compare_residuals(a,b,frames(.8,.35),frames(1.2,.35))
    assert r["mechanical_preference"]=="original_for_matched_rigid_metrics"
    assert len(r["regressions"])==2 and r["complete_phase_alignment"]

def test_nested_affine_transform_uses_world_scaled_endpoint_not_local_length():
    a,f=scene(2, endpoints=([0,0,0],[0,1,0]))
    # Rotation plus scale/shear: the local Y column is [-2,0,0].
    f[2]["matrix_world"]=[0,3,0,0,-2,0,0,0,.3,0,1,0,5,7,0,1]
    f[2]["local_bounds"]={"min":[-.2,0,-.1],"max":[.2,1,.1]}
    r=endpoint_audit(a,f);q=r["connections"][0]
    assert q["world_endpoint_span"]==pytest.approx(2)
    assert q["projected_aabb_span_upper_bound"]==pytest.approx(2.06)
    assert not r["diagnostics"]

def test_elastic_and_missing_geometry_are_not_misclassified():
    a,f=scene(2,"elastic")
    assert not endpoint_audit(a,f)["diagnostics"]
    assert not dynamic_audit(a,frames(2,.35))["diagnostics"]
    a,f=scene(2);f[2]["local_bounds"]=None
    r=endpoint_audit(a,f)
    assert r["connections"][0]["mesh_extent_status"]=="unavailable_or_degenerate"
    assert not any(x["code"]=="rigid_mesh_span_insufficient" for x in r["diagnostics"])

def test_rest_pose_mismatch_is_advisory_and_reversed_length_source_resolves():
    a,f=scene(.8,endpoints=([0,-.4,0],[0,.4,0]))
    a["constraints"][0]["params"].update(driver_anchor_id="b",target_anchor_id="a")
    r=endpoint_audit(a,f)
    assert not r["diagnostics"] and r["connections"][0]["rest_joint_separation"][0]>.1

def test_missing_or_partial_telemetry_never_claims_improvement():
    a,_=scene(.8)
    r=compare_residuals(a,a,frames(.8,.35,3),frames(.8,.8,3))
    assert not r["improvements"] and not r["regressions"]
    assert r["mechanical_preference"]=="no_unambiguous_preference"
    b,_=scene(.8);b["constraints"][1]["params"]["anchor_b_id"]="unrelated"
    r=compare_residuals(a,b,frames(.8,.35),frames(.8,.8))
    assert len(r["unmatched_connections"])==2 and not r["matched_connections"]

def test_uniform_scene_scaling_is_not_relative_regression():
    a,_=scene(.8);b,_=scene(1.6)
    r=compare_residuals(a,b,frames(.8,.35),frames(1.6,.7))
    assert not r["regressions"] and not r["improvements"]
