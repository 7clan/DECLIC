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


def test_optional_ai_concept_does_not_gate_generation():
    import json
    from app.course_ai import validate_selected
    sources=[{"id":"1","text":"Photosynthesis converts light energy into chemical energy.","row":{"document_id":"doc","title":"Biology","page":0}}]
    q={"prompt":"Which process converts light into chemical energy?","options":["Photosynthesis","Diffusion","Osmosis","Meiosis"],"answer":"Photosynthesis","source":"1"}
    for concept in (None,42,"Plant metabolism"):
        result=validate_selected(json.dumps({"questions":[{**q,"concept":concept}]}),sources,1)
        assert len(result)==1
        assert result[0].get("concept")==("Plant metabolism" if isinstance(concept,str) else None)

def test_concept_model_uses_observations_and_excludes_retries(monkeypatch):
    import json
    from datetime import date
    from app import learning
    qs=[{"id":"a","document_id":"d","page":0,"concept":"Cell biology"},{"id":"b","document_id":"d","page":2,"concept":"cell biology"},{"id":"r","document_id":"d","page":1,"concept":"Cell biology","retry":True}]
    def rows(sql,args):
        if "FROM documents" in sql:return [{"id":"d","title":"Biology"}]
        return [{"questions":json.dumps(qs),"results":json.dumps({"results":[{"id":"a","correct":True},{"id":"b","correct":True},{"id":"r","correct":False}]}),"created_at":"2026-11-01T10:00:00+00:00"}]
    monkeypatch.setattr(learning,"all_rows",rows)
    recent=learning.concept_review("u",date(2026,11,1))[0]
    later=learning.concept_review("u",date(2026,11,28))[0]
    assert recent["total"]==2 and recent["pages"]==[0,2]
    assert later["retrieval_estimate"]<recent["retrieval_estimate"] and later["due"]
