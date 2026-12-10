"""Opt-in output contract for an explicitly requested qualitative animation.

The caller specifies the requested output mode. This policy does not infer
intent from a scientific subject name and does not change native solvers.
"""
import copy

def required_mode(value):
    if value not in ("0","1"):raise ValueError("DECLIC_REQUIRE_PROCESS_MOTION must be 0 or 1")
    return value=="1"

def enforce_motion(plan,required):
    if required and plan.get("decision")!="scene":
        raise ValueError("Animation is required: static is not a successful answer. Author a valid scene using an independent schematic if source geometry is inadequate.")

def schema_for(schema,required):
    result=copy.deepcopy(schema)
    if required:result["decision"]="scene"
    return result

def enforce_compiled(track,report,required):
    if required and (report.get("decision")!="scene" or len(track.get("phases",[]))!=81):
        raise ValueError("Required animation did not compile to a full process timeline")

REQUIRED_GUIDE=(
    "The requested deliverable is a qualitative animated teaching scene, not a quantitative physiological or physical simulation. "
    "Return decision='scene'. A static reference cannot fulfill this request. "
    "Use actual reference geometry for motion only where it supports the mechanism and passes the existing geometry guard. "
    "If it lacks necessary passages or parts, construct a separate evidence-grounded functional schematic using the callable regions, conduits, actors, and stages. "
    "Use the existing source reference separately; never fabricate retrieved anatomy or evade collision checks. "
    "Show the requested changes, relationships and ordered events, not merely decorative translation. "
    "Do not require microscopic details that are irrelevant to the requested qualitative explanation. "
    "If genuinely impossible, report an unresolved attempt; the workflow will fail honestly rather than accept a static scene."
)
