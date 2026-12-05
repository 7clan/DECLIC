import pytest
from app.ai_declic_reader import verify
def test_exact_quote_and_name_grounding():
    pages=[{"page":2,"text":"The circular shaft supports the moving sleeve."}]
    accepted={"name":"shaft","page":2,"evidence":"The circular shaft supports the moving sleeve."}
    result=verify({"components":[accepted,{"name":"motor","page":2,"evidence":accepted["evidence"]},{"name":"shaft","page":7,"evidence":accepted["evidence"]}]},pages)
    assert result["grounded_candidates"]==[accepted]
    assert [r["reason"] for r in result["rejected"]]==["name_not_in_quote","unknown_page"]
def test_fabricated_evidence_and_duplicate_rejected():
    pages=[{"page":1,"text":"A sleeve has an inner bore."}]
    a={"name":"sleeve","page":1,"evidence":"A sleeve has an inner bore."}
    r=verify({"components":[a,a,{"name":"sleeve","page":1,"evidence":"The sleeve is made of steel."}]},pages)
    assert len(r["grounded_candidates"])==1
    assert {x["reason"] for x in r["rejected"]}=={"duplicate_name","quote_not_in_supplied_text"}
def test_invalid_top_level():
    with pytest.raises(ValueError):verify({"components":[],"invented_geometry":True},[])
