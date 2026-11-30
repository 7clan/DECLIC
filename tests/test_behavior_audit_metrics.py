from scripts.behavior_audit_metrics import summarize_frames,compare_frames
from app.structural_scene3d import Graph,anchor_inventory
from app.physical_behavior import PhysicalBehaviorModel,compile_bound_behavior
import pytest

def graph():
    return Graph.model_validate({"parts":[{"id":"part","parent_id":None,"local_offset":[0,0,0],"named_anchors":[{"id":"tip","local_point":[0,1,0]}]}],"steps":[{"title":"Test","narration":"Test"}]})

def test_locked_anchor():
    g=graph()
    raw={"state_variables":[{"id":"t","unit":"s","domain":[0,1],"rate_per_second":1,"cyclic":False}],"anchors":anchor_inventory(g),"constraints":[],"events":[],"telemetry_targets":[]}
    assert compile_bound_behavior(PhysicalBehaviorModel.model_validate(raw),g)["anchors"][0]["id"]=="tip"
    raw["anchors"][0]["local_point"]=[0,2,0]
    with pytest.raises(ValueError,match="anchor differs"):compile_bound_behavior(PhysicalBehaviorModel.model_validate(raw),g)

def frame(p,on,x):
    return {"progress":p,"states":{"t":p},"events":{"event":{"active":on}},"measurements":{"bridge":{"length_residual":x}},"warnings":[],"transforms":[{"id":"part","position":[x,0,0],"quaternion":[0,0,0,1],"scale":[1,1,1],"visible":True}]}

def test_summary_and_same_phase_shift():
    a=[frame(0,False,0),frame(.5,True,1),frame(1,False,0)]
    s=summarize_frames(a)
    assert s["events"]["event"]["fire_count"]==1
    assert s["events"]["event"]["active_duration_ratio"]==.5
    assert s["constraints"]["bridge"]["length_residual"]["peak_phase"]==.5
    assert not s["complete"]
    d=compare_frames(a,[frame(0,False,0),frame(.5,True,2),frame(1,False,0)])
    assert d["component_shifts"]["part"]["max_world_position_shift"]==1
