"""Replay exact run 37 inputs; synthetic schema edits are explicitly test-only."""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile
from app.structural_scene3d import Blueprint,Graph,classify_spatial_assembly_groups,assembly_yield,promote_discoveries,assemble_payload
from app.behavioral_review import parse_source_items,apply_source_item_patch

def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert digest=="14b14491045285bfdd4ccc5de7c2306156d12d7ae69f5226fa6681d53259c26a"
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        plan=Blueprint.model_validate(load("blueprint.json"));graph=Graph.model_validate(load("construction.json"))
        before=assembly_yield(plan,graph)
        normalized,classification=classify_spatial_assembly_groups(plan,graph)
        reconciled=promote_discoveries(plan,normalized,normalized.discovered_components)
        after=assembly_yield(reconciled,normalized)
        assert before["undeclared_ids"]==["heart_enclosure"] and not after["undeclared_ids"]
        assert before["physical_geometry_specified"]==after["physical_geometry_specified"]==5
        assert assemble_payload(reconciled,normalized)["world_code"]
        raw=load("source-process-raw.json")
        _,items=parse_source_items(raw)
        assert items["valid_stage_count"]==6 and len(items["pending"])==6
        # Schema-only fixtures: remove incompatible fields; do not claim that
        # the archived visibility checks faithfully represent mechanical action.
        edits=[]
        for slot in items["pending"]:
            assert slot["kind"]=="requirement"
            r=dict(slot["raw"]);r.pop("event_effect",None);r.pop("event_observation",None)
            edits.append({"repair_key":slot["repair_key"],"requirement":r})
        _,contract,merged=apply_source_item_patch(raw,{"requirement_edits":edits})
        assert merged["after"]["complete"] and len(merged["accepted"])==6
        assert items["valid_stage_headers"]==merged["after"]["valid_stage_headers"]
        return {"source_run":46572375374,"archive_sha256":digest,"assembly_before":before,"assembly_after":after,
                "classification":classification,"source_items":merged,
                "note":"Exact archived inputs. Requirement patch responses are synthetic schema-only test fixtures; original visibility semantics remain scientifically insufficient. No new AI generation, physics execution or recordings."}
if __name__=="__main__":print(json.dumps(replay(sys.argv[1]),ensure_ascii=False,indent=2))
