"""Exact run 29 regression: telemetry quarantine, static span, hierarchy repair.
The reparent request is a synthetic test, not an AI-generated physical repair.
"""
import argparse,hashlib,json
from pathlib import Path
from zipfile import ZipFile
from app.behavior_patch import normalize_telemetry
from app.behavioral_review import SourceProcess,static_rotation_checks
from app.physical_behavior import behavior_diagnostics,compile_bound_behavior
from app.spatial_interfaces import BehaviorProposal,reconcile
from app.structural_scene3d import Graph
EXPECTED="b1995bc10840e42e01ec013e94c10caa70d20735a264b320bf919cc3fc07f332"

def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if digest!=EXPECTED:raise ValueError("Archive digest mismatch")
    with ZipFile(path) as z:
        load=lambda name:json.loads(z.read(name))
        raw=load("original-physical-candidate-3-merged-raw.json")
        graph=Graph.model_validate(load("original/original-construction.json"))
        frames=load("original-rest-frames.json")
        contract=SourceProcess.model_validate(load("source-process.json"))
    components=[p.id for p in graph.parts]
    norm,normalizations=normalize_telemetry(raw,components)
    g,b,r=reconcile(graph,BehaviorProposal.model_validate(norm),frames)
    d=behavior_diagnostics(b,components,{p.id:p.parent_id for p in g.parts})
    # The archived bridge reads its own endpoint; preserve that failure, not a compiled preview.
    try:
        compile_bound_behavior(b,g)
    except ValueError as exc:
        compile_error=str(exc)
        assert "self_referential_bridge_endpoints" in compile_error
    else:raise AssertionError("Archived invalid bridge unexpectedly compiled")
    from app.telemetry_bindings import resolve_telemetry
    ir,_,warnings=resolve_telemetry(b.model_dump(mode="json"),components)
    ir["telemetry_binding_warnings"]=warnings
    quarantine={x["index"] for x in warnings}
    ir["telemetry_targets"]=[t for i,t in enumerate(ir["telemetry_targets"]) if i not in quarantine]
    static=static_rotation_checks(contract,b.model_dump(mode="json"),[2,3])
    assert {x["field"] for x in d["executable_physics_errors"]}=={"external_bridge_anchor_ownership"}
    assert len(ir["telemetry_binding_warnings"])==1 and ir["telemetry_binding_warnings"][0]["value"]=="piston"
    assert any(x.get("code")=="static_rotation_span_deficit" for x in static)
    assert any(x["component_id"]=="piston" for x in d["dependency_inference"]["hierarchy_induced_cycles"])
    norm["proposed_spatial_interfaces"]["reparent_requests"]=[{"component_id":"piston","new_parent_id":"engine_block","justification":"Regression: independent slider frame, not a verified mechanical repair."}]
    ng,nb,nr=reconcile(graph,BehaviorProposal.model_validate(norm),frames)
    nd=behavior_diagnostics(nb,components,{p.id:p.parent_id for p in ng.parts})
    assert not nd["dependency_inference"]["dependency_cycles"]
    assert nr["mesh_geometry_unchanged"]
    assert any(x["operation"]=="reparent" and x["applied"] for x in nr["requests"])
    return {"source_run":46557980299,"archive_sha256":digest,"telemetry_normalizations":normalizations,
            "telemetry_binding_warnings":ir["telemetry_binding_warnings"],"runtime_telemetry_targets":ir["telemetry_targets"],
            "compiled_preview":False,"compile_error":compile_error,"executable_physics_errors":d["executable_physics_errors"],"static_rotation_checks":static,"before_inference":d["dependency_inference"],
            "test_only_reparent":{"reconciliation":nr,"after_inference":nd["dependency_inference"]},
            "note":"Actual archive input. Synthetic justified reparent regression is analytic only, not a rendered or scientifically verified physical repair. No AI call, simulation, or recording."}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive",type=Path)
    print(json.dumps(replay(p.parse_args().archive),indent=2,ensure_ascii=False))
