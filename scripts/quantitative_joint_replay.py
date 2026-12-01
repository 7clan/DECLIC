"""Exact Run 55 attempt 2 scope and rigid-endpoint diagnosis replay. No AI."""
import hashlib,json,math,sys
from pathlib import Path
from zipfile import ZipFile
from app.behavioral_review import SourceProcess,QuantitativeTravelReview,merge_quantitative_travel
from app.structural_scene3d import Blueprint
from app.behavior_patch import physical_scope,motion_only_scope

def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert digest=="e468cadbda797c2a0af348a5dff5fdcee3013f37b419bbd53416cc21cf0ba77c"
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        original=SourceProcess.model_validate(load("original-source-process-covered.json"))
        plan=Blueprint.model_validate(load("original-reconciled-blueprint.json"))
        review=QuantitativeTravelReview.model_validate(load("original-quantitative-travel-review-raw.json"))
        corrected,audit=merge_quantitative_travel(original,plan,review,[2,3])
        assert corrected.global_requirements==original.global_requirements
        assert not audit["accepted"] and len(audit["rejected"])==1
        bad=audit["rejected"][0]["finding"]["angular_derivation_audit"]
        assert bad["status"]=="contradicted"
        assert math.isclose(bad["selected_expressions"][0]["radians"],4*math.pi)
        # Hypothetical corrected row, not a fresh AI extraction.
        finding=review.findings[0]
        fixture=finding.model_copy(update={"derivation":"Full cycle cumulative travel: 720 degrees (4 pi radians).","requirement":finding.requirement.model_copy(update={"minimum_rotation_rad":4*math.pi,"id":"verified_total_fixture"})})
        repaired,delta=merge_quantitative_travel(corrected,plan,QuantitativeTravelReview(findings=[fixture]),[2,3])
        assert len(delta["accepted"])==1 and math.isclose(repaired.global_requirements[-1].minimum_rotation_rad,4*math.pi)
        data=load("original-physics-final.json")
        stage=load("original/candidate-selection.json")["selected_stage"]
        raw=load(stage+"-merged-raw.json")
        d=load(stage+"-diagnostics.json")
        endpoint=load("original/endpoint-consistency.json")
        assert not d["dependency_inference"]["ownership_inversions"]
        scope=physical_scope(raw,d,endpoint,load("original/causal-propagation.json"),{},resolved_data=data)
        row=next(r for r in scope["rigid_joint_repair_guidance"] if r["constraint_id"]=="rod_connection")
        assert set(row["component_ids"])=={"connecting_rod","piston","crankshaft"}
        assert set(row["affected_constraint_ids"])=={"rod_connection","piston_motion","crank_rotation"}
        assert math.isclose(row["sampled_residuals"]["joint_separation_b"]["peak_relative"],.625)
        assert math.isclose(row["rest_connection"]["world_endpoint_span"],.75)
        assert motion_only_scope(raw,scope,{})["interfaces"] is False
        return {"archive_sha256":digest,"rejected_scope":audit,"corrected_fixture":delta,"joint_scope":row,"real_ai_calls":0,"note":"Replays actual malformed scope and measured residual; hypothetical corrected finding only. Does not demonstrate restored joint alignment or live motion."}

if __name__=="__main__":print(json.dumps(replay(sys.argv[1]),ensure_ascii=False,indent=2))
