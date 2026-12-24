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


def test_omitted_anchor_list_is_hydrated_from_graph_in_both_entry_points():
    from app.physical_behavior import PhysicalBehaviorModel
    raw=proposal().model_dump(mode="json")
    raw.pop("anchors")
    p=BehaviorProposal.model_validate(raw)
    g=graph()
    out,b,r=reconcile(g,p,frames())
    assert out==g and not r["requires_review"]
    assert r["canonical_anchor_resolution"]["hydrated_anchor_ids"]==["joint","keep"]
    assert {a.id for a in b.anchors}=={"joint","keep"}
    plain=PhysicalBehaviorModel.model_validate(p.model_dump(exclude={"proposed_spatial_interfaces"}))
    ir=compile_bound_behavior(plain,g)
    assert {a["id"] for a in ir["anchors"]}=={"joint","keep"}
    assert not plain.anchors

def test_identical_interface_request_is_idempotent_even_without_rest_frame():
    p=proposal([{"id":"joint","component_id":"child","local_point":[.5+1e-10,0,0]}])
    out,b,r=reconcile(graph(),p,[])
    assert out==graph()
    assert r["requests"][0]["status"]=="already_present_idempotent"
    assert not r["requests"][0]["applied"] and r["idempotent"]==1 and r["unapplied"]==0
    assert not r["requires_review"]

def test_conflicting_request_and_legacy_declaration_preserve_canonical_anchor():
    p=proposal([{"id":"joint","component_id":"other","local_point":[1,0,0]}])
    raw=p.model_dump(mode="json")
    raw["anchors"][0]["local_point"]=[2,0,0]
    out,b,r=reconcile(graph(),BehaviorProposal.model_validate(raw),frames())
    assert out==graph()
    assert r["requests"][0]["status"]=="conflict_preserved_original"
    assert r["requests"][0]["existing"]["component_id"]=="child"
    assert r["canonical_anchor_resolution"]["discrepancies"][0]["status"]=="conflict_preserved_original"
    assert r["requires_review"]
    assert next(a for a in b.anchors if a.id=="joint").local_point==(.5,0,0)

def test_component_reference_in_anchor_slot_has_specific_hint():
    import json
    raw=proposal().model_dump(mode="json")
    raw.pop("anchors")
    raw["constraints"]=[{"id":"slide","type":"guided_translation","target_component_id":"child","params":{"mode":"direct_state","guide_origin":"base","guide_axis":[0,1,0],"target_anchor_id":"joint","state_var_id":"t","amplitude":1}}]
    p=BehaviorProposal.model_validate(raw)
    out,b,r=reconcile(graph(),p,frames())
    with pytest.raises(ValueError) as e:
        compile_bound_behavior(b,out)
    details=json.loads(str(e.value).split(": ",1)[1])
    assert len(details["unresolved_bindings"])==1
    binding=details["unresolved_bindings"][0]
    assert binding["field"]=="guide_origin" and binding["reason"]=="component_id_used_where_anchor_id_required"
    assert "'base'" in binding["hint"] and "proposed_spatial_interfaces.new_anchors" in binding["hint"]


def test_historical_run_18_canonical_replay():
    from pathlib import Path
    from scripts.canonical_interface_replay import replay
    path=Path(__file__).parent/"fixtures"/"canonical-interface-run18.json"
    report=replay(path)
    for stage,attempt in report["attempts"].items():
        assert attempt["original_behavior_anchor_count"]==0
        assert attempt["original_graph_unchanged"]
        assert {a["id"] for a in attempt["canonical_inventory"]}=={"piston_pin","rod_crank_joint"}
        unresolved=attempt["diagnostics"]["unresolved_bindings"]
        assert len(unresolved)==2
        by_code={item.get("code", item.get("reason")):item for item in unresolved}
        assert by_code["component_id_used_where_anchor_id_required"]["field"]=="guide_origin"
        assert by_code["component_id_used_where_anchor_id_required"]["value"]=="engine_block"
        assert by_code["self_referential_bridge_endpoints"]["field"]=="external_bridge_anchor_ownership"
        assert by_code["self_referential_bridge_endpoints"]["value"]==["piston_pin","rod_crank_joint"]
        assert attempt["diagnostics"]["dependency_inference"]["ownership_inversions"]
        assert attempt["compile_error"] is not None  # Real missing reference remains.
    repair=report["attempts"]["original-physics-repair"]["reconciliation"]
    assert repair["idempotent"]==2 and repair["unapplied"]==0
    assert not repair["requires_review"]


def test_reparent_rigid_world_pose_and_reject_cycle_or_nonrigid():
    from app.spatial_interfaces import verify_rest_frames,rigid_local_pose
    import math
    g=graph()
    # Actual rigid world matrices with different rotations and translations.
    def transform(theta,pos):
        c,s=math.cos(theta),math.sin(theta)
        m=np.array([[c,-s,0,pos[0]],[s,c,0,pos[1]],[0,0,1,pos[2]],[0,0,0,1]])
        return m
    world={"base":transform(.2,[1,2,0]),"child":transform(.8,[3,4,1]),"other":transform(-.3,[-2,1,0])}
    f=[{"id":i,"matrix_world":m.flatten(order="F").tolist(),"local_bounds":{"min":[-.5]*3,"max":[.5]*3}} for i,m in world.items()]
    def request(i,parent):
        raw=proposal().model_dump(mode="json")
        raw["proposed_spatial_interfaces"]["reparent_requests"]=[{"component_id":i,"new_parent_id":parent,"justification":"Independent motion"}]
        return BehaviorProposal.model_validate(raw)
    out,_,r=reconcile(g,request("child","other"),f)
    assert out.parts[1].parent_id=="other" and out.parts[1].named_anchors==g.parts[1].named_anchors
    rec=r["requests"][0]
    assert rec["applied"] and rec["matrix_max_abs_error"]<1e-8 and r["mesh_geometry_unchanged"]
    assert g.parts[1].parent_id=="base"
    assert np.allclose(world["other"]@rigid_local_pose(np.linalg.inv(world["other"])@world["child"])[2],world["child"])
    bad,_,r=reconcile(g,request("base","child"),f)
    assert bad==g and r["unapplied"]==1
    bad,_,r=reconcile(g,request("child","other"),frames())
    assert bad==g and r["unapplied"]==1
    assert verify_rest_frames(f,f)["all_preserved"]
    moved=__import__("copy").deepcopy(f);moved[1]["matrix_world"][12]+=.01
    assert not verify_rest_frames(f,moved)["all_preserved"]
