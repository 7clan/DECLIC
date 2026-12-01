"""Replay run #23's archived schema failure without AI or renderer calls.

Accept the original artifact ZIP or a hash-verified JSON fixture. Reuse the
archived repair event definitions only; this does NOT certify their physics.
"""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile
from pydantic import ValidationError
from app.behavior_patch import BehaviorPatchProposal, apply_patch, schema_scope, normalize_telemetry, digest
from app.spatial_interfaces import BehaviorProposal, reconcile
from app.structural_scene3d import Graph
from app.physical_behavior import behavior_diagnostics
from app.endpoint_consistency import endpoint_audit

HASHES={
    "original-physics-planner-raw.json":"ee7186baef18dce2589ceaec5da80b5ddc1f05eafe53ed8850e69b7a658f1249",
    "original-physics-repair-raw.json":"a5f959ad9a8788dfbb448432560bad2179da2eef2bb604718a72e66dc555cc53",
    "original/original-construction.json":"d05252e8abbefaee84a9d35895ea6b6463d4c4a3660ebd153ea4f9d92d95bf84",
    "original-rest-frames.json":"b89fb0960e9e679059b1c48e8035406a4119f086e9c5afba4d8925f8c3ceac72"
}

def replay(path):
    path=Path(path)
    if path.suffix==".zip":
        with ZipFile(path) as z:files={k:json.loads(z.read(k)) for k in HASHES}
    else:files=json.loads(path.read_text())["files"]
    for key,expected in HASHES.items():
        if digest(files[key])!=expected:raise ValueError("Archived input hash mismatch: "+key)
    initial=files["original-physics-planner-raw.json"]
    historical_repair=files["original-physics-repair-raw.json"]
    graph=Graph.model_validate(files["original/original-construction.json"])
    frames=files["original-rest-frames.json"]
    parts=[p.id for p in graph.parts];parents={p.id:p.parent_id for p in graph.parts}
    try:BehaviorProposal.model_validate(initial)
    except ValidationError as error:errors=error.errors(include_input=False,include_context=False,include_url=False)
    else:raise AssertionError("Expected historical schema defects")
    scope=schema_scope(initial,errors)
    # Replay the actual archived corrections, deliberately including the
    # historical collateral changes to show that the scope rejects them.
    patch=BehaviorPatchProposal.model_validate({"upsert_events":historical_repair["events"],"upsert_constraints":historical_repair["constraints"],"upsert_state_variables":historical_repair["state_variables"]})
    merged,patch_audit=apply_patch(initial,patch,scope)
    normalized,normalizations=normalize_telemetry(merged,parts)
    def evaluate(raw):
        g,b,r=reconcile(graph,BehaviorProposal.model_validate(raw),frames)
        d=behavior_diagnostics(b,parts,parents)
        return {"endpoint_consistency":endpoint_audit(b.model_dump(mode="json"),frames),"unresolved_bindings":d["unresolved_bindings"],"dependency_inference":d["dependency_inference"],"reconciliation":r,"graph_unchanged":g==graph}
    return {"source_run":46550068282,"input_hashes_verified":HASHES,"schema_errors":errors,"patch_audit":patch_audit,
            "constraints_unchanged":merged["constraints"]==initial["constraints"],"states_unchanged":merged["state_variables"]==initial["state_variables"],
            "telemetry_normalizations":normalizations,"old_full_replacement":evaluate(historical_repair),"incremental_repair":evaluate(normalized),
            "note":"Historical archived event definitions reused for a deterministic schema repair. No new physical inference, AI call, dynamic sample or video."}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("input",type=Path)
    print(json.dumps(replay(p.parse_args().input),ensure_ascii=False,indent=2))
