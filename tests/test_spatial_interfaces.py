import numpy as np
import pytest
from app.spatial_interfaces import BehaviorProposal,reconcile
from app.structural_scene3d import Graph
from app.physical_behavior import compile_bound_behavior

def graph():
    return Graph.model_validate({"parts":[
        {"id":"base","parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"box"}]},
        {"id":"child","parent_id":"base","local_offset":[0,0,0],"shapes":[{"kind":"box"}],"named_anchors":[{"id":"joint","local_point":[.5,0,0]}]},
        {"id":"other","parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"box"}],"named_anchors":[{"id":"keep","local_point":[0,0,0]}]}],
        "steps":[{"title":"Test","narration":"Test"}]})

def frames():
    # These are assembled world matrices, including arbitrary ancestor scaling.
    matrices={"base":np.diag([2.,3.,4.,1.]),"child":np.array([[0,-2,0,3],[3,0,0,4],[0,0,4,5],[0,0,0,1]]),"other":np.array([[1,0,0,-2],[0,2,0,1],[0,0,3,0],[0,0,0,1]])}
    return [{"id":i,"matrix_world":m.flatten(order="F").tolist(),"local_bounds":{"min":[-.5]*3,"max":[.5]*3}} for i,m in matrices.items()]

def proposal(new=(),transfers=()):
    return BehaviorProposal.model_validate({"state_variables":[{"id":"t","unit":"s","domain":[0,1],"rate_per_second":1,"cyclic":False}],"constraints":[],"events":[],"telemetry_targets":[],"anchors":[{"id":"joint","component_id":"child","local_point":[.5,0,0]}],"proposed_spatial_interfaces":{"new_anchors":list(new),"ownership_transfers":list(transfers)}})

def test_missing_interface_preserves_original_graph():
    g=graph();before=g.model_dump_json()
    out,b,r=reconcile(g,proposal([{"id":"new","component_id":"base","local_point":[0,0,0]}]),frames())
    assert g.model_dump_json()==before and r["geometry_unchanged"]
    assert r["requests"][0]["spatial_classification"]=="inside_geometry"
    assert out.parts[0].named_anchors[0].origin=="behavior_reconciled"
    compile_bound_behavior(b,out)

def test_nested_scaled_world_preserving_transfer():
    g=graph()
    out,b,r=reconcile(g,proposal(transfers=[{"anchor_id":"joint","from_component_id":"child","to_component_id":"other","justification":"Move to independent driver"}]),frames())
    q=r["requests"][0]
    assert q["world"]==[3,5.5,5] and q["world_displacement"]<1e-10
    assert q["after_local"]==pytest.approx([5,2.25,5/3])
    assert not out.parts[1].named_anchors and len(g.parts[1].named_anchors)==1
    assert out.parts[2].named_anchors[0]==g.parts[2].named_anchors[0]
    compile_bound_behavior(b,out)

@pytest.mark.parametrize("p,j,status", [([.5,0,0],"","on_boundary"),([5,0,0],"offset reference","outside_with_justification"),([5,0,0],"","outside_without_justification")])
def test_bounds_are_advisory(p,j,status):
    _,_,r=reconcile(graph(),proposal([{"id":"new","component_id":"base","local_point":p,"justification":j}]),frames())
    assert r["applied"]==1 and r["requests"][0]["spatial_classification"]==status

def test_invalid_component_and_duplicate_ids_are_not_mutated():
    out,_,r=reconcile(graph(),proposal([{"id":"new","component_id":"absent","local_point":[0,0,0]},{"id":"joint","component_id":"base","local_point":[0,0,0]}]),frames())
    assert out==graph() and r["unapplied"]==2 and r["requires_review"]

def test_singular_transfer_is_reported_not_applied():
    f=frames();f[2]["matrix_world"]=[0.]*16
    out,_,r=reconcile(graph(),proposal(transfers=[{"anchor_id":"joint","from_component_id":"child","to_component_id":"other","justification":"driver"}]),f)
    assert out==graph() and r["unapplied"]==1

def test_missing_geometry_bounds_still_allows_virtual_frame():
    f=frames();f[0]["local_bounds"]=None
    _,_,r=reconcile(graph(),proposal([{"id":"new","component_id":"base","local_point":[5,0,0],"justification":"virtual"}]),f)
    assert r["applied"]==1 and r["requests"][0]["spatial_classification"]=="geometry_bounds_unavailable"
