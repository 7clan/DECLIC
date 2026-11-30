import json
from app.experiments import validate_plan,evaluate

def test_recorded_course_lab_drag_coordinate_direction_and_derived_labels():
    plan=validate_plan(json.dumps({
        "title":"Load position","variables":[{"id":"P","label":"Load","unit":"kN","min":1,"max":20,"step":1,"value":12},{"id":"a","label":"Position from left","unit":"m","min":0,"max":8,"step":.1,"value":4}],
        "outputs":[{"id":"RA","label":"Left reaction","unit":"kN","expr":["/",["*","$P",["-",8,"$a"]],8]}],
        "objects":[{"kind":"circle","x":["+",50,["*",["/",["-",8,"$a"],8],500]],"y":200,"r":12,"drag":{"variable":"a","axis":"x","from":50,"to":550}},
        {"kind":"arrow","x1":50,"y1":200,"x2":50,"y2":["-",200,["*",15,"$RA"]]},
        {"kind":"triangle","points":[[50,200],[30,230],[70,230]]},
        {"kind":"text","x":50,"y":120,"text":"R=${/ $P 2} kN"},
        {"kind":"text","x":["+",50,["*",["/",["-",8,"$a"],8],500]],"y":170,"text":"Load position"}]
    }))
    x=plan["objects"][0]["x"]
    assert evaluate(x,{"P":12,"a":0})==50
    assert evaluate(x,{"P":12,"a":8})==550
    assert plan["objects"][1]["kind"]=="arrow"
    assert evaluate(plan["objects"][1]["y2"],{"RA":6})==110
    assert plan["objects"][2]["kind"]=="polygon"
    assert evaluate(plan["objects"][3]["text_parts"][1]["expr"],{"P":12})==6
    assert evaluate(plan["objects"][4]["x"],{"P":12,"a":0})==50
    assert evaluate(plan["objects"][4]["x"],{"P":12,"a":8})==550
