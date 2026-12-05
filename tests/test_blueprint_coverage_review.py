import json,pytest
from app.structural_scene3d import Blueprint
from scripts.blueprint_coverage_review import apply_review
def base():
    return Blueprint.model_validate({"systems":[{"id":"s","name":"System","function":"Example","parent_system_id":None}],"components":[{"id":"a","name":"Body","function":"Fixed body","system_id":"s","source_basis":"diagram","connects_to":[]}],"missing_if_omitted_critique":["Body required"],"assumptions":[]})
def test_additive_review_keeps_original_fields():
    initial=base()
    extra={"id":"b","name":"Moving part","function":"moves","system_id":"s","source_basis":"source diagram","justification":"shown separately","connects_to":["a"]}
    p={"add_components":[extra],"add_connections":[{"from_id":"a","to_id":"b","evidence":"shared joint in diagram"}],"review_notes":["second body"]}
    result,r=apply_review(initial,json.dumps(p))
    assert r["added_ids"]==["b"] and result.components[0].connects_to==["b"]
    assert initial.components[0].connects_to==[]
    assert result.components[0].function==initial.components[0].function
def test_review_empty_is_identity():
    initial=base()
    result,r=apply_review(initial,json.dumps({"add_components":[],"add_connections":[],"review_notes":[]}))
    assert result==initial and not r["added_ids"]
def test_review_cannot_replace_existing():
    initial=base()
    with pytest.raises(ValueError):apply_review(initial,json.dumps({"add_components":[initial.components[0].model_dump(mode="json")],"add_connections":[],"review_notes":[]}))
