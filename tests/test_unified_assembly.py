import copy
import numpy as np
import pytest
from app.unified_assembly import resolve_interfaces,assembly_candidates,fit_assembly

def test_explicit_repeated_actuated_pivot_projection():
    raw={"relationships":[{"id":"j","kind":"revolute_joint","anchor_a_id":"a","anchor_b_id":"a"},
        {"id":"drive","kind":"rotary_actuator","component_id":"moving","pivot_anchor_id":"a"}]}
    anchors=[{"id":"a","component_id":"moving","local_point":[0,0,0]}]
    frames={"ground":np.eye(4),"moving":np.eye(4)};frames["moving"][1,3]=2
    saved=copy.deepcopy(raw)
    d,inv,receipt=resolve_interfaces(raw,anchors,{"ground":None,"moving":"ground"},frames)
    assert raw==saved and len(anchors)==1
    assert inv[-1]["local_point"]==[0,2,0]
    assert receipt["contains_inferred_interfaces"]
    assert d["relationships"][0]["anchor_a_id"]=="a"

def test_no_guess_for_unactuated_duplicate():
    raw={"relationships":[{"id":"j","kind":"revolute_joint","anchor_a_id":"a","anchor_b_id":"a"}]}
    anchors=[{"id":"a","component_id":"moving","local_point":[0,0,0]}]
    d,inv,receipt=resolve_interfaces(raw,anchors,{"ground":None,"moving":"ground"},{"ground":np.eye(4),"moving":np.eye(4)})
    assert d==raw and inv==anchors and not receipt["interface_changes"]

def test_no_transport_anchor_substitution():
    raw={"relationships":[{"id":"j","kind":"revolute_joint","anchor_a_id":"a","anchor_b_id":"ground"},
        {"id":"drive","kind":"rotary_actuator","component_id":"moving","pivot_anchor_id":"a"},
        {"id":"flow","kind":"transport_path","waypoint_anchor_ids":["port"]}]}
    anchors=[{"id":"a","component_id":"moving","local_point":[0,0,0]},
        {"id":"port","component_id":"ground","local_point":[0,0,0]}]
    d,_,r=resolve_interfaces(raw,anchors,{"ground":None,"moving":"ground"},{"ground":np.eye(4),"moving":np.eye(4)})
    assert d["relationships"][0]["anchor_b_id"]!="port"
    assert r["contains_inferred_interfaces"]

def test_bounded_global_assembly():
    def residual(q):return np.array([q[0]+.1,q[1],q[2],2*(q[0]+.1)])
    x,r=fit_assembly(residual,["link"],[1],1e-8)
    assert r["applied"] and x[0]==pytest.approx(-.1)
    assert np.max(np.abs(residual(x)))<1e-8

def test_reject_infeasible_assembly_without_changes():
    x,r=fit_assembly(lambda q:np.array([q[0]+1,q[1],q[2]]),["link"],[.01],1e-8)
    assert not r["applied"] and np.all(x==0)

def test_only_serial_joint_dofs():
    parents={"base":None,"pivot":"base","link":"pivot","ornament":"link"}
    inv={"a":{"component_id":"base"},"b":{"component_id":"link"}}
    assert assembly_candidates([{"anchor_a_id":"a","anchor_b_id":"b"}],inv,parents,{"pivot":{}},{},[])==["link","pivot"]
