import json
import pytest
from app.experiments import evaluate,validate_plan

def sample():
    return {"title":"Test","assumptions":"Constant speed.","variables":[{"id":"v","label":"Speed","unit":"m/s","min":1,"max":20,"step":1,"value":5}],"outputs":[{"label":"Time","unit":"s","expr":["/",100,"$v"]}],"objects":[{"kind":"circle","x":["*",10,"$v"],"y":80,"r":10,"color":"blue"}]}

def test_valid_plan_and_local_calculation():
    p=validate_plan(json.dumps(sample()))
    assert evaluate(p["outputs"][0]["expr"],{"v":5})==20
    assert evaluate(p["objects"][0]["x"],{"v":10})==100

@pytest.mark.parametrize("expr",[["/",1,0],["pow",2,999],["eval","code"],"$missing",["sqrt",-1],["+",1]])
def test_reject_unsafe_expressions(expr):
    p=sample()
    p["outputs"][0]["expr"]=expr
    with pytest.raises(ValueError):
        validate_plan(json.dumps(p))

def test_reject_executable_shape():
    p=sample()
    p["objects"][0]["kind"]="script"
    with pytest.raises(ValueError):
        validate_plan(json.dumps(p))

def test_strip_untrusted_extra_fields():
    p=sample()
    p["objects"][0]["onclick"]="alert(1)"
    assert "onclick" not in validate_plan(json.dumps(p))["objects"][0]
