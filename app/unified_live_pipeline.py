"""Opt-in structural PDF audit path. Solver data is separate from generated code."""
import json
from .structural_scene3d import assemble_payload
from .unified_mechanism_bridge import bridge
from .unified_runtime_replay import build_runtime_behavior

MAX_REPLAY_BYTES=4_000_000

def build_unified_lesson(plan,graph,raw,frames,semantic=False):
    report=bridge(raw,graph,frames,assembly=True,coupled=True,semantic=semantic)
    behavior=build_runtime_behavior(raw,report,semantic=semantic)
    replay={k:report[k] for k in ("backend","coordinate_unit","phase_count","frames","runtime_metadata",
        "mathematics_status","equation_annotations","runtime_visual_diagnostics")}
    replay["runtime_metadata"]={k:replay["runtime_metadata"][k] for k in ("pose_ids","anchors","joints")}
    payload={**behavior,"unified_replay":replay}
    if len(json.dumps(payload,allow_nan=False,separators=(",",":")).encode())>MAX_REPLAY_BYTES:
        raise ValueError("Unified replay data budget exceeded")
    lesson=assemble_payload(plan,graph.model_copy(update={"motion_code":""}))
    lesson["unified_behavior"]=payload
    return lesson,report

def summarize_inspection(inspection,meaningful=False,report=None):
    audit=inspection.get("causal_audit",{})
    samples=[f.get("unified_replay",{}) for f in audit.get("frames",[])]
    complete=len(samples)==81 and all(abs(f.get("solver_progress",-1)-i/80)<1e-12 for i,f in enumerate(samples))
    accepted=sum(bool(f.get("accepted")) for f in samples)
    behavior=measure_progression(audit.get("frames",[]),report) if meaningful else None
    equation_path=(report or {}).get("backend")=="sympy_equation_visual"
    equation_ready=not equation_path or (report or {}).get("mathematics_status") in ("evaluated","no_scalar_equations")
    passed=complete and not audit.get("errors") and accepted==81 and (not meaningful or (behavior["meaningful_progression"] and equation_ready))
    return {"status":"compiled_and_sampled" if passed else "incomplete_runtime_evidence",
        **({"behavior_progression":behavior,"equation_execution_complete":equation_ready,"joint_closure":("not_applicable_no_declared_joints" if equation_path else "measured")} if meaningful else {}),
        "phase_count":len(samples),"accepted_phases":accepted,"max_joint_gap_scene_length":max((f.get("max_joint_gap_scene_length",0) for f in samples),default=None),
        "debug_card_count":sum(len(f.get("debug_cards",[])) for f in samples),"errors":audit.get("errors",[]),
        "scientific_certification":False,"rendered":False,"video_recorded":False}

def measure_progression(frames,report=None):
    """Do not count an arbitrary changing input clock, or repeated active event,
    as evidence of a varying physical scene. Inspect actual browser output."""
    import math
    first=frames[0] if frames else {}
    changes={}
    def delta(a,b):return math.dist(a,b) if len(a)==len(b) else 0.
    for f in frames:
        for k,a in first.get("components",{}).items():
            b=f.get("components",{}).get(k)
            if not b:continue
            q=a["quaternion"];r=b["quaternion"]
            d=max(delta(a["position"],b["position"]),min(delta(q,r),delta(q,[-x for x in r])),
                  delta(a.get("scale",[]),b.get("scale",[])),float(a.get("visible")!=b.get("visible")),
                  delta(a.get("material",[]),b.get("material",[])),float(b.get("vertex_excursion",0)))
            changes[k]=max(changes.get(k,0.),d)
    # Only evaluated equation outputs count as derived physical state evidence.
    # State variation alone cannot establish visible behavior.
    equation_ids={e["id"] for f in (report or {}).get("frames",[]) for e in f.get("equation_results",[]) if e.get("status")=="evaluated"}
    state_changes={}
    for k in equation_ids:
        vals=[f["states"][k] for f in frames if k in f.get("states",{})]
        if len(vals)==len(frames) and vals:state_changes[k]=max(vals)-min(vals)
    return {"meaningful_progression":any(v>1e-8 for v in changes.values()),
        "changing_component_ids":sorted(k for k,v in changes.items() if v>1e-8),
        "max_observed_component_delta":max(changes.values(),default=0.),
        "evaluated_state_delta":state_changes,"scientific_verification":"not_performed"}
