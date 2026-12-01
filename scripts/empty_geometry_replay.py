"""Replay exact archived run 31 construction and direction failure.
Synthetic geometry is for merge mechanics only, never a physical solution.
"""
import argparse,hashlib,json
from pathlib import Path
from zipfile import ZipFile
from app.structural_scene3d import Blueprint,Graph,EmptyGeometryPatch,assembly_yield,merge_empty_geometry,assemble_payload
from app.behavioral_review import SourceProcess,audit_source_contract
EXPECTED="a2993801ad2a21281daee0bb6be055cad498733ddfbfceb4773ab8f173163fb0"

def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if digest!=EXPECTED:raise ValueError("Archive digest mismatch")
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        plan=Blueprint.model_validate(load("original-reconciled-blueprint.json"))
        graph=Graph.model_validate(load("original/original-construction.json"))
        contract=SourceProcess.model_validate(load("source-process-selected.json"))
    before=assembly_yield(plan,graph)
    assert before["empty_physical_component_ids"]==["combustion_chamber"] and before["physical_geometry_specified"]==7
    # Synthetic marker is only a regression fixture, not source-grounded chamber geometry.
    patch=EmptyGeometryPatch.model_validate({"geometry_fills":[{"component_id":"combustion_chamber","shapes":[{"kind":"sphere","radius":.1,"opacity":.2}],"justification":"TEST ONLY: geometry fill mechanics, not physical model"}]})
    new,audit=merge_empty_geometry(plan,graph,patch)
    after=assembly_yield(plan,new)
    assert after["physical_geometry_specified"]==8 and len(audit["preserved"])==7 and len(audit["locked_fields_preserved"])==1
    assert assemble_payload(plan,new)["world_code"]
    source=audit_source_contract(contract,[2,3])
    flags=[x for x in source["diagnostics"] if x["code"]=="noncanonical_signed_direction_axis"]
    assert {x["requirement_id"] for x in flags}=={"intake_piston_move","power_piston_move"}
    return {"source_run":46561674052,"archive_sha256":digest,"before":before,"test_only_geometry_fill":audit,"after":after,"assembly_payload_compiled":True,"source_contract_audit":source,
            "note":"Exact archived input. Geometry fill synthetic: no new AI response, rendered mesh or scientific certification. Signed directions not silently changed. Cross-model routing tested separately; real review requires live provider access."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive",type=Path)
    print(json.dumps(replay(p.parse_args().archive),indent=2,ensure_ascii=False))
