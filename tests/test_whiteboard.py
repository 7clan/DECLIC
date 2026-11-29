import json
import pytest
from app.whiteboard import validate_board

def board():
    return {"steps":[{"title":"A","formula":"—","narration":"Observe this example.","objects":[{"kind":"arrow","x":30,"y":30,"x2":200,"y2":90,"motion":"move","dx":20,"dy":0,"at":0.2},{"kind":"text","x":300,"y":100,"text":"A","size":20}]} for _ in range(2)]}

def test_generated_board_valid():
    result=validate_board(json.dumps(board()))
    assert result[0]["scene"]=="generated"
    assert result[0]["objects"][0]["dx"]==20

@pytest.mark.parametrize("patch",[{"kind":"script"},{"x":1000},{"at":1.5},{"color":"url(evil)"},{"dx":999},{"y":float("nan")}])
def test_reject_unsafe_commands(patch):
    data=board()
    data["steps"][0]["objects"][0].update(patch)
    with pytest.raises(ValueError):
        validate_board(json.dumps(data))

def test_ignores_untrusted_fields():
    data=board()
    data["steps"][0]["objects"][0]["onclick"]="alert(1)"
    assert "onclick" not in validate_board(json.dumps(data))[0]["objects"][0]


def test_compact_format_expands_safe_geometry():
    from app.whiteboard import validate_compact
    d={"s":[{"h":"Triangle","e":"a²+b²=c²","n":"Observe the triangle.","o":[{"k":"polygon","p":[[40,40],[40,120],[100,120]],"c":"blue","m":"grow","f":0.2},{"k":"text","p":[90,150,18],"v":"c"}]} for _ in range(2)]}
    steps=validate_compact(json.dumps(d))
    assert steps[0]["objects"][0]["points"]==[[40,40],[40,120],[100,120]]
    d["s"][0]["o"][0]["k"]="script"
    with pytest.raises(ValueError): validate_compact(json.dumps(d))


def test_square_on_segment_constructs_exact_right_angles():
    from app.whiteboard import validate_compact
    d={"s":[{"h":"Square","e":"s²","n":"A square on a segment.","o":[{"k":"square_on_segment","p":[100,100,160,180,-1],"c":"purple","m":"grow"}]} for _ in range(2)]}
    pts=validate_compact(json.dumps(d))[0]["objects"][0]["points"]
    assert pts==[[100,100],[160,180],[240,120],[180,40]]
    edges=[(pts[(i+1)%4][0]-pts[i][0],pts[(i+1)%4][1]-pts[i][1]) for i in range(4)]
    assert all(x*x+y*y==10000 for x,y in edges)
    assert edges[0][0]*edges[1][0]+edges[0][1]*edges[1][1]==0

def test_hosted_board_accepts_partial_and_invalid_arithmetic():
    from app.whiteboard import normalize_hosted_board
    d={"s":[{"h":"Flexible","e":"2+2=5","n":"Here is the model's explanation.","o":[{"k":"circle","p":["900",120,100],"c":"custom","t":2},{"k":"script","p":[1]},{"k":"text","p":[300,60],"v":"Label"}]}]}
    steps,checks,notices,visual=normalize_hosted_board(json.dumps(d))
    assert visual=="generated" and len(steps)==1
    assert len(steps[0]["objects"])==2 and steps[0]["formula"]=="2+2=5"
    assert checks==[] and notices
    assert 0<=steps[0]["objects"][0]["at"]<=.9
    assert all(o["kind"]!="script" for o in steps[0]["objects"])

def test_hosted_text_response_not_mislabeled_as_visual():
    from app.whiteboard import normalize_hosted_board
    steps,checks,notices,visual=normalize_hosted_board("Gravity attracts masses toward one another. "*30)
    assert visual=="text" and not checks and notices
    assert all(0<len(s["narration"])<=450 for s in steps)
    assert "".join(s["narration"].replace(" ","") for s in steps)=="Gravity attracts masses toward one another. ".replace(" ","")*30

def test_hosted_truncated_response_recovers_complete_scene():
    from app.whiteboard import normalize_hosted_board
    raw='{"s":[{"h":"A","n":"Observe this.","o":[{"k":"circle","p":[100,100,20]}]},{"h":"B"'
    steps,_,notices,visual=normalize_hosted_board(raw)
    assert len(steps)==1 and visual=="generated" and notices

@pytest.mark.parametrize("provider",["groq","cloudflare","gemini","openrouter"])
def test_hosted_generation_never_rejects_wrong_arithmetic(monkeypatch,provider):
    import asyncio
    from app import providers
    from app.whiteboard import generate
    async def route(prompt,validator,budget=3000,**kwargs):
        raw=json.dumps({"steps":[{"title":"Demo","narration":"The model says four plus four is nine.","formula":"4+4=9","objects":[{"kind":"circle","x":300,"y":150,"r":20}]}]})
        return validator(raw),provider,"test-model"
    monkeypatch.setattr(providers,"route",route)
    with providers.use_mode("cloud",True):
        result=asyncio.run(generate("Explain arithmetic","en",[],[]))
    assert result["mode"]=="live_ai" and result["provider"]==provider
    assert not result["numerical_checks"] and "verify" in result["notice"]
