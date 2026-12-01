"""Exact Run 56 attempt 2 regression. The patch is a hypothetical fixture,
not a new AI extraction or independent source certification.
"""
import argparse,hashlib,json,math
from pathlib import Path
from zipfile import ZipFile
from app.structural_scene3d import Blueprint,Graph,assemble_payload,functional_interface_audit
from app.physical_behavior import PhysicalBehaviorModel,behavior_diagnostics,compile_bound_behavior
from app.behavior_patch import rigid_joint_repair_guidance
from app.endpoint_consistency import endpoint_audit,dynamic_audit,compare_residuals
from app.rigid_geometry_repair import RigidGeometryPatch,geometry_repair_scope,apply_geometry_patch,geometry_rest_verification,unchanged_motion
from app.behavioral_review import SourceProcess,evaluate_process
from app.causal_diagnostics import summarize
from app.source_equations import audit_equations

def replay(path,browser=False):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert digest=="90f10d715b16ef57effcce3ff1815505dd99adcd110feeb734c5360f55d4edb8"
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        graph=Graph.model_validate(load("original/reconciled-construction.json"))
        plan=Blueprint.model_validate(load("original-reconciled-blueprint.json"))
        behavior=PhysicalBehaviorModel.model_validate(load("original-physics-final.json"))
        rest=load("original-rest-frames.json")
        endpoint=load("original/endpoint-consistency.json")
        stage=load("original/candidate-selection.json")["selected_stage"]
        archived=load(stage+"-causal-samples.json")["frames"]
        source=SourceProcess.model_validate(load("original/source-process-with-equations.json"))
        archived_coverage=load("original/source-process-coverage.json")
        parents={p.id:p.parent_id for p in graph.parts}
        inference=behavior_diagnostics(behavior,list(parents),parents)["dependency_inference"]
        guidance=rigid_joint_repair_guidance(behavior.model_dump(mode="json"),endpoint,inference)
        scope=geometry_repair_scope(graph,behavior,endpoint,rest,guidance)
        assert scope["eligible"] and len(scope["targets"])==1
        t=scope["targets"][0]
        assert t["component_id"]=="connecting_rod" and t["required_length"]==1.5
        assert math.isclose(t["rest_connection"]["world_endpoint_span"],.5)
        assert math.isclose(t["rest_connection"]["projected_aabb_span_upper_bound"],1)
        assert math.isclose(t["sampled_metrics"]["joint_separation_b"]["peak_relative"],2/3)
        shapes=t["part"]["shapes"]
        assert len(shapes)==1 and shapes[0]["kind"]=="cylinder"
        # Explicit regression hypothesis: extend the existing cylinder along
        # its measured axis, keeping the first local endpoint. No live AI.
        fixture={"constraint_id":t["constraint_id"],"component_id":t["component_id"],"shapes":[{**shapes[0],"height":1.5,"offset":[0,-.55,0]}],"local_endpoint_a":[0,.2,0],"local_endpoint_b":[0,-1.3,0],"source_page":2,"source_location":"Four-stroke cycle diagram","justification":"Hypothetical schematic regression repair using the locked guide length; not a calibrated source dimension."}
        patch=RigidGeometryPatch.model_validate({"edits":[fixture]})
        merged,resolved,audit=apply_geometry_patch(graph,behavior,patch,scope,[2,3])
        assert audit["scope_preserved"]
        assert math.isclose(audit["edits"][0]["predicted_world_endpoint_span"],1.5)
        assert [p for p in graph.parts if p.id!=t["component_id"]]==[p for p in merged.parts if p.id!=t["component_id"]]
        assert graph.parts[[p.id for p in graph.parts].index(t["component_id"])].named_anchors==merged.parts[[p.id for p in merged.parts].index(t["component_id"])].named_anchors
        compile_bound_behavior(resolved,merged)
        bad=RigidGeometryPatch.model_validate({"edits":[{**fixture,"local_endpoint_b":[0,-.8,0]}]})
        try:apply_geometry_patch(graph,behavior,bad,scope,[2,3])
        except ValueError:pass
        else:raise AssertionError("Shortened endpoint span accepted")
        result={"archive_sha256":digest,"scope":scope,"patch_audit":audit,"real_ai_calls":0,"browser_executed":False,
                "note":"Actual archived diagnostic and hypothetical scoped repair. Predicted endpoint span alone is not measured closure."}
        if browser:
            from scripts.studio3d_rest_inspection import inspect_assembled_world
            def inspect(g,b=None):
                return inspect_assembled_world(assemble_payload(plan,g,b)["world_code"],causal=b is not None,inspection_only=True,trace={})
            before_rest=inspect(graph)["rest_frames"];after_rest=inspect(merged)["rest_frames"]
            before=inspect(graph,behavior)["causal_audit"];after=inspect(merged,resolved)["causal_audit"]
            assert not before["errors"] and not after["errors"]
            measured=endpoint_audit(resolved.model_dump(mode="json"),after_rest)
            measured["sampled"]=dynamic_audit(resolved.model_dump(mode="json"),after["frames"])
            rest_check=geometry_rest_verification(before_rest,after_rest,measured,scope,audit["edited_component_ids"])
            motion=unchanged_motion(before["frames"],after["frames"],audit["edited_component_ids"])
            residual=compare_residuals(behavior.model_dump(mode="json"),resolved.model_dump(mode="json"),before["frames"],after["frames"])
            d=behavior_diagnostics(resolved,list(parents),parents)["dependency_inference"]
            causal=summarize(resolved.model_dump(mode="json"),after["frames"],d["inferred_edges"],after["probes"],dependency_inference=d)
            coverage=evaluate_process(source,resolved.model_dump(mode="json"),after["frames"],causal,[2,3],source_review=load("report.json").get("source_contract_review"),semantic_review=True,plan=plan,strict_deformation=True)
            coverage["equation_audit"]=audit_equations(source.governing_equations,resolved.model_dump(mode="json"),after["frames"],[2,3],after_rest)
            checks=lambda c:{(r.get("stage_id"),r["requirement_id"]):r["status"] for r in c["checks"]}
            old,new=checks(archived_coverage),checks(coverage)
            regressed=[list(k) for k,v in old.items() if v=="supported_by_samples" and new.get(k)!=v]
            interfaces_before=functional_interface_audit(plan,graph,before_rest)
            interfaces_after=functional_interface_audit(plan,merged,after_rest)
            result.update(browser_executed=True,rest_verification=rest_check,motion_verification=motion,residual_comparison=residual,measured_endpoint=measured,regressed_supported_checks=regressed,coverage=coverage,interfaces_before=interfaces_before,interfaces_after=interfaces_after,
                          note="Actual isolated renderer remeasurement of a hypothetical archived connector patch, not a fresh AI or scientific certification.")
            result["closure_passed"]=bool(rest_check["passed"] and motion["passed"] and not regressed and residual["complete_phase_alignment"] and not residual["regressions"] and not residual["unmatched_connections"] and all(v["peak_relative"]<.001 and v["samples"]==81 for c in measured["sampled"]["connections"] for v in c["metrics"].values()) and all(len(c["metrics"])==3 for c in measured["sampled"]["connections"]))
        return result

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive");p.add_argument("--browser",action="store_true");args=p.parse_args()
    result=replay(args.archive,args.browser)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if args.browser and not result.get("closure_passed"):raise SystemExit(1)
