import pytest
from app.unified_scientific_ir import UnifiedScientificIR,evaluate,units

def test_conditional_numeric():
    for p,expected in [(0,.1),(.25,0),(1,0)]:
        value,dim=evaluate("phase < 0.25 ? 0.1 : 0.0",["phase"],{"phase":p},{"phase":{}})
        assert value==pytest.approx(expected)
        assert dim=={}

def test_symbolic_and_unbound_preserved():
    raw={"governing_equations":[{"id":"mapping","unit":"m","inputs":["q"],"expression":"x = G(q)"},
        {"id":"value","unit":"m","inputs":["q"],"expression":"length*cos(q)"}]}
    ir=UnifiedScientificIR.from_raw(raw)
    vals,_,rows=ir.evaluate_states({"q":0},{"q":{}})
    assert vals=={"q":0}
    assert {r["status"] for r in rows}=={"unsupported_unverified","unresolved_unverified"}

def test_measured_parameter():
    raw={"governing_equations":[{"id":"distance","unit":"scene_length","inputs":["q"],"expression":"length*cos(q)"}]}
    ir=UnifiedScientificIR.from_raw(raw,[{"equation_id":"distance","symbol":"length","value":2.1}])
    vals,_,rows=ir.evaluate_states({"q":0},{"q":{}})
    assert vals["distance"]==pytest.approx(2.1)
    assert rows[0]["status"]=="evaluated"

def test_incompatible_branches():
    with pytest.raises(ValueError):
        evaluate("a if p > 0 else b",["p","a","b"],{"p":1,"a":1,"b":1},{"p":{},"a":units("m"),"b":units("s")})

def test_malicious_expression():
    with pytest.raises(ValueError):
        evaluate("__import__('os') if p > 0 else 0",["p"],{"p":1},{"p":{}})
