import numpy as np
import pytest
from app.unified_assembly import coupled_roles,orthogonal_bases,fit_coupled_assembly
from app.unified_scientific_ir import measured_parameter_bindings

def test_role_distinct_independent_guide():
    anchors={k:{"id":k,"component_id":body,"local_point":p} for k,body,p in [
        ("a","driver",[1,0,0]),("b","link",[0,-1,0]),("c","link",[0,1,0]),("d","follower",[0,0,0]),("g","base",[0,0,0])]}
    joints=[{"kind":"pin_joint","anchor_a_id":"a","anchor_b_id":"b"},{"kind":"pin_joint","anchor_a_id":"c","anchor_b_id":"d"}]
    roles={"link":{"role":"inherited_frame"},"base":{"role":"static_frame"}}
    rot={"driver":{"axis_local":[0,0,1]}}
    slides={"follower":{"axis":[0,1,0],"axis_space":"world","guide_anchor_id":"g"}}
    rest={k:np.eye(4) for k in ("driver","link","follower","base")}
    out,planes,rows=coupled_roles(joints,anchors,roles,rot,slides,rest)
    assert out=={"link":"solved_passive_rigid_link"}
    assert np.allclose(planes["link"],[0,0,1])
    slides["follower"]["guide_anchor_id"]="b"
    assert not coupled_roles(joints,anchors,roles,rot,slides,rest)[0]

def test_axis_orthogonal():
    rest={k:np.eye(4) for k in ("ground","driver","link")}
    b=orthogonal_bases(["link"],{"ground":None,"driver":"ground","link":"driver"},{"driver":{"axis_local":[0,0,1]}},rest)["link"]
    assert b.shape==(3,2) and np.allclose(b[2],0) and np.allclose(b.T@b,np.eye(2))

def test_coupled_fit_static_and_motion():
    def residual(q,x):
        return np.r_[q["link"][0]+.1,q["link"][1],x[:,0]-np.array([1.,2.])]
    q,x,r=fit_coupled_assembly(residual,{"link":np.eye(3)[:,:2]},[.5],np.zeros((2,1)),1e-8)
    assert r["applied"] and r["physical_jacobian_rank"]==4
    assert np.max(np.abs(residual(q,x)))<1e-8

def test_coupled_gauge_not_physical_rank():
    def residual(q,x):return np.array([q["link"][0]+x[0,0]-1])
    q,x,r=fit_coupled_assembly(residual,{"link":np.eye(3)[:,:1]},[2.],np.zeros((1,1)),1e-8)
    assert r["applied"] and r["physical_nullity"]==1

def test_explicit_measured_parameter():
    raw={"governing_equations":[{"id":"eq","expression":"l*cos(q)"}],
        "geometric_parameter_bindings":[{"equation_id":"eq","symbol":"l","anchor_a_id":"a","anchor_b_id":"b"}]}
    anchors=[{"id":"a","component_id":"body","local_point":[0,0,0]},{"id":"b","component_id":"body","local_point":[3,4,0]}]
    assert measured_parameter_bindings(raw,anchors)[0]["value"]==5
    anchors[1]["component_id"]="other"
    with pytest.raises(ValueError):measured_parameter_bindings(raw,anchors)
    assert measured_parameter_bindings({"governing_equations":raw["governing_equations"]},anchors)==[]
