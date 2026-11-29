import math,json
import pytest
from app.experiments import falling_plan,fall_distance,impact_time,evaluate,validate_plan
from app.course_lab import trial_outputs

def test_falling_objects_physics_and_drag():
    plan=falling_plan("en")
    assert plan["clock"]=="time"
    assert len([o for o in plan["objects"] if "drag" in o])==2
    values={v["id"]:v["value"] for v in plan["variables"]}
    values["air"]=0
    out=trial_outputs(plan,values)
    assert out[2]["value"]==pytest.approx(math.sqrt(8/9.81))
    assert out[3]["value"]==pytest.approx(out[2]["value"])
    values.update(air=1,time=.6)
    assert trial_outputs(plan,values)[0]["value"]<trial_outputs(plan,values)[1]["value"]
    values.update(feather_h=.2,time=0)
    out=trial_outputs(plan,values)
    assert out[3]["value"]<out[2]["value"]
    values["time"]=out[3]["value"]+.01
    out=trial_outputs(plan,values)
    assert out[1]["value"]==pytest.approx(0)
    assert out[0]["value"]>0
    assert falling_plan("ar")["title"]=="سقوط القلم والريشة"

def test_drag_optional_metadata_does_not_reject_plan():
    plan=falling_plan("en")
    plan["objects"][5]["drag"]["variable"]="nonexistent"
    cleaned=validate_plan(json.dumps(plan))
    assert "drag" not in cleaned["objects"][5]

def test_small_drag_limit():
    assert fall_distance(.6,9.81,1e-10)==pytest.approx(9.81*.6**2/2)
    assert fall_distance(impact_time(4,9.81,2.5),9.81,2.5)==pytest.approx(4)

def test_general_duration_metadata_is_optional():
    plan=falling_plan("en")
    assert plan["duration"][0]=="max"
    plan["duration"]=["/",1,0]
    assert "duration" not in validate_plan(json.dumps(plan))
    plan["duration"]=3
    assert validate_plan(json.dumps(plan))["duration"]==3
