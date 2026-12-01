"""Run 41 source illustration and interface regression, exact archived inputs."""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile
from app.behavioral_review import SourceProcess,semantic_mechanism_checks,parse_source_items
from app.structural_scene3d import Blueprint,preserve_refinement_interfaces
from app.candidate_selection import candidate_score,select_candidate

def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert digest=="f15915f5ea55b28455d1bd5ac3e8d531580b73c200f200a58550bb4263ef04c8"
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        contract=SourceProcess.model_validate(load("source-process-selected.json"))
        _,source_items=parse_source_items(load("source-process-selected.json"),physical_contract=True)
        assert any(r["original_id"]=="myocardium_contraction_1" for r in source_items["pending"])
        before=Blueprint.model_validate(load("blueprint.json"))
        proposed=Blueprint.model_validate(load("visual-critique-reconciled-provenance.json")["revised_blueprint"])
        guarded,guard=preserve_refinement_interfaces(before,proposed)
        assert guard["original_interface_count"]>guard["proposed_interface_count"]
        assert guard["retained_interface_count"]>=guard["original_interface_count"]
        variants={}
        for variant in ("original","refined"):
            historic=load(variant+"/candidate-selection.json")
            rows=[]
            for item in historic["candidates"]:
                name=item["stage"]
                coverage=load(name+"-source-process-coverage.json")
                # Re-score the actual archived measured semantic findings, not
                # a fabricated improved behavior. Existing score fields retained.
                gaps=len({(r.get("stage_id"),r.get("requirement_id"),r.get("target_component_id")) for r in coverage.get("semantic_mechanism_checks",[]) if any(d in r.get("diagnostics",[]) for d in ("missing_required_behavior_primitive","unimplemented_source_mechanism","mechanism_motion_unmeasured"))})
                new=dict(item["score"])
                key=list(new["rank_key"]);key.insert(4,gaps)
                new.update(rank_key=key,semantic_mechanism_gaps=gaps)
                rows.append({"stage":name,"score":new})
            variants[variant]={"historical_selected":historic["selected_stage"],"new_selected":select_candidate(rows),"candidates":rows}
        return {"source_run":46621016074,"archive_sha256":digest,"source_item_audit":source_items,"interface_preservation":guard,"rescored_archived_candidates":variants,
                "note":"No new AI, rendering or scientific certification. Source items are flagged for source-grounded repair; no synthetic claim of correct contraction or new motion."}
if __name__=="__main__":print(json.dumps(replay(sys.argv[1]),ensure_ascii=False,indent=2))
