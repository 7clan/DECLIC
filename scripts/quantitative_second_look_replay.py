"""Replay exact Run 57 attempts 2 and 3, no new AI.
Second-look scope is a request to reread evidence, not a recovered value.
"""
import hashlib,json,math,sys
from pathlib import Path
from zipfile import ZipFile
from app.structural_scene3d import Blueprint
from app.behavioral_review import (SourceProcess,QuantitativeTravelReview,merge_quantitative_travel,cross_stage_sum_consistency,
    add_sequential_rotation_floors,quantitative_second_look_scope)

def replay(path,attempt):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    expected={2:"c03c2addf2d8bd297ede70acbdfee00c64caa4b312d9badd37387c0dc8fda2f7",3:"173c63c2d65b08f2cd4e9126c3dc90c07318f1f2f57af734261ab43334c82c33"}
    assert digest==expected[attempt]
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        original=SourceProcess.model_validate(load("original-source-process-covered.json"))
        plan=Blueprint.model_validate(load("original-reconciled-blueprint.json"))
        review=QuantitativeTravelReview.model_validate(load("original-quantitative-travel-review.json"))
        merged,audit=merge_quantitative_travel(original,plan,review,[2,3])
        archived=SourceProcess.model_validate(load("original-source-process-quantitative.json"))
        assert merged==archived
        scope=quantitative_second_look_scope(merged,[2,3],audit)
        result,floors=add_sequential_rotation_floors(merged,[2,3])
        if attempt==2:
            row=next(r for r in cross_stage_sum_consistency(merged,[2,3]) if r["component_id"]=="crankshaft")
            assert row["status"]=="insufficient_global_lower_bound"
            assert math.isclose(row["global_minimum_rad"],2*math.pi,abs_tol=1e-5)
            assert math.isclose(row["stage_minimum_sum_rad"],4*math.pi,abs_tol=1e-5)
            assert len(row["contributions"])==4
            assert any(r["component_id"]=="crankshaft" and r["stage_id"] is None and r["stage_sum_evidence"] for r in scope["rotation_slots"])
            assert len(floors["added"])==1
            assert math.isclose(result.global_requirements[-1].minimum_rotation_rad,4*math.pi,abs_tol=1e-5)
            assert result.stages==merged.stages and result.global_requirements[:-1]==merged.global_requirements
        else:
            slots=[r for r in scope["rotation_slots"] if r["component_id"]=="crankshaft"]
            assert len(slots)==5 and slots[0]["prior_unquantified"]["status"]=="not_quantifiable"
            assert not floors["added"] and merged==result
        return {"attempt":attempt,"archive_sha256":digest,"scope":scope,"floor_reconciliation":floors,"real_ai_calls":0,
                "note":"Archived stage arithmetic is a derived lower bound; an unresolved source classification requires live source rereview, not fabricated numbers."}

if __name__=="__main__":print(json.dumps([replay(sys.argv[1],2),replay(sys.argv[2],3)],ensure_ascii=False,indent=2))
