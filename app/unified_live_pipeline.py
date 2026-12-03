"""Opt-in structural PDF audit path. Solver data is separate from generated code."""
import json
from .structural_scene3d import assemble_payload
from .unified_mechanism_bridge import bridge
from .unified_runtime_replay import build_runtime_behavior

MAX_REPLAY_BYTES=4_000_000

def build_unified_lesson(plan,graph,raw,frames):
    report=bridge(raw,graph,frames,assembly=True,coupled=True)
    behavior=build_runtime_behavior(raw,report)
    replay={k:report[k] for k in ("backend","coordinate_unit","phase_count","frames","runtime_metadata",
        "mathematics_status","equation_annotations","runtime_visual_diagnostics")}
    replay["runtime_metadata"]={k:replay["runtime_metadata"][k] for k in ("pose_ids","anchors","joints")}
    payload={**behavior,"unified_replay":replay}
    if len(json.dumps(payload,allow_nan=False,separators=(",",":")).encode())>MAX_REPLAY_BYTES:
        raise ValueError("Unified replay data budget exceeded")
    lesson=assemble_payload(plan,graph.model_copy(update={"motion_code":""}))
    lesson["unified_behavior"]=payload
    return lesson,report

def summarize_inspection(inspection):
    audit=inspection.get("causal_audit",{})
    samples=[f.get("unified_replay",{}) for f in audit.get("frames",[])]
    complete=len(samples)==81 and all(abs(f.get("solver_progress",-1)-i/80)<1e-12 for i,f in enumerate(samples))
    accepted=sum(bool(f.get("accepted")) for f in samples)
    return {"status":"compiled_and_sampled" if complete and not audit.get("errors") and accepted==81 else "incomplete_runtime_evidence",
        "phase_count":len(samples),"accepted_phases":accepted,"max_joint_gap_scene_length":max((f.get("max_joint_gap_scene_length",0) for f in samples),default=None),
        "debug_card_count":sum(len(f.get("debug_cards",[])) for f in samples),"errors":audit.get("errors",[]),
        "scientific_certification":False,"rendered":False,"video_recorded":False}
