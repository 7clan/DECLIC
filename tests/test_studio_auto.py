import asyncio,json
import pytest
from app.studio_auto import normalize_auto,generate

@pytest.mark.parametrize("lang",["en","fr","ar"])
@pytest.mark.parametrize("presentation,fields,expected",[
    ("2d",{"objects":[{"kind":"circle","x":150,"y":120,"r":25}]},"generated"),
    ("3d",{"objects3d":[{"kind":"sphere","radius":1}]},"generated3d"),
    ("custom3d",{"code":"scene.add(new THREE.Group());return p=>{};"},"custom3d"),
    ("text",{"objects":[]},"text"),
])
def test_each_engine_is_preserved(lang,presentation,fields,expected):
    narration={"en":"Observe the structure.","fr":"Observer la structure.","ar":"لاحظ البنية."}[lang]
    raw=json.dumps({"presentation":presentation,"steps":[{"title":"Structure","narration":narration,**fields}]},ensure_ascii=False)
    steps,checks,notes,visual=normalize_auto(raw,lang)
    assert visual==expected
    assert steps[0]["narration"]==narration

def test_shared_world_is_inferred_without_selector():
    steps,_,_,visual=normalize_auto(json.dumps({"world_code":"scene.add(new THREE.Group());","steps":[{"narration":"First"},{"narration":"Second"}]}),"en")
    assert visual=="custom3d" and all(s["shared_world3d"] for s in steps)

def test_disabled_code_never_reaches_client():
    steps,_,notes,visual=normalize_auto(json.dumps({"presentation":"custom3d","world_code":"untrusted()","steps":[{"narration":"Keep this explanation."}]}),"en",allow_code=False)
    assert visual=="text" and notes and all("code3d" not in s for s in steps)

def test_single_model_request_and_exact_source_context(monkeypatch):
    from app import providers
    calls=[]
    sources=[{"document_id":"abc","page":2,"excerpt":"A new physical process."}]
    async def route(prompt,validator,budget,**kwargs):
        calls.append(prompt)
        return validator(json.dumps({"presentation":"3d","steps":[{"narration":"Explanation","objects3d":[{"kind":"box","size":[1,2,3]}]}]})),"fixture","fixture-model"
    monkeypatch.setattr(providers,"route",route)
    result=asyncio.run(generate("Explain this new process","en",sources,[]))
    assert len(calls)==1 and "A new physical process." in calls[0]
    assert result["visual_mode"]=="generated3d" and result["sources"]==sources
