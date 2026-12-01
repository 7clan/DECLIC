"""Replay run #28's exact archived patch, not a reconstructed fixture."""
import argparse,hashlib,json
from pathlib import Path
from zipfile import ZipFile
from pydantic import ValidationError
from app.behavior_patch import BehaviorPatchProposal,parse_lenient_patch,apply_patch,schema_scope,retry_scope,digest
from app.spatial_interfaces import BehaviorProposal

EXPECTED="e7a2af685521c89399869071121c7dce6d3b85577f409ad70a3e5cb3b73e0255"

def errors(raw):
    try:BehaviorProposal.model_validate(raw)
    except ValidationError as exc:return exc.errors(include_url=False,include_context=False,include_input=False)
    return []

def replay(path):
    archive_digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if archive_digest!=EXPECTED:raise ValueError("Archive digest mismatch")
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        raw=load("original-physics-planner-raw.json")
        historical=load("original-schema-patch-1-raw.json")
        frames=load("original-rest-frames.json")
    initial_errors=errors(raw)
    try:BehaviorPatchProposal.model_validate(historical)
    except ValidationError as exc:batch_errors=exc.errors(include_url=False,include_context=False,include_input=False)
    else:raise AssertionError("Expected historical batch failure")
    scope=schema_scope(raw,initial_errors)
    patch,invalid=parse_lenient_patch(historical,frames)
    merged,audit=apply_patch(raw,patch,scope)
    audit["validation_rejected"]=invalid
    remaining=errors(merged)
    narrow=retry_scope(scope,invalid)
    assert len(initial_errors)==3 and len(batch_errors)==1
    assert len(invalid)==1 and invalid[0]["id"]=="rod_connection"
    assert len(audit["edits"])==2 and {e["id"] for e in audit["edits"]}=={"intake_event","spark_event"}
    assert len(remaining)==1 and remaining[0]["loc"][0]=="constraints"
    assert merged["constraints"]==raw["constraints"] and merged["state_variables"]==raw["state_variables"]
    assert narrow["retry_items"]==[["constraints","rod_connection"]]
    # A counterfactual deterministic retry demonstrates scope only. Endpoints
    # are a test proposal using the observed AABB, NOT a scientific repair.
    candidate=json.loads(json.dumps(raw["constraints"][2]))
    candidate["params"].update(local_endpoint_a=[0,-.5,0],local_endpoint_b=[0,.5,0])
    retry_patch,rejected=parse_lenient_patch({"upsert_constraints":[candidate],"upsert_events":historical["upsert_events"]},frames)
    after,retry_audit=apply_patch(merged,retry_patch,narrow)
    assert not rejected and not errors(after) and after["events"]==merged["events"]
    assert len(retry_audit["rejected"])==2
    return {"source_run":46557080241,"archive_sha256":archive_digest,"initial_errors":initial_errors,"batch_validation_errors":batch_errors,
            "patch_audit":audit,"remaining_schema_errors":remaining,"retry_scope":narrow,
            "preserved_state_hash":digest(raw["state_variables"]),"declared_rotation_domain":merged["state_variables"][0]["domain"],
            "test_only_retry":{"patch_audit":retry_audit,"remaining_schema_errors":errors(after),"events_unchanged":after["events"]==merged["events"]},
            "note":"Exact historical input replay; second patch is a synthetic scope test, not AI output or a verified physical joint. No renderer, telemetry, or video."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive",type=Path)
    print(json.dumps(replay(p.parse_args().archive),ensure_ascii=False,indent=2))
