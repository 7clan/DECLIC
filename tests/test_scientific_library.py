import json,math
from app.scientific_library import search,evaluate,track_binding,CATALOG
def val(v,unit=""):
    return {"value":v,"unit":unit,"provenance":"illustrative","evidence":"analytic fixture"}
def law(id,cap,inputs,duration=2):
    return {"id":id,"capability":cap,"inputs":{k:val(v) for k,v in inputs.items()},"duration_seconds":duration}
def test_catalog_retrieval():
    assert "logistic" in {r["id"] for r in search("logistic population capacity")}
    assert "sweep" in {r["id"] for r in search("tube curved path")}
    assert "serial_fk" in {r["id"] for r in search("articulated kinematics")}
    assert len(CATALOG)==19
def test_shared_relaxation_law_electrical_and_thermal():
    for initial,equilibrium,tau in [(0,5,2),(80,20,10)]:
        w=evaluate({"calls":[law("x","first_order_relaxation",{"initial":initial,"equilibrium":equilibrium,"tau_seconds":tau})]})
        assert abs(w["tracks"]["x"][-1]-(equilibrium+(initial-equilibrium)*math.exp(-2/tau)))<1e-9
def test_biology_and_mechanics():
    w=evaluate({"calls":[law("pop","logistic",{"initial":10,"capacity":100,"rate":1}),law("pos","constant_acceleration",{"initial":0,"velocity":2,"acceleration":3})]})
    assert abs(w["tracks"]["pop"][-1]-100/(1+9*math.exp(-2)))<1e-8
    assert abs(w["tracks"]["pos"][-1]-10)<1e-8
def test_optics():
    w=evaluate({"calls":[law("angle","snell",{"n1":1,"n2":1.5,"angle":math.pi/6})]})
    assert abs(w["tracks"]["angle"][0]-math.asin(1/3))<1e-8
def test_coupled_ode_conservation():
    w=evaluate({"calls":[{"id":"reaction","capability":"coupled_ode","operation":{"states":["a","b"],"initial":[1,0],"rhs":["-a","a"],"duration_seconds":2}}]})
    assert abs(w["tracks"]["reaction_a"][-1]-math.exp(-2))<1e-7
    assert max(abs(a+b-1) for a,b in zip(w["tracks"]["reaction_a"],w["tracks"]["reaction_b"]))<1e-8
def test_fk():
    w=evaluate({"calls":[{"id":"q","capability":"expression","operation":{"expression":"pi*p"}},{"id":"tip","capability":"serial_fk","operation":{"links":[{"offset":[0,0,0],"axis":[0,0,1],"angle_track":"q"}],"tip_offset":[1,0,0]}}]})
    assert abs(w["tracks"]["tip_x"][-1]+1)<1e-8
def test_unknown_and_invalid():
    w=evaluate({"calls":[law("x","first_order_relaxation",{"initial":1,"equilibrium":0,"tau_seconds":0}),{"id":"y","capability":"not_here"},{"id":"z","capability":"expression","operation":{"expression":"__import__('os')"}}]})
    assert not w["tracks"] and all(r["status"]=="unresolved" for r in w["receipts"])
def test_binding_only_relevant():
    w=evaluate({"calls":[{"id":"x","capability":"expression","operation":{"expression":"p"}},{"id":"y","capability":"expression","operation":{"expression":"p*p"}}]})
    body,receipt=track_binding("return p=>{science('x',p);};",w)
    assert receipt["available_track_ids"]==["x"] and '"y":' not in body
    assert not receipt["scientific_certification"]
