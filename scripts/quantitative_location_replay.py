"""Replay the exact archived Run 53 attempt 2 source response and eligibility data."""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile
from app.behavioral_review import SourceProcess,QuantitativeTravelReview,merge_quantitative_travel
from app.structural_scene3d import Blueprint
from app.candidate_selection import motion_repair_eligibility

def replay(path):
    sha=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert sha=="d0e50e1b1f68ed8803ee35d44019067c6f5115f2444e251e226df4e6fa16d6af"
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        old=load("original-quantitative-source-audit.json")
        assert not old["accepted"] and len(old["rejected"])==1
        contract=SourceProcess.model_validate(load("original-source-process-covered.json"))
        plan=Blueprint.model_validate(load("original-reconciled-blueprint.json"))
        review=QuantitativeTravelReview.model_validate(load("original-quantitative-travel-review-raw.json"))
        result,audit=merge_quantitative_travel(contract,plan,review,[2,3])
        assert len(audit["accepted"])==1
        row=audit["accepted"][0]
        assert row["requirement"]["id"]=="crankshaft_full_cycle_rotation"
        assert row["requirement"]["minimum_rotation_rad"]==12.566
        assert row["source_location_reconciliation"]["match"]=="normalized_token_prefix"
        assert result.global_requirements[:len(contract.global_requirements)]==contract.global_requirements
        prior=load("motion-only-repair-audit.json")
        assert not prior["eligible"] and prior["eligibility_interfaces"]["gap_review_count"]==2
        eligibility=motion_repair_eligibility(prior["eligibility_coverage"],prior["eligibility_interfaces"],load("original/candidate-selection.json"),load("original/source-process-coverage.json"))
        assert eligibility["eligible"]
        pixels=load("original/video/results.json")["motion_checks"]
        assert not any(x["moving"] for x in pixels)
        return {"archive_sha256":sha,"quantitative_audit":audit,"motion_only_eligibility":eligibility,"archived_pixel_checks":pixels,"real_ai_calls":0,"note":"Replay confirms metadata repair and eligibility only. It cannot prove corrected motion or camera visibility."}
if __name__=="__main__":print(json.dumps(replay(sys.argv[1]),ensure_ascii=False,indent=2))
