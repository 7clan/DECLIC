"""Upgrade 26.2: immutable Run97 archive; exact old patches remain invalid.
Separate source-justified interface projection fixture uses measured joint
centers, not nominal mesh dimensions or robot-specific production logic.
"""
import argparse,copy,hashlib,json,math
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from app.structural_scene3d import Graph
from app.spatial_interfaces import matrix,point
from app.mechanism_compiler import MechanismGraph,compile_mechanism
from app.mechanism_repair import (full_audit,repair_scope,repair_transaction,
    measured_span_inventory,project_spatial_interfaces,digest)
EXPECTED="0af08464c6acb5252223068144fa8b5fa8d04cc4ee9df01748c8680b33cbf05b"

def replay(path):
    path=Path(path);assert hashlib.sha256(path.read_bytes()).hexdigest()==EXPECTED
    with ZipFile(path) as z:
        read=lambda n:json.loads(z.read(n))
        raw=read("original-physics-planner-declaration-raw.json")
        graph=Graph.model_validate(read("original/original-construction.json"))
        frames=read("original-rest-frames.json");source=read("original/source-process-with-equations.json")
        before=full_audit(raw,graph,frames,source);scope=repair_scope(raw,before,graph)
        original_digest=digest(raw);geometry=graph.model_dump(mode="json")
        assert measured_span_inventory(graph,frames)==[]
        archive_patches=[]
        for n in (1,2):
            patch=read(f"original-physics-planner-declaration-scoped-repair-{n}-raw.json")
            old_receipt=read(f"original-physics-planner-declaration-scoped-repair-{n}-transaction.json")
            candidate,_,receipt=repair_transaction(raw,patch,scope,graph,frames,source,before)
            assert not old_receipt["committed"] and "same measured body" in old_receipt["rollback_reason"]
            assert not receipt["committed"] and digest(candidate)==original_digest
            archive_patches.append({"attempt":n,"archived_patch":patch,"old_rollback":old_receipt,"new_rollback":receipt})
        # Derive explicit local points from actual archived world joint
        # centers. No edits to the mesh, frame, dimensions, or parent chain.
        fm={f["id"]:matrix(f) for f in frames}
        def request(i,owner,ref,why):
            return {"id":i,"component_id":owner,"local_point":point(np.linalg.inv(fm[owner]),point(fm[ref],[0,0,0])),
                    "functional_role":"Physical joint or rigid attachment center","justification":why}
        anchors=[
            request("fixture_base_bearing","base_anchor","revolute_joint_1","Fixed base side of first archived pivot."),
            request("fixture_link1_proximal","link_1","revolute_joint_1","Proximal joint center expressed in first link frame; includes archived connector offset."),
            request("fixture_link1_distal","link_1","revolute_joint_2","Distal joint center expressed in first link frame."),
            request("fixture_link2_proximal","link_2","revolute_joint_2","Proximal joint center expressed in second link frame; includes archived connector offset."),
            request("fixture_link2_distal","link_2","end_effector","Rigid end-effector attachment expressed in second link frame."),
            request("fixture_ee_origin","end_effector","end_effector","End-effector side of existing rigid attachment.")]
        eqs=["forward_kinematics_x","forward_kinematics_y","jacobian_determinant"]
        bindings=[{"equation_id":i,"symbol":s,"anchor_a_id":a,"anchor_b_id":b,"justification":"Explicit source parameter corresponds to archived measured joint-center span, not nominal visual mesh length."}
            for i in eqs for s,a,b in (("l1","fixture_link1_proximal","fixture_link1_distal"),("l2","fixture_link2_proximal","fixture_link2_distal"))]
        patch={"new_anchors":anchors,"measured_equation_bindings":bindings,
               "equation_replacements":[{"id":i,"unit":"scene_length_squared" if i=="jacobian_determinant" else "scene_length"} for i in eqs],
               "relationship_replacements":[{"id":"revolute_joint_1","anchor_a_id":"fixture_base_bearing","anchor_b_id":"pivot_1"},
                  {"id":"revolute_joint_2","anchor_a_id":"fixture_link1_distal","anchor_b_id":"pivot_2"}],
               "redundant_writer_removals":[{"id":i,"justification":"Fixture retains original rotary actuator as sole driver; overlapping stage command is not an independent physical degree of freedom."} for i in ("stage_initial","stage_coordinated","stage_folded","stage_straight")]}
        repaired,after,receipt=repair_transaction(raw,patch,scope,graph,frames,source,before)
        assert receipt["committed"],receipt
        assert receipt["interface_projection"]["applied"]==6 and receipt["interface_projection"]["unapplied"]==0
        assert len(receipt["measured_equation_bindings"])==6
        assert all(math.isclose(r["value"],2.1,abs_tol=1e-10) for r in receipt["measured_equation_bindings"])
        assert after["error_count"]==0,after
        assert not any(r["code"]=="source_missing_relationship" and r["evidence"].get("component_id")=="end_effector" for r in after["findings"]),after
        assert graph.model_dump(mode="json")==geometry and digest(raw)==original_digest
        projected,projection=project_spatial_interfaces(repaired,graph,frames,strict=True)
        assert projection["mesh_geometry_unchanged"]
        # Negative transaction: same valid requests, but bind a cross-body
        # pair; must roll back all interface additions and equation edits.
        bad=copy.deepcopy(patch);bad["measured_equation_bindings"][0].update(anchor_a_id="pivot_1",anchor_b_id="pivot_2")
        rolled,_,rollback=repair_transaction(raw,bad,scope,graph,frames,source,before)
        assert not rollback["committed"] and digest(rolled)==original_digest
        assert graph.model_dump(mode="json")==geometry
        _,ir,report=compile_mechanism(MechanismGraph.model_validate(repaired),graph,frames)
        assert len([c for c in ir["constraints"] if c["type"]=="driven_rotation"])==2
        assert not any(c["type"]=="directed_transport" for c in ir["constraints"])
        assert hashlib.sha256(path.read_bytes()).hexdigest()==EXPECTED
        return {"archive_sha256":EXPECTED,"before":before,"exact_archived_patches":archive_patches,"explicit_fixture_patch":patch,"receipt":receipt,"after":after,"rollback":rollback,
            "ir":ir,"declaration":repaired,"report":report,"frames":frames,"parents":{p.id:p.parent_id for p in projected.parts},"measured_spans":after["measured_spans"],
            "limitations":["Exact archived patches lack valid same-body pairs; they still fail. The separate fixture chooses interfaces explicitly from measured frames.","Joint-center spans are 2.1 scene units including connector offsets, not 2.0 nominal mesh lengths.","Archived q1/q2 sweep retained; stage dwell and singularity labeling not certified (archive labels reverse folded and extended configurations). No live rendering or automatic geometry generation demonstrated."]}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive");print(json.dumps(replay(p.parse_args().archive),indent=2))
