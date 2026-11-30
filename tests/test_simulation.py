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

def test_relaxed_model_normalizes_and_retains_valid_parts():
    model={"plan":{"title":"Pendulum","variables":[{"id":"L","min":"0.2","max":2,"default":1,"unit":"m"},{"id":"g","min":9.81,"max":9.81,"value":9.81},{"id":"extra","min":0,"max":1,"value":0}],"outputs":[{"name":"Period","formula":"2*pi*sqrt(L/g)","unit":"s"},{"label":"Invalid","expr":["/",1,0]}],"shapes":[{"type":"circle","cx":"100+L*50","cy":100,"radius":10,"color":"#123456"},{"type":"polygon","points":[1,2,3]}]}}
    plan=validate_plan(json.dumps(model))
    values={v["id"]:v["value"] for v in plan["variables"]}
    assert len(plan["outputs"])==1 and len(plan["objects"])==1
    assert evaluate(plan["outputs"][0]["expr"],values)==pytest.approx(2*math.pi/math.sqrt(9.81))
    assert plan["objects"][0]["color"]=="ink"
    assert plan["warnings"]
    assert len(trial_outputs(plan,values))==1

def test_larger_plan_and_resource_safe_formula():
    p=falling_plan("en")
    p["variables"] += [{"id":"v"+str(i),"min":0,"max":1,"value":0} for i in range(7)]
    p["outputs"] += [{"label":"Additional","expr":"1+2+3"} for i in range(8)]
    p["objects"] += [{"kind":"circle","x":100,"y":120,"r":2} for i in range(30)]
    clean=validate_plan(json.dumps(p))
    assert len(clean["variables"])>5 and len(clean["outputs"])>5 and len(clean["objects"])>24
    p["outputs"]=[{"label":"Unsafe","expr":"__import__('os').system('echo unsafe')"}]
    with pytest.raises(ValueError,match="no_usable_outputs"):validate_plan(json.dumps(p))

def test_infer_clock_and_recover_time_range_without_losing_moving_objects():
    model={"title":"Race","variables":[{"id":"speed","min":1,"max":10,"value":5},{"id":"t","units":"seconds","range":[0,20],"initial_value":0}],"outputs":[{"label":"Distance","expr":"speed*t"}],"objects":[{"kind":"circle","cx":"50+min(500,speed*t*5)","cy":100,"radius":10}]}
    clean=validate_plan(json.dumps(model))
    assert clean["clock"]=="t" and len(clean["objects"])==1
    vals={v["id"]:v["value"] for v in clean["variables"]}
    assert evaluate(clean["objects"][0]["x"],vals)==50
    vals["t"]=10
    assert evaluate(clean["objects"][0]["x"],vals)==300

def test_static_time_output_does_not_invent_playback():
    p={"variables":[{"id":"speed","min":1,"max":10,"value":5},{"id":"time","unit":"s","min":0,"max":20,"value":0}],"outputs":[{"expr":"100/speed"}],"objects":[{"kind":"circle","x":100,"y":100,"r":10}]}
    assert "clock" not in validate_plan(json.dumps(p))


@pytest.mark.parametrize("symbol,formula,unit",[
    ("time","50+min(450,speed*time*5)","m/s"),
    ("t","300+100*sin(t*speed)","rad/s"),
    ("elapsed_time","100+200*(1-exp(-elapsed_time*speed))","1/s"),
    ("temps","300+20*cos(temps*speed)","rad/s"),
])
def test_missing_clock_metadata_recovered_for_varied_dynamic_geometry(symbol,formula,unit):
    model={"variables":[{"id":"speed","min":1,"max":10,"value":2,"unit":unit}],
           "outputs":[{"id":"period","label":"Illustrative duration","expr":"10/speed","unit":"s"}],
           "duration":"period",
           "objects":[{"kind":"circle","x":formula,"y":100,"r":8}]}
    plan=validate_plan(json.dumps(model))
    assert plan["clock"]==symbol
    assert evaluate(plan["duration"],{"speed":2,symbol:0})==5
    assert evaluate(plan["duration"],{"speed":5,symbol:0})==2
    vals={v["id"]:v["value"] for v in plan["variables"]}
    a=evaluate(plan["objects"][0]["x"],vals)
    vals[symbol]=0.5
    assert evaluate(plan["objects"][0]["x"],vals)!=pytest.approx(a)

def test_declared_clock_missing_numeric_bound_uses_observation_window():
    model={"clock":"tau","duration":"length/speed",
           "variables":[{"id":"tau","unit":"s"},{"id":"length","min":2,"max":10,"value":6},
                        {"id":"speed","min":1,"max":3,"value":2}],
           "outputs":[{"label":"Travel time","expr":"length/speed"}],
           "objects":[{"kind":"circle","x":"20+min(length,speed*tau)*30","y":80,"r":8}]}
    plan=validate_plan(json.dumps(model))
    assert plan["clock"]=="tau"
    assert evaluate(plan["duration"],{"length":6,"speed":2,"tau":0})==3

def test_time_only_in_label_does_not_create_animation():
    model={"variables":[{"id":"speed","min":1,"max":10,"value":5}],
           "outputs":[{"label":"Duration","expr":"100/speed"}],
           "objects":[{"kind":"text","x":100,"y":100,"text":"time"}]}
    plan=validate_plan(json.dumps(model))
    assert "clock" not in plan


def test_recover_motion_through_named_computed_quantity():
    model={"variables":[{"id":"v","min":1,"max":10,"value":3}],
           "outputs":[{"id":"position","expr":"min(500,50+v*time*5)"}],
           "objects":[{"kind":"circle","x":"$position","y":100,"r":8}]}
    plan=validate_plan(json.dumps(model))
    assert plan["clock"]=="time"
    assert len(plan["objects"])==1
    assert evaluate(plan["outputs"][0]["expr"],{"v":3,"time":2})==80

def test_computed_travel_time_is_not_a_playback_clock():
    model={"variables":[{"id":"speed","min":1,"max":10,"value":5}],
           "outputs":[{"id":"t","expr":"100/speed"}],
           "objects":[{"kind":"rect","x":50,"y":100,"w":"5*t","h":15}]}
    plan=validate_plan(json.dumps(model))
    assert "clock" not in plan
    assert plan["objects"][0]["w"]==["*",5,"$t"]
