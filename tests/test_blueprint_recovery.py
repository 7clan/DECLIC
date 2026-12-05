import json,pytest
from app.blueprint_recovery import recover_blueprint
def instance():
    return {"systems":[{"id":"system","name":"System","function":"Support","parent_system_id":None}],"components":[{"id":"base","name":"Base","function":"Support","system_id":"system","source_basis":"Source figure","Justification":"A necessary part","profile":"A curved profile"}],"missing_if_omitted_critique":["Support is necessary"]}
def test_exact_aliases_preserve_content():
    d=instance();raw=json.dumps(d).replace('"profile":','profile:')
    p,n=recover_blueprint(raw)
    assert p.components[0].justification=="A necessary part"
    assert p.components[0].silhouette_profile=="A curved profile"
    assert len(n)==3
def test_schema_wrapper_extracts_data_only():
    p,n=recover_blueprint(json.dumps({"$defs":{},"additionalProperties":False,"properties":instance()}))
    assert p.components[0].id=="base"
    assert "extracted_instance_from_schema_properties" in n
def test_schema_and_conflicts_rejected():
    with pytest.raises(ValueError):recover_blueprint(json.dumps({"properties":{"systems":{"type":"array"}}}))
    d=instance();d["components"][0]["justification"]="conflict"
    with pytest.raises(ValueError):recover_blueprint(json.dumps(d))
def test_does_not_edit_scientific_values_or_bypass_validation():
    d=instance();d["components"][0]["source_basis"]='profile: untouched'
    p,_=recover_blueprint(json.dumps(d));assert p.components[0].source_basis=='profile: untouched'
    d["components"][0]["connects_to"]=["unknown"]
    with pytest.raises(ValueError):recover_blueprint(json.dumps(d))
def test_duplicate_fields_rejected():
    with pytest.raises(ValueError):recover_blueprint('{"systems":[],"systems":[]}')

def test_mixed_schema_metadata_keeps_scientific_records():
    from app.structural_scene3d import Blueprint
    d=instance()
    d["$defs"]=Blueprint.model_json_schema()["$defs"]
    d["additionalProperties"]=False
    p,n=recover_blueprint(json.dumps(d))
    assert p.components[0].id=="base" and p.components[0].source_basis=="Source figure"
    assert "removed_schema_metadata:$defs" in n
    d["components"][0]["connects_to"]=["undeclared_pipe"]
    with pytest.raises(ValueError):recover_blueprint(json.dumps(d))
    d["components"][0]["connects_to"]=[]
    d["$defs"]["Component"]={"unexpected_scientific_content":"Do not discard"}
    with pytest.raises(ValueError):recover_blueprint(json.dumps(d))

def test_unquoted_redundant_label_and_conflict():
    d=instance()
    d["components"][0]["label"]="Base"
    raw=json.dumps(d).replace('"label":','label:')
    p,n=recover_blueprint(raw)
    assert p.components[0].name=="Base"
    assert "removed_identical_display_label" in n
    d["components"][0]["label"]="Different"
    with pytest.raises(ValueError):recover_blueprint(json.dumps(d))
