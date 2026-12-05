import json
from scripts.blueprint_library_lookup import select,prepare,catalogue
def test_source_lookup_is_deterministic_and_bounded():
    c={"question":"curved tube along a path and oscillation","sources":[{"page":3,"excerpt":"A tube follows a curved centerline. The periodic oscillation varies sinusoidally."}]}
    r=select(c)
    assert r==select(c)
    assert "sweep" in {x["id"] for x in r}
    assert "sinusoid" in {x["id"] for x in r}
    assert len(r)<=10
    assert all(x["question_terms"] or x["page_terms"] for x in r)
def test_only_source_context_used_even_on_recovery():
    c={"question":"curved tube","sources":[{"page":0,"excerpt":"curved path"}]}
    p="Schema words logistic enzyme population\nSOURCE DATA "+json.dumps(c)
    a,ra=prepare(p)
    b,rb=prepare(p+"\nPREVIOUS RESPONSE AND ERRORS: ohm current resistance")
    assert a==b and ra==rb
    assert "sweep" in ra["candidate_ids"]
    assert "ohm" not in ra["candidate_ids"]
def test_empty_lookup_does_not_invent_matches():
    assert select({"question":"","sources":[]})==[]
    assert len(catalogue())>=23
