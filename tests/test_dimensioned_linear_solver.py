import pytest
from app.dimensioned_linear_solver import solve_linear
L=[1,0,0,0,0,0,0];F=[1,1,-2,0,0,0,0];K=[0,1,-2,0,0,0,0]
def fixture():
    return {"variables":[{"id":"u","dimension":L},{"id":"v","dimension":L}],"equations":[{"id":"a","dimension":F,"evidence":"Controlled spring equilibrium, not a PDF","terms":[{"variable":"u","coefficient_si":200,"dimension":K},{"variable":"v","coefficient_si":-100,"dimension":K}],"rhs_si":10},{"id":"b","dimension":F,"evidence":"Controlled spring equilibrium","terms":[{"variable":"u","coefficient_si":-100,"dimension":K},{"variable":"v","coefficient_si":100,"dimension":K}],"rhs_si":0}]}
def test_dimensioned_solution_and_residuals():
    r=solve_linear(fixture())
    assert r["rank"]==2 and r["values_si"]["u"]==pytest.approx(.1)
    assert r["values_si"]["v"]==pytest.approx(.1)
    assert max(abs(q["residual_si"]) for q in r["equation_receipts"])<1e-10
def test_wrong_dimension_missing_equation_and_conflict():
    d=fixture();d["equations"][0]["terms"][0]["dimension"]=L
    with pytest.raises(ValueError,match="Dimension"):solve_linear(d)
    d=fixture();d["equations"].pop()
    with pytest.raises(ValueError,match="Underdetermined"):solve_linear(d)
    d=fixture();d["equations"].append({**d["equations"][0],"id":"conflict","rhs_si":100})
    with pytest.raises(ValueError,match="Inconsistent"):solve_linear(d)


def test_prescribed_phase_schedule_preserves_signs_and_equation_residuals():
    from app.dimensioned_linear_solver import solve_phase_series
    d=fixture();loads=[(i-40)/40 for i in range(81)]
    r=solve_phase_series(d,loads)
    assert len(r["phases"])==81
    for f,row in zip(loads,r["phases"]):
        assert row["values_si"]["u"]==pytest.approx(.1*f,abs=1e-12)
        assert row["values_si"]["v"]==pytest.approx(.1*f,abs=1e-12)
        assert max(abs(q["residual_si"]) for q in row["equation_receipts"])<1e-10
    assert d==fixture()
    with pytest.raises(ValueError):solve_phase_series(d,[1])


def test_independent_loads_do_not_scale_other_equations():
    from app.dimensioned_linear_solver import solve_independent_load_series
    d=fixture()
    d["equations"][1]["rhs_si"]=3
    r=solve_independent_load_series(d,{"a":[i/8 for i in range(81)]})
    for i,row in enumerate(r["phases"]):
        assert row["rhs_si"]=={"a":i/8,"b":3}
        assert row["values_si"]["v"]-row["values_si"]["u"]==pytest.approx(.03)
        assert max(abs(e["residual_si"]) for e in row["equation_receipts"])<1e-10
    assert d["equations"][0]["rhs_si"]==10
    with pytest.raises(ValueError):solve_independent_load_series(d,{"missing":[0]*81})


def test_dynamic_state_with_explicit_units_and_initial_conditions():
    import math
    from app.dimensioned_linear_solver import integrate_linear_state
    d={"states":[{"id":"x","dimension":L,"initial_si":2}],"rates":[{"state":"x","constant_dimension":[1,0,-1,0,0,0,0],"constant_si":0,"evidence":"Controlled first-order decay","terms":[{"state":"x","dimension":[0,0,-1,0,0,0,0],"coefficient_si":-2}]}],"duration_seconds":2,"substeps_per_phase":2}
    r=integrate_linear_state(d)
    assert len(r["phases"])==81
    assert r["phases"][0]["values_si"]["x"]==2
    assert r["phases"][-1]["values_si"]["x"]==pytest.approx(2*math.exp(-4),rel=1e-6)
    assert r["step_refinement_relative_difference"]["x"]<1e-6
    d["rates"][0]["terms"][0]["dimension"]=L
    with pytest.raises(ValueError,match="Dimensionally"):integrate_linear_state(d)

