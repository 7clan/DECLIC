import asyncio,json
import pytest
from app import ai_declic_field_workspace as w
from app.custom_scene3d import generate

PARAMS=["0.08","0.0015","1000","0.1","0.25","3","1","1.2","1"]
def selection(solver="slender_lubrication",values=None):
    return json.dumps({"solver":solver,"reason":"Controlled explicit test input","values":PARAMS if values is None else values})

def test_strict_selection_and_explicit_decline():
    for raw in (selection(values=PARAMS[:-1]),selection(values=[.08]+PARAMS[1:]),selection(values=["1/2"]+PARAMS[1:]),selection("unsupported",PARAMS)):
        with pytest.raises(ValueError):w.parse_selection(raw)
    assert w.execute_selection(w.parse_selection(selection("not_applicable",[])))["fields"]==[]

def test_real_fields_and_metadata():
    result=w.execute_selection(w.parse_selection(selection()))
    assert result["status"]=="computed"
    assert result["parameters"]["length"]==.08
    assert result["metrics"]["frames"]==181
    assert result["metrics"]["tracer_mass_balance_error_m3"]<1e-13
    assert {f["id"] for f in result["fields"]}=={"radius","tracer","velocity"}
    for f in result["fields"]:
        assert len(f["values"])==len(f["times"])*len(f["coordinates"])
    assert "fields" not in w.receipt(result)

def test_actual_lesson_pipeline_mocked_provider(monkeypatch):
    # Test wiring with deterministic provider responses; not live AI evidence.
    from app import providers
    calls=[]
    builder="const v=api.sampleField('radius',0,.04);return p=>{};"
    async def route(prompt,validator,budget,**kwargs):
        calls.append(prompt)
        raw=selection() if len(calls)==1 else json.dumps({"world_code":builder,"steps":[{"narration":"Reduced-order model."}]})
        return validator(raw),"gemini","mock"
    monkeypatch.setenv("DECLIC_AI_FIELD_LIBRARY","1")
    monkeypatch.delenv("DECLIC_SCIENTIFIC_LIBRARY",raising=False)
    monkeypatch.setattr(providers,"route",route)
    out=asyncio.run(generate("Explicit controlled input","en",[],[]))
    assert out["field_workspace"]["status"]=="computed"
    assert out["steps"][0]["field3d"] and out["steps"][0]["code3d"]==builder
    assert len(out["sampled_fields3d"])==3 and len(calls)==2
    assert "COMPUTED NUMERICAL FIELD DATA" in calls[1]
    assert len(calls[1])<30000

def test_opt_in_disabled_keeps_original_path(monkeypatch):
    from app import providers
    calls=[]
    async def route(prompt,validator,budget,**kwargs):
        calls.append(prompt)
        return validator(json.dumps({"world_code":"return p=>{};","steps":[{"narration":"Original path."}]})),"gemini","mock"
    monkeypatch.delenv("DECLIC_AI_FIELD_LIBRARY",raising=False)
    monkeypatch.delenv("DECLIC_SCIENTIFIC_LIBRARY",raising=False)
    monkeypatch.setattr(providers,"route",route)
    out=asyncio.run(generate("Explain a source","en",[],[]))
    assert len(calls)==1 and "sampled_fields3d" not in out
