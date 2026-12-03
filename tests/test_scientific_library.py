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
    assert len(CATALOG)>=23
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

def test_general_algebra_and_analysis():
    w=evaluate({"calls":[{"id":"balance","capability":"linear_system","operation":{"matrix":[[2,1],[1,3]],"vector":[5,5]}},{"id":"root","capability":"scalar_root","operation":{"expression":"x*x-2","interval":[0,2]}},{"id":"area","capability":"quadrature","operation":{"expression":"x*x","interval":[0,1]}},{"id":"sample","capability":"interpolation","operation":{"points":[[0,0],[0.5,2],[1,4]]}}]})
    assert abs(w["tracks"]["balance_x0"][0]-2)<1e-9
    assert abs(w["tracks"]["balance_x1"][0]-1)<1e-9
    assert abs(w["tracks"]["root"][0]-math.sqrt(2))<1e-9
    assert abs(w["tracks"]["area"][0]-1/3)<1e-9
    assert w["tracks"]["sample"][20]==1

def test_unambiguous_parameter_alias_and_call_duration():
    from app.scientific_library import evaluate
    plan={"parameters":[{"name":"frequency","value":2,"unit":"rad/s","provenance":"illustrative","evidence":"example"}],"calls":[{"id":"angle","capability":"expression","operation":{"expression":"frequency*t","unit":"rad"},"duration_seconds":3}]}
    result=evaluate(plan)
    assert result["tracks"]["angle"][-1]==6
    assert any(r["status"]=="normalized" and r["id"]=="frequency" for r in result["receipts"])
def test_conflicting_parameter_alias_is_not_guessed():
    from app.scientific_library import evaluate
    result=evaluate({"parameters":[{"name":"y","id":"x","value":1,"provenance":"illustrative"}],"calls":[]})
    assert not result["tracks"]
    assert any("Conflicting parameter" in r.get("reason","") for r in result["receipts"])

def test_constant_quantity_is_not_motion_coverage():
    from app.scientific_library import track_summary,planning_score
    w=evaluate({"calls":[{"id":"fixed","capability":"expression","operation":{"expression":"1/2"}},{"id":"moving","capability":"expression","operation":{"expression":"sin(2*pi*p)"}}]})
    assert track_summary(w)=={"varying_track_ids":["moving"],"constant_track_ids":["fixed"]}
    assert planning_score(w)>planning_score({"tracks":{"fixed":[.5]*81}})
def test_compile_only_builder_preflight():
    import shutil,pytest
    from app.library_code_preflight import syntax_check
    if not shutil.which("node"):pytest.skip("Node parser unavailable")
    # Exact syntax failure observed in the archived live run.
    assert syntax_check("return p=>{const theta = p * Math.35 * Math.PI * 4;}")["status"]=="invalid"
    assert syntax_check("return p=>{const theta = p * Math.PI * 4;}")["status"]=="parsed"
    assert syntax_check("(THREE,scene,api)=>{throw Error('must not execute');}")["status"]=="parsed"