def test_dynamic_three_resolution_receipt():
    from app.dimensioned_linear_solver import integrate_linear_state
    raw={"states":[{"id":"x","dimension":[0]*7,"initial_si":1.}],"rates":[{"state":"x","constant_si":0.,"constant_dimension":[0,0,-1,0,0,0,0],"terms":[{"state":"x","coefficient_si":-4.,"dimension":[0,0,-1,0,0,0,0]}],"evidence":"Controlled exponential decay"}],"duration_seconds":1.,"substeps_per_phase":1}
    r=integrate_linear_state(raw)
    c=r["three_resolution_convergence"]["x"]
    assert c["fine_to_finer_si"]<c["coarse_to_fine_si"]
    assert 12<c["observed_error_ratio"]<20
    assert r["phases"][-1]["values_si"]["x"]==pytest.approx(__import__("math").exp(-4),abs=1e-7)


def test_explicit_conserved_total_and_wrong_dimensions():
    from app.dimensioned_linear_solver import integrate_linear_state,audit_linear_conservation
    d=[0,1,0,0,0,0,0];rate=[0,1,-1,0,0,0,0];k=[0,0,-1,0,0,0,0]
    s={"states":[{"id":"a","dimension":d,"initial_si":1},{"id":"b","dimension":d,"initial_si":0}],"rates":[{"state":name,"constant_si":0,"constant_dimension":rate,"terms":[{"state":"a","coefficient_si":sign,"dimension":k}],"evidence":"Controlled closed transfer"} for name,sign in (("a",-2),("b",2))],"duration_seconds":1,"substeps_per_phase":1}
    r=integrate_linear_state(s);inv=[{"id":"mass","weights":{"a":1,"b":1},"absolute_tolerance_si":1e-10,"evidence":"Controlled total mass"}]
    assert audit_linear_conservation(s,r,inv)["rows"][0]["status"]=="matches_declared_constant_total"
    r["phases"][40]["values_si"]["b"]+=.1
    assert audit_linear_conservation(s,r,inv)["rows"][0]["status"]=="conservation_mismatch"
    s["states"][1]["dimension"]=[1,0,0,0,0,0,0]
    with pytest.raises(ValueError,match="unlike"):audit_linear_conservation(s,r,inv)

def test_conservation_equations_find_hidden_violation_at_zero_initial_state():
    from app.dimensioned_linear_solver import audit_conservation_equations,integrate_linear_state
    d=[0,1,0,0,0,0,0];rate=[0,1,-1,0,0,0,0];k=[0,0,-1,0,0,0,0]
    s={"states":[{"id":"a","dimension":d,"initial_si":0},{"id":"b","dimension":d,"initial_si":0}],"rates":[{"state":name,"constant_si":0,"constant_dimension":rate,"terms":[{"state":"a","coefficient_si":sign,"dimension":k}],"evidence":"Controlled closed transfer"} for name,sign in (("a",-2),("b",2))],"duration_seconds":1,"substeps_per_phase":1}
    inv=[{"id":"total","weights":{"a":1,"b":1}}]
    assert audit_conservation_equations(s,inv)["rows"][0]["status"]=="algebraic_invariant"
    s["rates"][1]["terms"][0]["coefficient_si"]=1
    assert all(p["values_si"]["a"]==p["values_si"]["b"]==0 for p in integrate_linear_state(s)["phases"])
    assert audit_conservation_equations(s,inv)["rows"][0]["status"]=="not_an_invariant_of_declared_equations"


def test_equation_consistency_is_invariant_to_row_scaling():
    import copy
    for factor in (1.,1e-15,1e15):
        d=fixture()
        conflicting=copy.deepcopy(d["equations"][0]);conflicting["id"]="conflict";conflicting["rhs_si"]=20
        d["equations"].append(conflicting)
        for row in d["equations"]:
            row["rhs_si"]*=factor
            for term in row["terms"]:term["coefficient_si"]*=factor
        with pytest.raises(ValueError,match="Inconsistent"):solve_linear(d)
        d["equations"].pop()
        assert solve_linear(d)["values_si"]["u"]==pytest.approx(.1)


