import copy
import json
import pytest
from pydantic import ValidationError
from app.behavior_patch import BehaviorPatchProposal,apply_patch,schema_scope,physical_scope,normalize_telemetry,digest
from app.spatial_interfaces import BehaviorProposal

def model():
    return {"state_variables":[{"id":"angle","unit":"rad","domain":[0,6.28],"rate_per_second":6.28,"cyclic":True}],
            "constraints":[{"id":"rotation","type":"driven_rotation","target_component_id":"driver","params":{"state_var_id":"angle","axis":[0,0,1]}},
            {"id":"link","type":"two_anchor_connection","target_component_id":"rod","params":{"anchor_a_id":"a","anchor_b_id":"b","local_endpoint_a":[0,.2,0],"local_endpoint_b":[0,-.2,0],"stretch_mode":"rigid"}}],
            "events":[{"id":"gate","effect":"visibility_toggle","target_component_id":"gatepart","effect_params":{"active":True,"inactive":False}}],
            "telemetry_targets":[{"metric":"angular_displacement","source_id":"angle","expected_behavior":"Rotation"}]}
def errors(raw):
    with pytest.raises(ValidationError) as exc:BehaviorProposal.model_validate(raw)
    return exc.value.errors(include_url=False,include_context=False,include_input=False)

def test_schema_patch_preserves_unrelated_items_even_with_collateral_request():
    raw=model();before=copy.deepcopy(raw)
    gate=copy.deepcopy(raw["events"][0]);gate["predicate"]={"inputs":["angle"],"expression":"angle > 0"}
    link=copy.deepcopy(raw["constraints"][1]);link["params"]["local_endpoint_a"]=[0,.1,0]
    p=BehaviorPatchProposal.model_validate({"upsert_events":[gate],"upsert_constraints":[link]})
    merged,audit=apply_patch(raw,p,schema_scope(raw,errors(raw)))
    BehaviorProposal.model_validate(merged)
    assert raw==before and merged["constraints"]==raw["constraints"]
    assert audit["rejected"][0]["id"]=="link"
    assert any(x["id"]=="link" and x["sha256"]==digest(raw["constraints"][1]) for x in audit["preserved"])

def test_telemetry_normalization_unique_and_ambiguous():
    raw=model();merged,audit=normalize_telemetry(raw,["driver","rod"])
    assert merged["telemetry_targets"][0]["source_id"]=="rotation"
    assert raw["telemetry_targets"][0]["source_id"]=="angle"
    assert audit[0]["status"]=="normalized_unique_rotation_driver"
    raw["constraints"].append(dict(raw["constraints"][0],id="rotation2"))
    merged,audit=normalize_telemetry(raw,["driver","rod"])
    assert merged==raw and audit[0]["candidate_ids"]==["rotation","rotation2"]

def test_physical_scope_permits_implicated_link_but_not_unrelated_rotation():
    raw=model();p=BehaviorPatchProposal.model_validate({"upsert_constraints":raw["constraints"]})
    scope=physical_scope(raw,{},{"diagnostics":[{"constraint_id":"link"}]},{},{})
    merged,audit=apply_patch(raw,p,scope)
    assert audit["rejected"][0]["id"]=="rotation"
    assert audit["edits"][0]["id"]=="link"

def test_explicit_interface_requests_preserve_prior_requests():
    raw=model();raw["proposed_spatial_interfaces"]={"new_anchors":[{"id":"a","component_id":"driver","local_point":[1,0,0]}]}
    scope=physical_scope(raw,{}, {},{}, {})
    patch=BehaviorPatchProposal.model_validate({"proposed_spatial_interfaces":{"new_anchors":[{"id":"b","component_id":"rod","local_point":[0,0,0]}]}})
    merged,audit=apply_patch(raw,patch,scope)
    assert merged["proposed_spatial_interfaces"]["new_anchors"][0]==raw["proposed_spatial_interfaces"]["new_anchors"][0]
    assert len(merged["proposed_spatial_interfaces"]["new_anchors"])==2

def test_schema_patch_rejects_unrelated_interface_requests():
    raw=model();scope=schema_scope(raw,errors(raw))
    p=BehaviorPatchProposal.model_validate({"proposed_spatial_interfaces":{"new_anchors":[{"id":"a","component_id":"driver","local_point":[1,0,0]}]}})
    merged,audit=apply_patch(raw,p,scope)
    assert "proposed_spatial_interfaces" not in merged and audit["rejected"]
