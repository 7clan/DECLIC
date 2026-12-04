"""Bounded, subject-independent geometry refinement. No pose or identity edits."""
import json,math
from .structural_scene3d import Graph,GeometryFill,assemble_payload

def component_candidates(plan,graph,limit=4):
    physical={c.id:c for c in plan.components if c.kind=="physical"}
    rows=[p for p in graph.parts if p.id in physical and not p.helper]
    # Prioritize low-detail construction where the source calls for complex forms.
    def score(p):
        c=physical[p.id]
        return (int(c.geometry_intent in ("multi_part","curved_profile")),int(not p.module_code.strip()),-len(p.shapes),-len(p.module_code))
    return [p.id for p in sorted(rows,key=score,reverse=True)[:limit]]

def patch_component(plan,graph,component_id,raw):
    fill=GeometryFill.model_validate(raw)
    if fill.component_id!=component_id or component_id not in {c.id for c in plan.components if c.kind=="physical"}:
        raise ValueError("Only the requested physical component may change")
    data=graph.model_dump(mode="json")
    matches=[p for p in data["parts"] if p["id"]==component_id and not p["helper"]]
    if len(matches)!=1:raise ValueError("Expected exactly one locked physical component")
    matches[0].update(shapes=[s.model_dump(mode="json") for s in fill.shapes],module_code=fill.module_code)
    candidate=Graph.model_validate(data)
    assemble_payload(plan,candidate)
    return candidate

def preserve_interfaces(before,after):
    a={x["id"]:x for x in before["rest_frames"]};b={x["id"]:x for x in after["rest_frames"]}
    if set(a)!=set(b):raise ValueError("Rest inventory changed")
    for k in a:
        if len(a[k]["matrix_world"])!=16 or len(b[k]["matrix_world"])!=16 or any(not math.isclose(x,y,abs_tol=1e-7,rel_tol=1e-8) for x,y in zip(a[k]["matrix_world"],b[k]["matrix_world"])):
            raise ValueError("Rest frame moved: "+k)
        if a[k].get("local_bounds") and not b[k].get("local_bounds"):raise ValueError("Geometry disappeared: "+k)
    aa={x["id"]:x for x in before["anchors"]};bb={x["id"]:x for x in after["anchors"]}
    if set(aa)!=set(bb):raise ValueError("Anchor inventory changed")
    for k in aa:
        if aa[k].get("within_local_aabb") is True and bb[k].get("within_local_aabb") is not True:
            raise ValueError("Previously contained anchor now outside component bounds: "+k)
    return True

def original_motion_response(answer):
    """Replay the exact same generated motion on the preserved original graph."""
    import copy
    lib=answer["scientific_library"]
    record=lib["geometry_audit"]["component_refinement"]
    old=record["original_world_code_with_matched_motion"]
    result=copy.deepcopy(answer)
    for step in result["steps"]:
        if step.get("code3d"):step["code3d"]=old
    result["scientific_library"]["graph"]=record["original_graph"]
    result["notice"]="Matched-motion replay of original geometry; not a fresh generation"
    result["scientific_library"]["comparison_replay"]="original_geometry_same_motion"
    return result