def test_time_varying_rate_forcing_matches_integrated_ramp():
    from app.dimensioned_linear_solver import integrate_linear_state
    R=[1,0,-1,0,0,0,0]
    s={"states":[{"id":"x","dimension":L,"initial_si":0}],"rates":[{"state":"x","constant_dimension":R,"constant_si":0,"evidence":"Controlled zero baseline rate","terms":[]}],"duration_seconds":2,"substeps_per_phase":1}
    f={"x":{"dimension":R,"evidence":"Controlled rate ramp","values_si":[i/80*2 for i in range(81)]}}
    r=integrate_linear_state(s,f)
    assert r["forcing_schedule_supplied"]
    for row in r["phases"]:assert row["values_si"]["x"]==pytest.approx(row["time_seconds"]**2/2,abs=1e-10)
    f["x"]["dimension"]=L
    with pytest.raises(ValueError,match="forcing dimension"):integrate_linear_state(s,f)


def test_dimensioned_nonlinear_decay_and_conserved_transfer():
    from app.dimensioned_linear_solver import integrate_linear_state,audit_linear_conservation
    D=[0,1,0,0,0,0,0];R=[0,1,-1,0,0,0,0];K=[0,-1,-1,0,0,0,0]
    s={"states":[{"id":"a","dimension":D,"initial_si":1},{"id":"b","dimension":D,"initial_si":0}],"rates":[{"state":k,"constant_dimension":R,"constant_si":0,"evidence":"Controlled nonlinear transfer","terms":[]} for k in ("a","b")],"duration_seconds":1,"substeps_per_phase":2}
    terms=[{"state":k,"powers":{"a":2},"coefficient_si":c,"dimension":K,"evidence":"Controlled quadratic transfer"} for k,c in (("a",-2),("b",2))]
    r=integrate_linear_state(s,nonlinear_terms=terms)
    assert r["polynomial_coupling_count"]==2
    for p in r["phases"]:
        assert p["values_si"]["a"]==pytest.approx(1/(1+2*p["time_seconds"]),abs=1e-8)
        assert p["values_si"]["a"]+p["values_si"]["b"]==pytest.approx(1,abs=1e-10)
    terms[0]["dimension"]=R
    with pytest.raises(ValueError,match="Dimensionally incompatible polynomial"):integrate_linear_state(s,nonlinear_terms=terms)


def test_implicit_linear_stiff_decay_stays_finite_and_nonnegative():
    from app.dimensioned_linear_solver import integrate_linear_state
    D=[0]*7;R=[0,0,-1,0,0,0,0]
    s={"states":[{"id":"x","dimension":D,"initial_si":1}],"rates":[{"state":"x","constant_dimension":R,"constant_si":0,"evidence":"Controlled fast relaxation","terms":[{"state":"x","coefficient_si":-10000,"dimension":R}]}],"duration_seconds":1,"substeps_per_phase":1}
    r=integrate_linear_state(s,method="implicit_euler_linear")
    values=[p["values_si"]["x"] for p in r["phases"]]
    assert values[0]==1 and all(0<=b<=a for a,b in zip(values,values[1:])) and values[-1]<1e-10
    assert r["integration_method"]=="implicit_euler_linear"
    with pytest.raises(ValueError,match="Unstable"):integrate_linear_state(s)


def test_explicit_refinement_tolerance_controls_track_release():
    from app.dimensioned_linear_solver import integrate_to_tolerance
    D=[0]*7;R=[0,0,-1,0,0,0,0]
    s={"states":[{"id":"x","dimension":D,"initial_si":1}],"rates":[{"state":"x","constant_dimension":R,"constant_si":0,"evidence":"Controlled decay","terms":[{"state":"x","coefficient_si":-20,"dimension":R}]}],"duration_seconds":1,"substeps_per_phase":1}
    r=integrate_to_tolerance(s,{"x":1e-7})
    assert r["solution"] is not None and len(r["attempts"])>1
    assert r["solution"]["step_refinement_max_difference_si"]["x"]<=1e-7


