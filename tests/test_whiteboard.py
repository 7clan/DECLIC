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


def test_compact_normalizes_presentation_only_and_fits_large_circle():
    from app.whiteboard import validate_compact
    d={"s":[{"h":"Motion","e":"—","n":"Observe the motion.","o":[{"k":"circle","p":[300,165,145],"t":1,"f":1.02,"w":0,"d":5},{"k":"text","p":[300,165],"v":"100 metres"},{"k":"arrow","p":[40,40,200,40],"m":"move","a":[220,120]}]} for _ in range(2)]}
    result=validate_compact(json.dumps(d))[0]["objects"]
    assert result[0]["r"]==pytest.approx(120)
    assert result[0]["at"]==.9 and result[0]["fill"]==1
    assert result[1]["text"]=="100 metres"
    assert result[2]["dx"]<=200 and result[2]["dy"]<=100

def test_compact_rejects_nonfinite_geometry_and_gross_style():
    from app.whiteboard import validate_compact
    d={"s":[{"h":"Motion","e":"—","n":"Observe the motion.","o":[{"k":"circle","p":[300,165,30],"t":2}]} for _ in range(2)]}
    with pytest.raises(ValueError):validate_compact(json.dumps(d))
    d["s"][0]["o"][0]["t"]=0
    d["s"][0]["o"][0]["p"][0]=float("nan")
    with pytest.raises(ValueError):validate_compact(json.dumps(d))
