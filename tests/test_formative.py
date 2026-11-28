import json
import pytest
from app.formative import validate_task,validate_feedback

SOURCE="Photosynthesis converts light energy into chemical energy. Chlorophyll absorbs light in green plants."
RAW={"question":"Explain how light energy is converted in plants.","criteria":[{"criterion":"Explains energy conversion","evidence":"Photosynthesis converts light energy into chemical energy."},{"criterion":"Identifies chlorophyll's role","evidence":"Chlorophyll absorbs light in green plants."}]}

def test_grounded_task():
    task=validate_task(json.dumps(RAW),SOURCE)
    assert [c["id"] for c in task["criteria"]]==[1,2]
    invalid={**RAW,"criteria":[{**RAW["criteria"][0],"evidence":"Invented quotation not in source."},RAW["criteria"][1]]}
    with pytest.raises(ValueError):validate_task(json.dumps(invalid),SOURCE)

def test_feedback_requires_each_criterion():
    task=validate_task(json.dumps(RAW),SOURCE)
    raw={"criteria":[{"id":1,"status":"supported","feedback":"The conversion is explained."},{"id":2,"status":"missing","feedback":"Discuss chlorophyll."}],"next_step":"Explain the role of chlorophyll."}
    assert validate_feedback(json.dumps(raw),task)["criteria"][1]["status"]=="missing"
    raw["criteria"][1]["id"]=1
    with pytest.raises(ValueError):validate_feedback(json.dumps(raw),task)
