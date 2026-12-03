"""Run94 exact archived patch replay plus explicit corrected serial fixture.
No automatic geometry repair, source-wide scientific certification or live rendering.
"""
import argparse,copy,hashlib,json,math
from pathlib import Path
from zipfile import ZipFile
from app.structural_scene3d import Graph
from app.mechanism_compiler import MechanismGraph,compile_mechanism,Relation
from app.mechanism_repair import (full_audit,repair_scope,repair_transaction,merge_existing_fields,
    measured_span_inventory,apply_scoped_repair,digest)
from pydantic import TypeAdapter
EXPECTED="9a15938bdd6aa7ef180699577d5714e1964da4344d4ad392fdf3f11d81690d4b"

def replay(path):
    path=Path(path);assert hashlib.sha256(path.read_bytes()).hexdigest()==EXPECTED
    with ZipFile(path) as z:
        read=lambda n:json.loads(z.read(n))
        graph=Graph.model_validate(read("original/original-construction.json"))
        frames=read("original-rest-frames.json");source=read("original/source-process-with-equations.json")
        raw=read("original-physics-planner-declaration-raw.json")
        before=full_audit(raw,graph,frames,source);scope=repair_scope(raw,before,graph)
        by={r["id"]:r for r in raw["relationships"]}
        archived=[]
        for n in (1,2):
            patch=read(f"original-physics-planner-declaration-scoped-repair-{n}-raw.json")
            old_receipt=read(f"original-physics-planner-declaration-scoped-repair-{n}-transaction.json")
            assert "union_tag_not_found" in old_receipt["rollback_reason"]
            merged=merge_existing_fields(by["ee_transport"],patch["relationship_replacements"][0])
            TypeAdapter(Relation).validate_python(merged)
            assert merged["kind"]==by["ee_transport"]["kind"] and merged["source_note"]==by["ee_transport"]["source_note"]
            candidate,_,receipt=repair_transaction(raw,patch,scope,graph,frames,source,before)
            assert not receipt["committed"] and candidate==raw and "union_tag_not_found" not in receipt["rollback_reason"]
            archived.append({"attempt":n,"old_rollback":old_receipt,"merged_transport":merged,"new_rollback":receipt})
        spans=measured_span_inventory(graph,frames)
        assert {s["component_id"]:s["value"] for s in spans}=={"link_1_rigid":2.,"link_2_rigid":2.}
        # A separate explicitly reasoned repair, not a claim that the archived
        # AI patches fixed all semantic errors. The child has an exact parent
        # attachment and both independent rotary drivers remain untouched.
        patch={"equation_replacements":[{"id":i,"unit":"scene_length","domain":[-4.,4.]} for i in ("x_ee","y_ee")],
               "measured_equation_bindings":[{"equation_id":i,"symbol":sym,"anchor_a_id":a,"anchor_b_id":b,"justification":"Source planar link length, selected exact archived same-body endpoints; illustrative scene units."} for i in ("x_ee","y_ee") for sym,a,b in (("l1","j1_target","j2_origin"),("l2","j2_target","ee_target"))],
               "redundant_writer_removals":[{"id":i,"justification":why} for i,why in (
                   ("ee_transport","End effector is rigidly attached to moving second link; trajectory is inherited from joint rotations, not independent waypoint transport."),
                   ("motion_q1","Keep existing first rotary actuator as sole rotation writer in this kinematic fixture."),
                   ("motion_q2","Keep existing second rotary actuator as sole rotation writer in this kinematic fixture."))]}
        repaired,after,receipt=repair_transaction(raw,patch,scope,graph,frames,source,before)
        assert receipt["committed"],receipt
        assert after["error_count"]==0,after
        assert len(receipt["measured_equation_bindings"])==4
        # Both drivers are implicated by overlapping rotation diagnostics, so
        # they are not members of the out-of-scope preservation map. Verify
        # their actual before/after digests and absence from the edit receipt.
        repaired_by={r["id"]:r for r in repaired["relationships"]}
        for driver in ("rotary_actuator_1","rotary_actuator_2"):
            assert driver in scope["implicated_relationship_ids"]
            assert digest(repaired_by[driver])==digest(by[driver])
            assert not any(e.get("id")==driver for e in receipt["edits"])
        assert any(r["code"]=="rest_joint_gap" and abs(r["evidence"]["gap"]-.1)<1e-10 for r in after["findings"])
        # Separate explicit fixture-only correction to shoulder rest position.
        # Shift the complete moving subtree by the measured 0.1 discrepancy,
        # preserving all local anchor coordinates, link lengths and hierarchy.
        g=graph.model_dump(mode="json");parents={p["id"]:p["parent_id"] for p in g["parts"]}
        for p in g["parts"]:
            if p["id"]=="link_1_rigid":p["local_offset"][1]-=.1;p["attachment"]=None
        ff=copy.deepcopy(frames)
        for f in ff:
            q=f["id"]
            while q is not None and q!="link_1_rigid":q=parents.get(q)
            if q=="link_1_rigid":f["matrix_world"][13]-=.1
        fg=Graph.model_validate(g)
        audit=full_audit(repaired,fg,ff,source)
        assert audit["error_count"]==0 and not any(r["code"]=="rest_joint_gap" for r in audit["findings"]),audit
        _,ir,report=compile_mechanism(MechanismGraph.model_validate(repaired),fg,ff)
        assert len([c for c in ir["constraints"] if c["type"]=="driven_rotation"])==2
        assert not any(c["type"]=="directed_transport" for c in ir["constraints"])
        assert hashlib.sha256(path.read_bytes()).hexdigest()==EXPECTED
        return {"archive_sha256":EXPECTED,"archived_partial_patches":archived,"before":before,"explicit_patch_receipt":receipt,"after_patch":after,"corrected_fixture_audit":audit,"declaration":repaired,"ir":ir,"report":report,"frames":ff,"parents":parents,"measured_spans":spans,
                "limitations":["Archived patches still invalid after merging due to coordinate-space and unsupported reparent edits; no claim they pass.","Explicit fixture-only shoulder alignment shifts the moving subtree by 0.1 scene units. This is not a live geometry repair.","Archive links extend along local +Y, so source FK frame is x=world Y, y=-world X, relative to shoulder.","Archived q1/q2 domains are retained; sampled demonstration is not full inverse-kinematics or singularity-robust control verification."]}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive");print(json.dumps(replay(p.parse_args().archive),indent=2))
