"""Scoped refinement of a preserved live library scene.
Geometry edits retain component IDs and chapters. The original numerical
workspace and root clocks are locked. No automatic scientific approval.
"""
from .structural_scene3d import Part,Graph,Blueprint,assembly_yield,anchor_inventory
from .physical_behavior import PhysicalBehaviorModel
from .library_structural import compile_lesson

def apply_refinement(library,patch):
    plan=Blueprint.model_validate(library["blueprint"])
    original=Graph.model_validate(library["graph"])
    behavior=PhysicalBehaviorModel.model_validate(library["behavior"])
    edits=patch.get("parts",[])
    if not isinstance(edits,list) or len(edits)>len(original.parts):raise ValueError("Invalid part delta")
    replacements={};reasons={}
    locked={p.id:p for p in original.parts}
    for row in edits:
        part=Part.model_validate(row["part"])
        reason=row.get("reason")
        if part.id not in locked or part.id in replacements or not isinstance(reason,str) or not reason.strip():raise ValueError("Unjustified or unknown part edit")
        if part.helper!=locked[part.id].helper:raise ValueError("Component classification changed")
        replacements[part.id]=part;reasons[part.id]=reason
    graph=original.model_copy(update={"parts":[replacements.get(p.id,p) for p in original.parts],"motion_code":""},deep=True)
    anchor_inventory(graph)
    candidate=PhysicalBehaviorModel.model_validate(patch.get("behavior",library["behavior"]))
    if candidate.state_variables!=behavior.state_variables or candidate.clock_mode!=behavior.clock_mode or candidate.duration_seconds!=behavior.duration_seconds:raise ValueError("Root scientific clocks are frozen")
    old_constraints={c.id:c.target_component_id for c in behavior.constraints}
    new_constraints={c.id:c.target_component_id for c in candidate.constraints}
    if any(new_constraints.get(k)!=v for k,v in old_constraints.items()):raise ValueError("Existing constraint identities/targets must be preserved")
    old_events={e.id:e.target_component_id for e in behavior.events}
    new_events={e.id:e.target_component_id for e in candidate.events}
    if any(new_events.get(k)!=v for k,v in old_events.items()):raise ValueError("Existing event identities/targets must be preserved")
    if candidate!=behavior and not str(patch.get("behavior_reason","")).strip():raise ValueError("Behavior changes need source justification")
    workspace=library["workspace"]
    bindings=[{"state_id":b["state_id"],"track_id":b["track_id"]} for b in library["state_binding_audit"]["bindings"] if b.get("state_id") and b.get("track_id")]
    lesson,audit=compile_lesson(plan,graph,candidate,workspace,bindings)
    before={b["state_id"] for b in library["state_binding_audit"]["bindings"] if b["status"]=="bound"}
    after={b["state_id"] for b in audit["bindings"] if b["status"]=="bound"}
    if not before<=after:raise ValueError("Previously bound library state lost")
    return lesson,{"graph":graph.model_dump(mode="json"),"behavior":candidate.model_dump(mode="json"),"state_binding_audit":audit,"changed_part_ids":sorted(replacements),"part_reasons":reasons,"behavior_reason":patch.get("behavior_reason"),"assembly":assembly_yield(plan,graph),"scientific_certification":False}