def test_sampled_threshold_event_preserves_direction_and_time_bracket():
    from app.dimensioned_linear_solver import sampled_threshold_events
    s={"phases":[{"time_seconds":i/40,"values_si":{"x":i/80}} for i in range(81)]}
    r=sampled_threshold_events(s,[{"id":"hit","state":"x","threshold_si":.503,"direction":"rising","evidence":"Explicit threshold"}])
    h=r["events"][0]["hits"][0];assert h["bracket_sample_indices"]==[40,41]
    assert h["estimated_time_seconds"]==pytest.approx(1.006)
    assert sampled_threshold_events(s,[{"id":"hit","state":"x","threshold_si":.503,"direction":"falling","evidence":"Explicit threshold"}])["events"][0]["hits"]==[]


def test_polynomial_invariant_is_not_just_a_single_trajectory_match():
    from app.dimensioned_linear_solver import audit_polynomial_conservation
    D=[0]*7;R=[0,0,-1,0,0,0,0]
    s={"states":[{"id":k,"dimension":D,"initial_si":v} for k,v in (("a",1),("b",0))],"rates":[{"state":k,"constant_dimension":R,"constant_si":0,"evidence":"Controlled rate","terms":[]} for k in ("a","b")],"duration_seconds":1,"substeps_per_phase":1}
    terms=[{"state":k,"powers":{"a":2},"coefficient_si":v,"dimension":R,"evidence":"Controlled quadratic transfer"} for k,v in (("a",-2),("b",2))]
    inv=[{"id":"sum","weights":{"a":1,"b":1}}]
    assert audit_polynomial_conservation(s,terms,inv)["rows"][0]["status"]=="algebraic_invariant"
    terms[1]["coefficient_si"]=1
    assert audit_polynomial_conservation(s,terms,inv)["rows"][0]["status"]=="not_an_invariant_of_declared_equations"


def test_state_domain_observation_does_not_clamp_trajectory():
    from app.dimensioned_linear_solver import audit_state_domains
    s={"phases":[{"values_si":{"x":i/80}} for i in range(81)]};d=[{"state":"x","bounds_si":[0,.5],"tolerance_si":0,"evidence":"Controlled bounds"}]
    r=audit_state_domains(s,d)["rows"][0];assert r["maximum_domain_violation_si"]==.5 and r["violating_phases"]==list(range(41,81)) and s["phases"][-1]["values_si"]["x"]==1


def test_sampled_rate_balance_detects_wrong_trajectory():
    from app.dimensioned_linear_solver import audit_sampled_rate_balance
    s={"phases":[{"time_seconds":i/80,"values_si":{"x":(i/80)**2}} for i in range(81)]}
    assert audit_sampled_rate_balance(s,"x",[2*i/80 for i in range(81)],1e-12)["status"]=="sampled_rate_balance_matches"
    assert audit_sampled_rate_balance(s,"x",[0]*81,1e-6)["status"]=="sampled_rate_balance_mismatch"


def test_periodic_closure_only_checks_declared_states():
    from app.dimensioned_linear_solver import sampled_cycle_closure
    s={"phases":[{"values_si":{"x":i/80,"y":0}} for i in range(81)]}
    r=sampled_cycle_closure(s,[{"state":"x","tolerance_si":.01,"evidence":"Explicit periodic condition"},{"state":"y","tolerance_si":.01,"evidence":"Explicit periodic condition"}])
    assert [x["status"] for x in r["rows"]]==["cycle_not_closed","sampled_endpoints_close"]


def test_phase_time_alignment_requires_declared_physical_duration():
    from app.dimensioned_linear_solver import audit_phase_time_alignment
    s={"phases":[{"time_seconds":2*i/80} for i in range(81)]};assert audit_phase_time_alignment(s,2)["status"]=="aligned"
    assert audit_phase_time_alignment(s,1)["status"]=="physical_time_mismatch"


def test_integration_retains_state_units_and_duration():
    from app.dimensioned_linear_solver import integrate_linear_state
    D=[1,0,0,0,0,0,0];R=[1,0,-1,0,0,0,0]
    s={"states":[{"id":"x","dimension":D,"initial_si":0}],"rates":[{"state":"x","constant_dimension":R,"constant_si":1,"evidence":"Controlled constant velocity","terms":[]}],"duration_seconds":2,"substeps_per_phase":1}
    r=integrate_linear_state(s);assert r["state_dimensions"]=={"x":D} and r["duration_seconds"]==2 and r["phases"][-1]["time_seconds"]==2
