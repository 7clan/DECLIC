import pytest
from app.advanced_beam import BeamCase,analyze
def model(**kw):
    return BeamCase(**dict(dict(length=8,young_gpa=200,area=.02,inertia=.0001,depth=.2,supports=[{"x":0,"kind":"pin"},{"x":8,"kind":"roller"}],loads=[{"x":4,"vertical":12}]),**kw))
def test_simply_supported_point():
    r=analyze(model())
    assert [x["vertical_kn"] for x in r["reactions"]]==pytest.approx([6,6])
    assert max(x["moment_knm"] for x in r["samples"])==pytest.approx(24)
    assert min(x["deflection_mm"] for x in r["samples"])==pytest.approx(-6.4)
def test_cantilever_point_axial_and_couple():
    r=analyze(model(length=4,supports=[{"x":0,"kind":"fixed"}],loads=[{"x":4,"vertical":10,"horizontal":2,"couple":3}]))
    s=r["reactions"][0]
    assert (s["horizontal_kn"],s["vertical_kn"],s["moment_knm"])==pytest.approx((-2,10,37))
    assert r["samples"][-1]["deflection_mm"]==pytest.approx((-10*4**3/3+3*4**2/2)/20000*1000)
def test_uniform_load_and_self_weight():
    c=model(loads=[],udl=2,density=1000)
    q=2+1000*.02*9.80665/1000
    r=analyze(c)
    assert r["reactions"][0]["vertical_kn"]==pytest.approx(q*4)
    assert min(x["deflection_mm"] for x in r["samples"])==pytest.approx(-5*q*8**4/(384*20000)*1000)
def test_overhang_equilibrium():
    r=analyze(model(supports=[{"x":1,"kind":"pin"},{"x":6,"kind":"roller"}],loads=[{"x":0,"vertical":4},{"x":8,"vertical":6}]))
    assert sum(x["vertical_kn"] for x in r["reactions"])==pytest.approx(10)
    assert sum(x["vertical_kn"]*x["x"] for x in r["reactions"])==pytest.approx(48)
def test_unstable():
    with pytest.raises(ValueError):analyze(model(supports=[{"x":0,"kind":"pin"}]))
