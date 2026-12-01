"""Exact Run 54 attempt 2 regression, no AI calls.

The transfer is a hypothetical fixture, not an independently approved
physical joint. The archived destination lies outside the driver mesh.
"""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile
from app.kinematic_chain import chain_scope,KinematicChainPatch,apply_chain_patch,downstream_motion_gain
from app.physical_behavior import PhysicalBehaviorModel,behavior_diagnostics,compile_bound_behavior
from app.structural_scene3d import Graph

def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert digest=="722ea5735edc9eb5f818a59236349a36ea1ebe16e21ad0c5adfd51c06831a798"
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        graph=Graph.model_validate(load("original/reconciled-construction.json"))
        behavior=PhysicalBehaviorModel.model_validate(load("original-physics-final.json"))
        causal=load("original/causal-propagation.json");rest=load("original-rest-frames.json")
        stage=load("original/candidate-selection.json")["selected_stage"]
        frames=load(stage+"-causal-samples.json")["frames"]
        parents={p.id:p.parent_id for p in graph.parts}
        inference=behavior_diagnostics(behavior,list(parents),parents)["dependency_inference"]
        scope=chain_scope(behavior.model_dump(mode="json"),inference,causal,rest,parents)
        assert scope["eligible"] and set(scope["follower_targets"])=={"piston","connecting_rod"}
        assert "crank_pin" in scope["driver_candidates"]
        choice=next(c for c in scope["driver_candidates"]["crank_pin"] if c["component_id"]=="crankshaft")
        assert choice["bounds_classification"]=="outside_without_justification"
        patch=KinematicChainPatch.model_validate({"transfers":[{**choice["transfer_request"],"source_page":2,"source_location":"Encyclopedia Britannica 2007 (4-stroke cycle diagram)","justification":"Hypothetical regression fixture: test a world-preserving driver transfer; the original mesh does not extend to this point."}]})
        merged,resolved,audit=apply_chain_patch(graph,behavior,patch,scope,rest,[2,3])
        assert audit["scope_preserved"] and audit["mesh_geometry_unchanged"]
        assert len(audit["outside_mesh_bound_warnings"])==1
        assert audit["requests"][0]["world_displacement"]<1e-8
        diag=behavior_diagnostics(resolved,list(parents),parents)["dependency_inference"]
        assert not diag["ownership_inversions"] and not diag["dependency_cycles"]
        compile_bound_behavior(resolved,merged)
        rejected=downstream_motion_gain(scope,frames,frames,causal,causal,{"crank_pin":"crankshaft"})
        assert not rejected["passed"]
        invalid=patch.model_copy(update={"transfers":[patch.transfers[0].model_copy(update={"to_component_id":"engine_block"})]})
        try:apply_chain_patch(graph,behavior,invalid,scope,rest,[2,3])
        except ValueError:pass
        else:raise AssertionError("Unscoped owner accepted")
        return {"archive_sha256":digest,"scope":scope,"transfer_audit":audit,"post_transfer_dependencies":diag,"stationary_candidate_rejected":rejected,
                "real_ai_calls":0,"note":"Actual archived graph and causal evidence; transfer and compile test only. No new sampled follower motion or scientific validation claimed."}

if __name__=="__main__":print(json.dumps(replay(sys.argv[1]),ensure_ascii=False,indent=2))
