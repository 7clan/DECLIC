import pytest
from app.truss import TrussCase,solve
from app.answer_ocr import transcribe
def bar(yield_mpa=None,force=100):
    return TrussCase(nodes=[{"x":0,"y":0,"fix_x":True,"fix_y":True},{"x":2,"y":0,"fix_y":True,"fx":force}],members=[{"a":0,"b":1,"area":.001,"young_gpa":200,"yield_mpa":yield_mpa,"hardening_ratio":.1}])
def test_linear_bar():
    r=solve(bar())
    assert r["nodes"][1]["ux_mm"]==pytest.approx(1)
    assert r["nodes"][0]["rx_kn"]==pytest.approx(-100)
    assert r["members"][0]["stress_mpa"]==pytest.approx(100)
def test_bilinear_bar():
    r=solve(bar(50))
    assert r["nodes"][1]["ux_mm"]==pytest.approx(5.5)
    assert r["members"][0]["yielded"]
    assert r["members"][0]["stress_mpa"]==pytest.approx(100)
def test_mechanism():
    c=bar();c.nodes[1].fix_y=False
    with pytest.raises(ValueError):solve(c)
def test_bad_photo():
    with pytest.raises(ValueError):transcribe(b"not an image")
