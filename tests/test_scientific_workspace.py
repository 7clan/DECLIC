import math
from app.scientific_workspace import execute,bind
def test_expression_and_missing():
    w=execute({"parameters":[{"id":"r","value":2,"unit":"m","provenance":"illustrative"}],"operations":[{"id":"angle","kind":"expression","expression":"2*pi*p"},{"id":"x","kind":"expression","expression":"r*cos(angle)"},{"id":"bad","kind":"expression","expression":"missing+1"}]})
    assert abs(w["tracks"]["x"][40]+2)<1e-9
    assert w["receipts"][-1]["status"]=="unresolved"
    assert "science=" in bind("return p=>{};",w)
def test_ode():
    w=execute({"operations":[{"id":"decay","kind":"ode","state":"y","rhs":"-y","initial":1,"duration_seconds":2}]})
    assert abs(w["tracks"]["decay"][-1]-math.exp(-2))<1e-6
def test_unsafe():
    w=execute({"operations":[{"id":"bad","kind":"expression","expression":"__import__('os')"}]})
    assert not w["tracks"]
def test_fk():
    w=execute({"operations":[{"id":"q","kind":"expression","expression":"pi*p"},{"id":"tip","kind":"serial_fk","links":[{"offset":[0,0,0],"axis":[0,0,1],"angle_track":"q"}],"tip_offset":[1,0,0]}]})
    assert abs(w["tracks"]["tip_x"][-1]+1)<1e-8
