from app.unified_semantics import reconcile_blueprint,reconcile_declaration,pulse_angle
from app.unified_live_pipeline import measure_progression

def test_self_parent_only():
    raw={"systems":[{"id":"a","parent_system_id":"a"},{"id":"b","parent_system_id":"a"}]}
    fixed,rows=reconcile_blueprint(raw)
    assert fixed["systems"][0]["parent_system_id"] is None and len(rows)==1
    assert raw["systems"][0]["parent_system_id"]=="a"
    assert fixed["systems"][1]==raw["systems"][1]

def test_identity_clock_only():
    raw={"state_variables":[{"id":"p","domain":[0,1]}],"relationships":[{"id":"x","kind":"visual_indicator","coordinate_space":"normalized_progress","state_id":"p","active_intervals":[[0,.5]]}]}
    fixed,rows=reconcile_declaration(raw)
    assert "state_id" not in fixed["relationships"][0] and len(rows)==1
    raw["state_variables"][0]["domain"]=[0,10]
    assert reconcile_declaration(raw)==(raw,[])

def test_pulse_signed_and_continuous():
    env={"coordinate_space":"normalized_progress","intervals":[(0,.5,1,"a"),(.5,1,-1,"b")]}
    assert [pulse_angle(env,p,{}) for p in (0,.25,.5,.75,1)]==[0,1,0,-1,0]

def test_clock_is_not_visible_motion():
    c={"position":[0,0,0],"quaternion":[0,0,0,1],"visible":True}
    frames=[{"states":{"time":p},"components":{"x":dict(c)}} for p in (0,1)]
    assert not measure_progression(frames)["meaningful_progression"]
    frames[1]["components"]["x"]["position"]=[1,0,0]
    assert measure_progression(frames)["meaningful_progression"]
