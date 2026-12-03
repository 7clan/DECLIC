import pytest
from app.unified_scientific import Variable,Equation,ScientificModel,solve
from app.unified_kinematics import Body,Site,KinematicModel

def model(rhs="force",unit="N"):
    return ScientificModel("a"*64,(
        Variable("mass","kg",2,"fixture",True),
        Variable("accel","m",1,"fixture"), # displacement, not acceleration
        Variable("force","N",8,"fixture",True),
        Variable("length","m",4,"fixture",True)),
        (Equation("relation","accel",rhs,unit,1,"fixture"),))

def test_dimension_mismatch():
    with pytest.raises(ValueError,match="dimension mismatch"):
        solve(model())

def test_safe_parser():
    with pytest.raises(ValueError):
        solve(model("__import__('os')","m"))

def test_symbolic_residual():
    r=solve(model("length","m"))
    assert r["accepted"] and r["values"]["accel"]==pytest.approx(4)
    assert abs(r["residuals"][0]["value"])<1e-8

def test_electrical_equation():
    m=ScientificModel("b"*64,(Variable("voltage","V",12,"fixture",True),
        Variable("resistance","ohm",4,"fixture",True),Variable("current","A",1,"fixture")),
        (Equation("ohm_law","voltage","current*resistance","V",1,"fixture"),))
    assert solve(m)["values"]["current"]==pytest.approx(3)

def test_inconsistent_constraints_not_accepted():
    m=model("length","m")
    m=ScientificModel(m.source_sha256,m.variables,m.equations+(
        Equation("conflict","accel","length*2","m",1,"fixture"),))
    assert not solve(m)["accepted"]

def test_underdetermined_constraints_not_accepted():
    m=ScientificModel("c"*64,(Variable("x","m",0,"fixture"),Variable("y","m",0,"fixture")),
        (Equation("coincidence","x","y","m",1,"fixture"),))
    assert not solve(m)["accepted"]

def test_81_kinematic_samples():
    m=KinematicModel([Body("driver",None,(0,0,0),"slide",(1,0,0)),
                      Body("follower",None,(0,0,0),"slide",(1,0,0))],
                     [Site("a","driver",(0,0,0)),Site("b","follower",(0,0,0))],
                     [("a","b")])
    previous=None
    for i in range(81):
        r=m.solve({"driver":i/80},previous)
        assert r["accepted"] and r["max_gap_m"]<1e-8
        assert r["qpos"][1]==pytest.approx(i/80)
        previous=r["qpos"]

def test_infeasible_kinematic_constraint():
    m=KinematicModel([Body("driver",None,(0,0,0),"slide",(1,0,0)),
                      Body("follower",None,(0,1,0),"slide",(1,0,0))],
                     [Site("a","driver",(0,0,0)),Site("b","follower",(0,0,0))],
                     [("a","b")])
    r=m.solve({"driver":0})
    assert not r["accepted"] and r["max_gap_m"]==pytest.approx(1)
