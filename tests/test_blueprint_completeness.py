import pytest
from app.structural_scene3d import Blueprint
from app.blueprint_completeness import apply_review
def original():
    return Blueprint.model_validate({"systems":[{"id":"s","name":"System","function":"Assembly","parent_system_id":None}],"components":[{"id":"base","name":"Base","function":"Support","system_id":"s","source_basis":"Source"}],"missing_if_omitted_critique":["Support required"]})
def addition():
    return {"component":{"id":"member","name":"Member","function":"Moves","system_id":"s","source_basis":"Source","connects_to":["base"]},"source_page":1,"source_evidence":"Separate member in diagram"}
def test_preserve_original_and_validate_addition():
    before=original();after,receipt=apply_review(before,{"additions":[addition()]},{1})
    assert before.components[0]==after.components[0] and len(before.components)==1
    assert len(after.components)==2 and receipt[0]["id"]=="member"
def test_reject_overwrite_bad_page_and_unknown_relationship():
    for key,value in [("id","base"),("connects_to",["unknown"]),("system_id","unknown")]:
        a=addition();a["component"][key]=value
        with pytest.raises(ValueError):apply_review(original(),{"additions":[a]},{1})
    a=addition();a["source_page"]=9
    with pytest.raises(ValueError):apply_review(original(),{"additions":[a]},{1})
def test_empty_review_unchanged():
    before=original();after,receipt=apply_review(before,{"additions":[]},{1})
    assert before==after and receipt==[]
