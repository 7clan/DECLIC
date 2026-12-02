"""Localized, auditable behavior patching. No automatic physical inference."""
from copy import deepcopy
from hashlib import sha256
import json
from typing import Literal
from pydantic import Field, TypeAdapter, ValidationError
from .structural_scene3d import Strict
from .physical_behavior import Id, StateVariable, DerivedState, Anchor, Constraint, Event, TelemetryTarget
from .spatial_interfaces import SpatialInterfaces, NewAnchor, OwnershipTransfer, ReparentRequest

class TelemetryEdit(Strict):
    index: int=Field(ge=0,le=128)
    value: TelemetryTarget

class BehaviorPatchProposal(Strict):
    # Removals are consumed only as atomic cross-collection replacements.
    replacement_ids: dict[Id,Id]=Field(default_factory=dict,max_length=128)
    consolidate_into: dict[Id,Id]=Field(default_factory=dict,max_length=128)
    remove_state_ids: list[Id]=Field(default_factory=list,max_length=24)
    remove_derived_state_ids: list[Id]=Field(default_factory=list,max_length=48)
    remove_constraint_ids: list[Id]=Field(default_factory=list,max_length=96)
    remove_event_ids: list[Id]=Field(default_factory=list,max_length=64)
    upsert_state_variables: list[StateVariable]=Field(default_factory=list,max_length=24)
    upsert_derived_state_variables: list[DerivedState]=Field(default_factory=list,max_length=48)
    upsert_constraints: list[Constraint]=Field(default_factory=list,max_length=96)
    upsert_events: list[Event]=Field(default_factory=list,max_length=64)
    upsert_anchors: list[Anchor]=Field(default_factory=list,max_length=128)
    upsert_telemetry_targets: list[TelemetryEdit]=Field(default_factory=list,max_length=128)
    duration_seconds: float|None=Field(default=None,gt=0,le=3600)
    clock_mode: Literal["normalized_domain","physical_time"]|None=None
    proposed_spatial_interfaces: SpatialInterfaces=Field(default_factory=SpatialInterfaces)
    justification: str=Field(default="",max_length=2000)

GROUPS=("state_variables","derived_state_variables","constraints","events","anchors")
SCALARS=("clock_mode","duration_seconds")
REMOVALS={"state_variables":"remove_state_ids","derived_state_variables":"remove_derived_state_ids",
          "constraints":"remove_constraint_ids","events":"remove_event_ids"}
CROSS_GROUPS={"state_variables":"derived_state_variables","derived_state_variables":"state_variables",
              "constraints":"events","events":"constraints"}
VISIBILITY_REPAIR_HINT=("Use event activation only for intended appearance/disappearance, indicators or transient effects. "
    "Do not represent a solid part opening, closing, moving, or contracting by hiding it. "
    "Use source-grounded rotation/translation or spatial_expression deformation for physical motion. "
    "If an appearance event really is intended, atomically remove the diagnosed constraint and upsert an event with the same stable ID.")
ITEM_TYPES={"upsert_state_variables":StateVariable,"upsert_derived_state_variables":DerivedState,
            "upsert_constraints":Constraint,"upsert_events":Event,"upsert_anchors":Anchor,"upsert_telemetry_targets":TelemetryEdit}
INTERFACE_TYPES={"new_anchors":NewAnchor,"ownership_transfers":OwnershipTransfer,"reparent_requests":ReparentRequest}
def operation_id(group,item):
    if not isinstance(item,dict):return None
    key="index" if group=="telemetry_targets" else "anchor_id" if group=="ownership_transfers" else "component_id" if group=="reparent_requests" else "id"
    value=item.get(key)
    if key=="index":return value if isinstance(value,int) and not isinstance(value,bool) else None
    return value if isinstance(value,str) and value else None

def parse_lenient_patch(raw,frames=()):
    """Validate each operation independently, preserving valid siblings.
    Keep the strict proposal as the wire schema and final validated subset.
    Invalid envelopes, duplicate IDs and oversized collections are explicit
    rejections; no malformed item reaches the merge guard.
    """
    accepted={};rejected=[];frame_map={f["id"]:f for f in frames}
    def reject(group,path,item,errors):
        key=operation_id(group,item)
        row={"group":group,"id":key,"path":list(path),"item":deepcopy(item),"errors":errors}
        if isinstance(item,dict):
            target=item.get("target_component_id",item.get("component_id",item.get("to_component_id")))
            if target in frame_map:row["target_rest_frame"]=frame_map[target]
            if any("Use event activation for visibility" in e.get("msg","") for e in errors):row["hint"]=VISIBILITY_REPAIR_HINT
            if item.get("type")=="two_anchor_connection":
                row["hint"]="For a rigid bridge choose distinct target-local functional endpoints, external anchors and nonzero span. For a coincident pin use fixed_distance distance 0 observe; move_target only for one unambiguous follower, with B owned by target. Inspect canonical anchors and measured bounds. Preserve justified lengths and dependencies."
        rejected.append(row)
    def parse_list(field,group,values,typ,path,maximum):
        if not isinstance(values,list) or len(values)>maximum:
            reject(group,path,values,[{"loc":list(path),"msg":f"Expected array with at most {maximum} items","type":"invalid_collection"}]);return []
        counts={}
        for item in values:
            key=operation_id(group,item)
            if key is not None:counts[key]=counts.get(key,0)+1
        out=[]
        for i,item in enumerate(values):
            loc=(*path,i);key=operation_id(group,item)
            if key is not None and counts[key]>1:
                reject(group,loc,item,[{"loc":list(loc),"msg":"Duplicate operation identity; all duplicates rejected","type":"duplicate_operation"}]);continue
            try:out.append(TypeAdapter(typ).validate_python(item).model_dump(mode="json"))
            except ValidationError as error:
                errors=[{**e,"loc":[*loc,*e["loc"]]} for e in error.errors(include_url=False,include_context=False,include_input=False)]
                reject(group,loc,item,errors)
        return out
    if not isinstance(raw,dict):
        reject("envelope",(),raw,[{"loc":[],"msg":"Expected patch JSON object","type":"invalid_envelope"}])
        return BehaviorPatchProposal(),rejected
    for field,typ in ITEM_TYPES.items():
        if field in raw:
            maximum=next(m.max_length for m in BehaviorPatchProposal.model_fields[field].metadata if hasattr(m,"max_length"))
            accepted[field]=parse_list(field,field.removeprefix("upsert_"),raw[field],typ,(field,),maximum)
    for group,field in REMOVALS.items():
        if field not in raw:continue
        values=raw[field]
        maximum=next(m.max_length for m in BehaviorPatchProposal.model_fields[field].metadata if hasattr(m,"max_length"))
        if not isinstance(values,list) or len(values)>maximum:
            reject(group,(field,),values,[{"loc":[field],"msg":"Invalid removal list","type":"invalid_collection"}]);continue
        valid=[]
        for i,value in enumerate(values):
            try:
                ident=TypeAdapter(Id).validate_python(value)
                if values.count(value)!=1:raise ValueError("Duplicate removal ID")
                valid.append(ident)
            except (ValidationError,ValueError,TypeError) as error:
                reject(group,(field,i),value,[{"loc":[field,i],"msg":str(error)[:500],"type":"invalid_removal"}])
                rejected[-1]["id"]=value if isinstance(value,str) else None
        accepted[field]=valid
    interfaces=raw.get("proposed_spatial_interfaces",{})
    if not isinstance(interfaces,dict):
        reject("interfaces",("proposed_spatial_interfaces",),interfaces,[{"loc":["proposed_spatial_interfaces"],"msg":"Expected interface object","type":"invalid_envelope"}])
    else:
        accepted["proposed_spatial_interfaces"]={}
        for field,typ in INTERFACE_TYPES.items():
            if field in interfaces:
                accepted["proposed_spatial_interfaces"][field]=parse_list(field,field,interfaces[field],typ,("proposed_spatial_interfaces",field),64)
        for field in interfaces.keys()-INTERFACE_TYPES.keys():
            reject("interfaces",("proposed_spatial_interfaces",field),interfaces[field],[{"loc":["proposed_spatial_interfaces",field],"msg":"Unknown interface field","type":"extra_forbidden"}])
    for field in (*SCALARS,"justification"):
        if field not in raw:continue
        try:
            value=BehaviorPatchProposal.model_validate({field:raw[field]})
            accepted[field]=getattr(value,field)
        except ValidationError as error:
            reject(field,(field,),raw[field],error.errors(include_url=False,include_context=False,include_input=False))
            rejected[-1]["id"]=field
    for field in ("replacement_ids","consolidate_into"):
        if field in raw:
            try:accepted[field]=getattr(BehaviorPatchProposal.model_validate({field:raw[field]}),field)
            except ValidationError as error:reject("envelope",(field,),raw[field],error.errors(include_url=False,include_context=False,include_input=False))
    known=set(ITEM_TYPES)|set(REMOVALS.values())|{"replacement_ids","consolidate_into","proposed_spatial_interfaces","justification",*SCALARS}
    for field in raw.keys()-known:
        reject("envelope",(field,),raw[field],[{"loc":[field],"msg":"Unknown patch field","type":"extra_forbidden"}])
    return BehaviorPatchProposal.model_validate(accepted),rejected

def retry_scope(scope,rejections):
    """Only retry identifiable failed operations permitted by the parent scope."""
    narrowed=deepcopy(scope);keys=[]
    for r in rejections:
        group,key=r["group"],r["id"]
        if key is None:continue
        if group in GROUPS:
            permitted=key in scope["ids"].get(group,[]) or group in scope["allow_new"]
        elif group=="telemetry_targets":permitted=key in scope["telemetry_indices"]
        elif group in INTERFACE_TYPES:permitted=scope["interfaces"]
        elif group in SCALARS:permitted=key in scope["scalars"]
        else:permitted=False
        if permitted and [group,key] not in keys:keys.append([group,key])
    narrowed["retry_items"]=keys
    narrowed["ids"]={g:[x for x in scope["ids"].get(g,[]) if [g,x] in keys] for g in GROUPS}
    narrowed["telemetry_indices"]=[i for i in scope["telemetry_indices"] if ["telemetry_targets",i] in keys]
    narrowed["scalars"]=[x for x in scope["scalars"] if [x,x] in keys]
    narrowed["interfaces"]=scope["interfaces"] and any(g in INTERFACE_TYPES for g,k in keys)
    return narrowed

def digest(value):
    return sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

def schema_scope(raw,errors):
    scope={"stage":"schema","ids":{g:[] for g in GROUPS},"allow_new":[],"telemetry_indices":[],"scalars":[],"interfaces":False}
    for error in errors:
        loc=error.get("loc",())
        if not loc:continue
        group=loc[0]
        if group in SCALARS:
            if group not in scope["scalars"]:scope["scalars"].append(group)
        elif group in GROUPS or group=="telemetry_targets":
            seq=raw.get(group,[])
            if len(loc)>1 and isinstance(loc[1],int) and isinstance(seq,list) and loc[1]<len(seq):
                item=seq[loc[1]]
                if group=="telemetry_targets":scope["telemetry_indices"].append(loc[1])
                elif isinstance(item,dict) and isinstance(item.get("id"),str):scope["ids"][group].append(item["id"])
            elif group in GROUPS and isinstance(seq,list) and not seq:
                scope["allow_new"].append(group)
        elif group=="proposed_spatial_interfaces":
            scope["interfaces"]=True
    scope["cross_primitive_replacement_ids"]={g:list(dict.fromkeys(scope["ids"][g])) for g in REMOVALS}
    scope["semantic_repair_hints"]=[VISIBILITY_REPAIR_HINT] if any("Use event activation for visibility" in e.get("msg","") for e in errors) else []
    return scope

def ownership_repair_guidance(data,inference,frames,parents=None):
    """Describe possible upstream drivers and world-preserving transfers, never select one.

    A rotation axis is target-local; a local radial distance is an advisory
    geometric check, not a proof of world motion under arbitrary affine scale.
    """
    import numpy as np
    from .spatial_interfaces import matrix, point, classify
    from .causal_diagnostics import signature, EPS
    parents=parents or {}
    actors={c["id"]:c for c in data.get("constraints",[])+data.get("events",[])}
    anchors={a["id"]:a for a in data.get("anchors",[])}
    frame_map={f["id"]:f for f in frames}
    predecessors={i:set(c.get("depends_on",[])) for i,c in actors.items()}
    for e in inference.get("inferred_edges",[]):
        predecessors.setdefault(e["to"],set()).add(e["from"])
    def ancestor_chain(i):
        seen=set()
        while i is not None and i not in seen:
            seen.add(i);i=parents.get(i)
        return seen
    result=[]
    for inversion in inference.get("ownership_inversions",[]):
        cid=inversion["constraint_id"];target=inversion["target_component_id"];aid=inversion["anchor_id"]
        cycle={cid}
        for c in inference.get("dependency_cycles",[]):
            if cid in c.get("cycle_constraint_ids",[]):cycle.update(c["cycle_constraint_ids"])
        todo=list(cycle);upstream=set()
        while todo:
            i=todo.pop()
            if i in upstream:continue
            upstream.add(i);todo.extend(predecessors.get(i,()))
        downstream_parts={actors[i]["target_component_id"] for i in cycle if i in actors}
        readers=sorted(i for i,c in actors.items() if aid in [c.get("params",{}).get(k) for k in ("driver_anchor_id","target_anchor_id","guide_origin","anchor_a_id","anchor_b_id")] or aid in c.get("params",{}).get("waypoint_anchor_ids",[]))
        entry={**inversion,"cycle_constraint_ids":sorted(cycle),"anchor_reader_ids":readers,"driver_candidates":[],
               "action":"Use source evidence to identify the independent moving driver. Transfer the existing driver anchor with explicit justification only if the same world joint is physically correct on that owner. If its rest point is on the motion axis, outside the intended interface, or serves another physical role, propose a distinct correctly placed named anchor and update the affected readers. Do not move a locked anchor arbitrarily. Verify nonzero downstream excursion, preserved rigid endpoints and the disappearance of the ownership cycle in the next sampled run."}
        result.append(entry)
        for i in sorted(upstream-cycle):
            c=actors.get(i)
            if not c or not set(signature(c))&{"position","rotation","scale"}:continue
            owner=c["target_component_id"]
            if owner in downstream_parts or target in ancestor_chain(owner):continue
            candidate={"constraint_id":i,"component_id":owner,"type":c.get("type",c.get("effect"))}
            entry["driver_candidates"].append(candidate)
            try:
                anchor=anchors[aid];old=matrix(frame_map[anchor["component_id"]]);new=matrix(frame_map[owner])
                world=point(old,anchor["local_point"])
                local=point(np.linalg.inv(new),world)
                candidate.update({"preserved_world_point":world,"prospective_transfer_local_point":local,
                                  "bounds_classification":classify(local,frame_map[owner],""),
                                  "transfer_request":{"anchor_id":aid,"from_component_id":anchor["component_id"],"to_component_id":owner}})
                if c.get("type")=="driven_rotation":
                    axis=np.asarray(c["params"]["axis"],dtype=float);axis/=np.linalg.norm(axis)
                    radial=float(np.linalg.norm(np.cross(np.asarray(local),axis)))
                    candidate.update({"rotation_axis_local":axis.tolist(),"local_radial_offset":radial,
                                      "off_axis_local":radial>EPS,"note":"Local radial check only; confirm actual world excursion after assembly, especially with nonuniform scale."})
            except (ValueError,KeyError,TypeError,np.linalg.LinAlgError) as exc:
                candidate["measurement_error"]=str(exc)
        if not entry["driver_candidates"]:
            entry["note"]="No independent upstream spatial writer identified; use source and actual graph rather than guessing an owner."
    return result

def rigid_joint_repair_guidance(data,endpoint,inference):
    """Route the actual failing bridge, both owners and their spatial writers.
    Canonical resolved anchors matter: raw planner JSON can omit them.
    """
    import math
    from .causal_diagnostics import signature
    from .endpoint_consistency import REL_TOL
    actors={c["id"]:c for c in data.get("constraints",[])+data.get("events",[])}
    anchors={a["id"]:a for a in data.get("anchors",[])}
    rests={r["constraint_id"]:r for r in endpoint.get("connections",[])}
    sampled={r["constraint_id"]:r for r in endpoint.get("sampled",{}).get("connections",[])}
    result=[]
    for cid,record in rests.items():
        actor=actors.get(cid,{})
        if actor.get("type")!="two_anchor_connection" or record.get("stretch_mode")!="rigid":continue
        metrics=sampled.get(cid,{}).get("metrics",{})
        bad={k:v for k,v in metrics.items() if k in ("joint_separation_a","joint_separation_b","length_residual") and isinstance(v.get("peak_relative"),(int,float)) and math.isfinite(v["peak_relative"]) and v["peak_relative"]>REL_TOL}
        static=[r for r in endpoint.get("diagnostics",[]) if r.get("constraint_id")==cid]
        if not bad and not static:continue
        anchor_ids=record.get("anchor_ids",[])
        owners={anchors[a]["component_id"] for a in anchor_ids if a in anchors}
        targets=owners|{record["target_component_id"]}
        length_ids={r["constraint_id"] for r in record.get("declared_lengths",[])}
        writer_ids={i for i,c in actors.items() if c.get("target_component_id") in targets and set(signature(c))&{"position","rotation","scale","geometry.position"}}
        # Include direct spatial writers inherited by the bridge or read by its
        # two interfaces; do not traverse into unrelated visual/event branches.
        for e in inference.get("inferred_edges",[]):
            if e.get("to")==cid and any(r.get("anchor_id") in anchor_ids or r.get("field")=="target_parent" for r in e.get("reasons",[])):
                writer_ids.add(e["from"])
        affected={cid}|length_ids|writer_ids
        result.append({"constraint_id":cid,"component_ids":sorted(targets),"anchor_ids":anchor_ids,
                       "canonical_anchors":[anchors[a] for a in anchor_ids if a in anchors],
                       "affected_constraint_ids":sorted(affected&set(actors)),"relative_tolerance":REL_TOL,"sampled_residuals":bad,
                       "rest_connection":record,"static_diagnostics":static,
                       "action":"Inspect actual local endpoints, world span, source-required length and both canonical anchor owners. Correct the physical interface and implicated writer/guide constraints, retaining rigid behavior and required motion. Never reduce a physical length or delete a rigid connection just to improve residuals. If mesh extent cannot accommodate a source-supported joint, report the geometry limitation for structural refinement; bounds alone do not locate a real joint."})
    return result

def physical_scope(raw,diagnostics,endpoint,causal,reconciliation,ownership_guidance=(),process=None,resolved_data=None):
    ids=set()
    telemetry=[]
    for u in diagnostics.get("unresolved_bindings",[]):
        if u["owner"]=="telemetry":
            telemetry.extend(i for i,t in enumerate(raw.get("telemetry_targets",[])) if t.get("metric")==u["field"] and t.get("source_id")==u["value"])
        else:ids.add(u["owner"])
    inf=diagnostics.get("dependency_inference",{})
    for cycle in inf.get("dependency_cycles",[]):ids.update(cycle.get("cycle_constraint_ids",[]))
    for item in inf.get("ownership_inversions",[]):ids.add(item.get("constraint_id"))
    for entry in ownership_guidance:
        # If a distinct interface is needed, all affected readers must be editable.
        ids.update(entry.get("anchor_reader_ids",[]))
    channel_conflicts=inf.get("conflicting_channel_writers",[])
    for item in channel_conflicts or [x for x in inf.get("multiple_writers",[]) if not x.get("ordered")]:
        # Different inference versions expose writer IDs in different fields.
        for key in ("writer_ids","constraint_ids","writers"):
            ids.update(x if isinstance(x,str) else x.get("constraint_id") for x in item.get(key,[]) if isinstance(x,(str,dict)))
    for item in diagnostics.get("event_intervals",[]):
        if item.get("status")!="reachable":ids.add(item.get("event_id"))
    for item in diagnostics.get("event_coordinate_diagnostics",[]):ids.add(item.get("event_id"))
    for item in endpoint.get("diagnostics",[])+endpoint.get("sampled",{}).get("diagnostics",[])+causal.get("diagnostics",[]):
        for k in ("constraint_id","state_id","event_id","from","to"):ids.add(item.get(k))
        ids.add((item.get("length_source") or {}).get("constraint_id"))
        if item.get("code") in ("negligible_motion_propagation","low_guide_axis_projection"):
            ids.update(item.get("upstream_driver_constraint_ids",[]))
        if item.get("code")=="two_pin_body_requires_pose_review":ids.update(item.get("constraint_ids",[]))
    for check in (process or {}).get("checks",[])+(process or {}).get("static_rotation_checks",[]):
        if check.get("status")=="contradicted":
            ids.update(check.get("actor_ids",[]))
            ids.update(check.get("state_ids",[]))
    equations=[r for r in (process or {}).get("equation_audit",{}).get("checks",[]) if r["status"]!="supported_by_samples" and r.get("repairable_by_motion",True)]
    for row in equations:
        ids.update(row["actor_ids"]);ids.update(row["state_ids"])
    joint_guidance=rigid_joint_repair_guidance(resolved_data if resolved_data is not None else raw,endpoint,inf)
    for row in joint_guidance:ids.update(row["affected_constraint_ids"])
    # Allow repairs to the upstream dependency chain of implicated derived states.
    changed=True
    while changed:
        before=len(ids)
        for state in raw.get("derived_state_variables",[]):
            if state.get("id") in ids:ids.update(state.get("inputs",[]))
        changed=len(ids)>before
    semantic=[r for r in (process or {}).get("semantic_mechanism_checks",[]) if r.get("diagnostics")]
    for r in semantic:
        ids.update(r.get("actor_ids",[]));ids.update(r.get("state_ids",[]))
    # Interface requests are explicit and audited independently; no mesh edits.
    return {"stage":"physical","ids":{g:[x["id"] for x in raw.get(g,[]) if x.get("id") in ids] for g in GROUPS},
            "allow_new":["state_variables","derived_state_variables","constraints","events"],
            "telemetry_indices":sorted(set(telemetry)),"scalars":[],"interfaces":True,
            "semantic_mechanism_repair_guidance":semantic,
            "equation_repair_guidance":equations,
            "conflicting_channel_writers":channel_conflicts,
            "component_mechanism_coverage":(process or {}).get("component_mechanism_coverage",{}),
            "ownership_repair_guidance":list(ownership_guidance),
            "rigid_joint_repair_guidance":joint_guidance,
            "guide_reference_repair_guidance":[d for d in causal.get("diagnostics",[]) if d.get("code") in ("moving_guide_reference","self_referential_bridge_endpoints")],
            "coincident_joint_repair_guidance":[d for d in causal.get("diagnostics",[]) if d.get("code","").startswith("coincident_joint_") or d.get("code")=="two_pin_body_requires_pose_review"],
            "hierarchy_repair_guidance":inf.get("hierarchy_induced_cycles",[]),
            "reparent_component_ids":sorted({x["component_id"] for x in inf.get("hierarchy_induced_cycles",[])}),
            "stationary_target_guidance":[{"constraint_id":d.get("constraint_id"),"target_component_id":d.get("target_component_id"),
                 "action":"Inspect varying upstream states, actual driver interfaces and transform inheritance. Repair the causal chain, not the residual alone. Preserve intended stationary supports and dwell phases; explain them if source-supported."}
                 for d in causal.get("diagnostics",[]) if d.get("code")=="stationary_constrained_component"]}

def cross_primitive_reference_blockers(raw,source,dest,ident,replacement):
    """Check existing typed readers before changing an execution-node kind.
    Preserve existing references rather than silently rewriting locked siblings.
    Other invalid siblings may still be repaired independently.
    """
    blocked=[]
    renamed=replacement["id"]!=ident
    def record(owner,field):
        blocked.append({"owner":owner,"field":field})
    for c in raw.get("constraints",[]):
        if not isinstance(c,dict) or (source=="constraints" and c.get("id")==ident):continue
        params=c.get("params") or {}
        if not isinstance(params,dict):continue
        if source=="constraints" and (dest!="constraints" or renamed) and ident in (c.get("depends_on") or []):record(c.get("id"),"depends_on")
        if source=="events" and (dest!="events" or renamed) and ident in (params.get("event_id"),params.get("gate_event_id")):record(c.get("id"),"event_id/gate_event_id")
    for e in raw.get("events",[]):
        if not isinstance(e,dict) or (source=="events" and e.get("id")==ident):continue
        params=e.get("effect_params") or {}
        if source=="constraints" and (dest!="constraints" or renamed or replacement.get("type")!="directed_transport") and isinstance(params,dict) and params.get("transport_id")==ident:record(e.get("id"),"transport_id")
        if dest=="derived_state_variables" and e.get("state_var_id")==ident and replacement.get("domain") is None and e.get("active_intervals"):record(e.get("id"),"state interval requires domain")
    for i,t in enumerate(raw.get("telemetry_targets",[])):
        if not isinstance(t,dict) or t.get("source_id")!=ident:continue
        if source in ("constraints","events") and (source!=dest or renamed):record("telemetry:"+str(i),"typed telemetry source")
        elif renamed:record("telemetry:"+str(i),"renamed state reference")
    if source in ("state_variables","derived_state_variables"):
        if renamed:
            for d in raw.get("derived_state_variables",[]):
                if isinstance(d,dict) and d.get("id")!=ident and ident in d.get("inputs",[]):record(d.get("id"),"derived inputs")
            for c in raw.get("constraints",[]):
                if not isinstance(c,dict):continue
                p=c.get("params") or {}
                if isinstance(p,dict) and (p.get("state_var_id")==ident or ident in p.get("inputs",[])):record(c.get("id"),"state input")
            for e in raw.get("events",[]):
                if isinstance(e,dict) and (e.get("state_var_id")==ident or ident in (e.get("predicate") or {}).get("inputs",[])):record(e.get("id"),"state input")
        # Both state collections are valid inputs, but a derived replacement
        # cannot read itself or unknown/non-state execution IDs.
        states={x.get("id") for g in ("state_variables","derived_state_variables") for x in raw.get(g,[]) if isinstance(x,dict)}-{ident}
        if dest=="derived_state_variables":
            for v in replacement.get("inputs",[]):
                if v not in states:record(ident,"unknown or self-referencing derived input")
            # Reject a cycle reachable through existing derived state inputs.
            edges={x.get("id"):x.get("inputs",[]) for x in raw.get("derived_state_variables",[]) if isinstance(x,dict)}
            todo=list(replacement.get("inputs",[]));seen=set()
            while todo:
                v=todo.pop()
                if v==ident:record(ident,"derived state cycle");break
                if v in seen:continue
                seen.add(v);todo.extend(edges.get(v,[]))
    return blocked

def primitive_repair_examples(scope):
    """Small schema-valid generic examples, never executable source fixtures."""
    families={r["action_family"] for r in scope.get("semantic_mechanism_repair_guidance",[]) if r.get("diagnostics")}
    if scope.get("semantic_repair_hints"):families.update(("deformation","articulation","transport"))
    examples={
      "deformation":[{"id":"example_deform","type":"spatial_expression","target_component_id":"example_part","params":{"inputs":["phase"],"expression":"-0.1*y*sin(2*pi*phase)","displacement_axis":[0,1,0],"max_displacement":0.2,"max_vertices":12000}}],
      "articulation":[{"id":"example_rotate","type":"driven_rotation","target_component_id":"example_part","params":{"state_var_id":"angle","axis":[0,0,1],"ratio":1,"offset":0}},
                      {"id":"example_translate","type":"guided_translation","target_component_id":"example_part","params":{"mode":"direct_state","guide_origin":"example_guide","target_anchor_id":"example_tip","guide_axis":[0,1,0],"guide_space":"origin_local","state_var_id":"phase","amplitude":0.2,"offset":0}}],
      "transport":[{"id":"example_flow","type":"directed_transport","target_component_id":"example_marker","params":{"waypoint_anchor_ids":["example_inlet","example_outlet"],"state_var_id":"phase","flow_rate":1,"rate_unit":"cycles_per_state_unit"}}]}
    chosen=[]
    for family,items in examples.items():
        if family in families or family=="articulation" and families&{"rotation","translation"}:
            chosen.extend(TypeAdapter(Constraint).validate_python(x).model_dump(mode="json") for x in items)
    return chosen

def _diagnosed_families(scope,target):
    return {r["action_family"] for r in scope.get("semantic_mechanism_repair_guidance",[]) if r.get("target_component_id")==target and any(d in r.get("diagnostics",[]) for d in ("missing_required_behavior_primitive","unimplemented_source_mechanism"))}

def _mechanism_compatible(actor,families):
    from .causal_diagnostics import signature
    channels=set(signature(actor));kind=actor.get("type")
    compatible={"deformation":bool(channels&{"scale","geometry.position"}),"articulation":bool(channels&{"position","rotation","geometry.position"}) and kind!="directed_transport","transport":kind=="directed_transport","rotation":"rotation" in channels,"translation":"position" in channels}
    return bool(families) and any(compatible.get(f,False) for f in families)

def infer_replacement_pairs(raw,patch_data,scope):
    """Infer only mutually unique, new, same-target diagnosed mechanism pairs.
    Never infer state renames, overwrite an existing ID or choose among alternatives.
    """
    from collections import Counter
    explicit=patch_data["replacement_ids"]
    used=set(explicit.values())|set(patch_data["consolidate_into"].values())
    existing={x.get("id") for g in REMOVALS for x in raw.get(g,[]) if isinstance(x,dict)}
    removed=[i for field in REMOVALS.values() for i in patch_data[field]]
    candidates={}
    for source in ("constraints","events"):
        for ident in patch_data[REMOVALS[source]]:
            if ident in explicit or ident in patch_data["consolidate_into"] or removed.count(ident)!=1 or ident not in scope["ids"].get(source,[]):continue
            if "retry_items" in scope and [source,ident] not in scope["retry_items"]:continue
            prior=[x for x in raw.get(source,[]) if isinstance(x,dict) and x.get("id")==ident]
            if len(prior)!=1:continue
            target=prior[0].get("target_component_id")
            if not target:continue
            families=_diagnosed_families(scope,target)
            # Legacy same-ID pair takes precedence over inference.
            if any(x["id"]==ident for x in patch_data["upsert_"+CROSS_GROUPS[source]]):continue
            choices=[x["id"] for g in ("constraints","events") for x in patch_data["upsert_"+g]
                     if x["id"] not in used|existing and x["id"] not in removed and x.get("target_component_id")==target and _mechanism_compatible(x,families)]
            candidates[ident]=choices
    counts=Counter(x for choices in candidates.values() for x in choices)
    inferred={i:xs[0] for i,xs in candidates.items() if len(xs)==1 and counts[xs[0]]==1}
    return inferred,candidates

def apply_patch(raw,patch,scope):
    """Return a copy and per-item hashes. Reject out-of-scope edits individually."""
    out=deepcopy(raw);edits=[];rejected=[];preserved=[]
    patch_data=patch.model_dump(mode="json")
    def reject(group,key,reason):rejected.append({"group":group,"id":key,"reason":reason})
    def allowed_retry(group,key):return "retry_items" not in scope or [group,key] in scope["retry_items"]
    consumed=set();cross_replacements=[]
    inferred,pair_candidates=infer_replacement_pairs(raw,patch_data,scope)
    pairs={**patch_data["replacement_ids"],**inferred}
    # Explicit mapping avoids guessing when several new actors target the same
    # component. Legacy same-ID cross-collection replacements remain valid.
    removed_ids=[i for field in REMOVALS.values() for i in patch_data[field]]
    for ident,choices in pair_candidates.items():
        if ident not in inferred:
            for g in ("constraints","events"):
                for x in patch_data["upsert_"+g]:
                    if x["id"] in choices:consumed.add((g,x["id"]))
    consolidations=[]
    for source,field in REMOVALS.items():
        for ident in patch_data[field]:
            if ident in patch_data["consolidate_into"]:
                # Explicit consolidation into an existing implicated writer.
                # No arbitrary deletion, no modification of a locked survivor.
                survivor=patch_data["consolidate_into"][ident]
                old=out.get(source,[]);matches=[i for i,x in enumerate(old) if isinstance(x,dict) and x.get("id")==ident]
                keep=[(g,x) for g in ("constraints","events") for x in out.get(g,[]) if isinstance(x,dict) and x.get("id")==survivor]
                conflicts=[r for r in scope.get("conflicting_channel_writers",[]) if set(r.get("writers",[]))=={ident,survivor}]
                reason=None
                if source not in ("constraints","events") or len(matches)!=1 or len(keep)!=1 or removed_ids.count(ident)!=1 or survivor in removed_ids or ident in pairs:reason="Invalid consolidation pair"
                elif not conflicts or ident not in scope["ids"].get(source,[]) or not allowed_retry(source,ident) or not patch.justification.strip():reason="Consolidation outside diagnosed writer conflict"
                elif any(x["id"] in (ident,survivor) for g in ("constraints","events") for x in patch_data["upsert_"+g]):reason="Consolidate only into an unchanged existing writer; update it separately"
                else:
                    from .causal_diagnostics import signature
                    prior=old[matches[0]];dest,existing_actor=keep[0]
                    from .coincident_joints import is_pin
                    if is_pin(prior):reason="Cannot consolidate away a positional joint"
                    elif prior.get("type")=="two_anchor_connection":reason="Cannot consolidate away a rigid/bridge constraint"
                    elif prior.get("target_component_id")!=existing_actor.get("target_component_id") or not set(signature(prior))<=set(signature(existing_actor)):reason="Surviving writer must preserve target and channels"
                    elif cross_primitive_reference_blockers(out,source,dest,ident,existing_actor):reason="Consolidation would invalidate existing references"
                if reason:
                    reject(source,ident,reason);continue
                prior=old.pop(matches[0])
                edits.append({"group":source,"id":ident,"operation":"consolidate_conflicting_writer","before_sha256":digest(prior),"after_sha256":digest(None)})
                consolidations.append({"removed_id":ident,"survivor_id":survivor,"justification":patch.justification})
                continue
            new_id=pairs.get(ident,ident)
            options=[(g,x) for g in (source,CROSS_GROUPS[source]) for x in patch_data["upsert_"+g] if x["id"]==new_id and (g!=source or new_id!=ident)]
            dest=options[0][0] if len(options)==1 else CROSS_GROUPS[source]
            paired=[x for g,x in options] if len(options)==1 else []
            for g,x in options:consumed.add((g,x["id"]))
            consumed.add((dest,new_id))
            old=out.get(source,[]);target=out.get(dest,[])
            matches=[i for i,x in enumerate(old) if isinstance(x,dict) and x.get("id")==ident] if isinstance(old,list) else []
            reason=None
            if removed_ids.count(ident)!=1 or len(paired)!=1 or len(matches)!=1 or (new_id!=ident and (new_id in removed_ids or list(pairs.values()).count(new_id)!=1)):reason="Atomic replacement requires one existing source and one uniquely paired valid destination item"
            elif ident not in scope["ids"].get(source,[]) or not allowed_retry(source,ident):reason="Removal outside diagnostic repair scope"
            elif not patch.justification.strip():reason="Cross-primitive replacement requires justification"
            elif not isinstance(target,list) or any(isinstance(x,dict) and x.get("id")==new_id for x in target):reason="Destination ID already exists"
            elif any(x["id"]==ident for x in patch_data["upsert_"+source]) or (dest!=source and ident in patch_data[REMOVALS[dest]]):reason="Conflicting removal/upsert operation"
            elif any(isinstance(x,dict) and x.get("id")==new_id for g in REMOVALS for x in out.get(g,[]) if not (g==source and new_id==ident)):reason="Execution ID already exists in another collection"
            elif source=="state_variables" and dest!="state_variables" and len(old)<=1:reason="Cannot remove the last independent clock state"
            elif len(target)>=next(m.max_length for m in BehaviorPatchProposal.model_fields["upsert_"+dest].metadata if hasattr(m,"max_length")):reason="Destination collection capacity exceeded"
            elif source in ("constraints","events") and old[matches[0]].get("target_component_id")!=paired[0].get("target_component_id"):reason="Replacement must preserve target component"
            if reason is None and source in ("constraints","events") and scope.get("semantic_mechanism_repair_guidance"):
                from .causal_diagnostics import signature
                families={r["action_family"] for r in scope["semantic_mechanism_repair_guidance"] if r.get("target_component_id")==paired[0].get("target_component_id") and any(d in r.get("diagnostics",[]) for d in ("missing_required_behavior_primitive","unimplemented_source_mechanism"))}
                channels=set(signature(paired[0]));kind=paired[0].get("type")
                compatible={"deformation":bool(channels&{"scale","geometry.position"}),"articulation":bool(channels&{"position","rotation","geometry.position"}) and kind!="directed_transport","transport":kind=="directed_transport","rotation":"rotation" in channels,"translation":"position" in channels}
                if families and not any(compatible.get(f,False) for f in families):reason="Replacement does not address diagnosed physical mechanism"
            if reason is None:
                from .coincident_joints import is_pin
                if source=="constraints" and is_pin(old[matches[0]]):reason="Retain the stable coincident joint identity"
            if reason is None:
                blockers=cross_primitive_reference_blockers(out,source,dest,ident,paired[0])
                if blockers:reason="Replacement would invalidate existing typed references: "+json.dumps(blockers,ensure_ascii=False)
            if reason is not None:
                reject(source,ident,reason);continue
            prior=old.pop(matches[0]);new=paired[0];out.setdefault(dest,[]).append(new)
            edits.extend([{"group":source,"id":ident,"operation":"remove_for_replacement","before_sha256":digest(prior),"after_sha256":digest(None)},
                          {"group":dest,"id":new_id,"operation":"atomic_replacement","before_sha256":digest(None),"after_sha256":digest(new)}])
            cross_replacements.append({"id":ident,"replacement_id":new_id,"pairing":"inferred_unique_target" if ident in inferred else "explicit_or_same_id","from_group":source,"to_group":dest,"before_sha256":digest(prior),"after_sha256":digest(new),"justification":patch.justification})
    for group in GROUPS:
        changes=[x for x in patch_data["upsert_"+group] if (group,x["id"]) not in consumed]
        if not changes:continue
        old=out.setdefault(group,[])
        if not isinstance(old,list):
            reject(group,None,"malformed collection cannot be merged safely");continue
        counts={}
        for item in changes:counts[item["id"]]=counts.get(item["id"],0)+1
        for item in changes:
            i=item["id"];matches=[n for n,x in enumerate(old) if isinstance(x,dict) and x.get("id")==i]
            if not allowed_retry(group,i):
                reject(group,i,"outside rejected-item retry scope");continue
            if counts[i]>1 or len(matches)>1:
                reject(group,i,"ambiguous duplicate ID");continue
            if matches:
                if i not in scope["ids"].get(group,[]):
                    reject(group,i,"outside diagnostic repair scope");continue
                prior=old[matches[0]]
                if group=="constraints":
                    from .coincident_joints import is_pin,pin_identity
                    if is_pin(prior) and (not is_pin(item) or pin_identity(prior)!=pin_identity(item)):
                        reject(group,i,"Preserve measured coincident joint identity");continue
                old[matches[0]]=item
            else:
                if group in REMOVALS and any(isinstance(x,dict) and x.get("id")==i for g in REMOVALS if g!=group for x in out.get(g,[])):
                    reject(group,i,"Existing execution ID in another collection requires an atomic replacement");continue
                if group not in scope["allow_new"] or (scope["stage"]=="physical" and not patch.justification.strip()):
                    reject(group,i,"addition outside repair scope or missing justification");continue
                prior=None;old.append(item)
            edits.append({"group":group,"id":i,"before_sha256":digest(prior),"after_sha256":digest(item)})
    telemetry=out.setdefault("telemetry_targets",[])
    seen=set()
    for edit in patch_data["upsert_telemetry_targets"]:
        i=edit["index"]
        if not allowed_retry("telemetry_targets",i) or i in seen or not isinstance(telemetry,list) or i not in scope["telemetry_indices"] or i>=len(telemetry):
            reject("telemetry_targets",i,"invalid or out-of-scope index");continue
        seen.add(i);prior=telemetry[i];telemetry[i]=edit["value"]
        edits.append({"group":"telemetry_targets","id":i,"before_sha256":digest(prior),"after_sha256":digest(edit["value"])})
    for key in SCALARS:
        if patch_data[key] is not None:
            if key not in scope["scalars"] or not allowed_retry(key,key):reject(key,key,"outside repair scope")
            else:
                prior=out.get(key);out[key]=patch_data[key]
                edits.append({"group":key,"id":key,"before_sha256":digest(prior),"after_sha256":digest(out[key])})
    for group,key in (("new_anchors","id"),("ownership_transfers","anchor_id"),("reparent_requests","component_id")):
        additions=patch_data["proposed_spatial_interfaces"][group]
        if not additions:continue
        if not scope["interfaces"]:
            reject(group,None,"interface changes not permitted in this schema repair");continue
        interfaces=out.setdefault("proposed_spatial_interfaces",{})
        if not isinstance(interfaces,dict):
            reject(group,None,"malformed interface collection");continue
        seq=interfaces.setdefault(group,[])
        if not isinstance(seq,list):
            reject(group,None,"malformed interface list");continue
        for item in additions:
            i=item[key];matches=[n for n,x in enumerate(seq) if isinstance(x,dict) and x.get(key)==i]
            if not allowed_retry(group,i):
                reject(group,i,"outside rejected-item retry scope");continue
            if group=="reparent_requests" and scope["stage"]=="physical" and i not in scope.get("reparent_component_ids",[]):
                reject(group,i,"reparent not implicated by hierarchy diagnostics");continue
            if len(matches)>1:
                reject(group,i,"duplicate prior interface requests");continue
            prior=seq[matches[0]] if matches else None
            if matches:seq[matches[0]]=item
            else:seq.append(item)
            edits.append({"group":group,"id":i,"before_sha256":digest(prior),"after_sha256":digest(item)})
    touched={(e["group"],e["id"]) for e in edits}
    for group in GROUPS:
        old=raw.get(group,[]);new=out.get(group,[])
        if not isinstance(old,list) or not isinstance(new,list):continue
        for x in old:
            if not isinstance(x,dict) or (group,x.get("id")) in touched:continue
            matches=[y for y in new if isinstance(y,dict) and y.get("id")==x.get("id")]
            if len(matches)==1:
                if digest(x)!=digest(matches[0]):raise AssertionError("Unrequested item changed")
                preserved.append({"group":group,"id":x.get("id"),"sha256":digest(x)})
    return out,{"scope":scope,"edits":edits,"cross_primitive_replacements":cross_replacements,"inferred_replacement_pairs":inferred,"replacement_pair_candidates":pair_candidates,"writer_consolidations":consolidations,"rejected":rejected,"preserved":preserved,"before_sha256":digest(raw),"after_sha256":digest(out),
                "preservation":"canonical JSON item hashes; not original source whitespace"}

def apply_atomic_patch(raw,patch,scope,validation_rejected=()):
    """Live replace-or-rollback transaction around the historical item merger.

    A removal-bearing proposal is one transaction, including its additions,
    interface requests and sibling edits. The legacy merger remains available
    for historical replay compatibility. No rejected removal may leave an
    intended replacement behind; malformed removal envelopes also roll back.
    """
    proposed={(g,i) for g,f in REMOVALS.items() for i in getattr(patch,f)}
    invalid_removals=[r for r in validation_rejected if (r.get("path") or [None])[0] in REMOVALS.values()]
    out,audit=apply_patch(raw,patch,scope)
    rejected_removals=[r for r in audit["rejected"] if (r["group"],r["id"]) in proposed]
    removed={(e["group"],e["id"]) for e in audit["edits"] if e.get("operation") in ("remove_for_replacement","consolidate_conflicting_writer")}
    missing=proposed-removed
    # For removal-bearing patches even a partially invalid sibling could
    # be the complementary operation. Never commit an incomplete transaction.
    reject=bool(missing or invalid_removals or (proposed and (audit["rejected"] or validation_rejected)))
    audit["atomic_replacement_transaction"]={"committed":not reject,"requested_removals":sorted(proposed),
        "uncommitted_removals":sorted(missing),"rejected_removals":rejected_removals,
        "schema_rejected":list(validation_rejected),"scope":"whole removal-bearing proposal"}
    if reject:
        audit["rolled_back_edits"]=audit["edits"]
        audit["edits"]=[]
        audit["attempted_after_sha256"]=audit["after_sha256"]
        audit["after_sha256"]=digest(raw)
        return deepcopy(raw),audit
    return out,audit


def normalize_telemetry(raw,component_ids):
    """Keep the plan intact except uniquely resolved probe references."""
    from .telemetry_bindings import resolve_telemetry
    out,records,_=resolve_telemetry(raw,component_ids)
    return out,records

def motion_only_scope(raw,scope,coverage):
    """Target active, source-identified omissions while prohibiting graph edits."""
    scoped=deepcopy(scope)
    scoped["interfaces"]=False
    scoped["reparent_component_ids"]=[]
    gaps=[r for r in coverage.get("component_mechanism_coverage",{}).get("diagnostics",[]) if r.get("status")=="active_omitted" and (r.get("disposition") or {}).get("status")=="active"]
    affected={r["component_id"] for r in gaps}
    ids=set()
    for g in ("constraints","events"):
        for actor in raw.get(g,[]):
            if actor.get("target_component_id") in affected:
                scoped["ids"].setdefault(g,[])
                if actor["id"] not in scoped["ids"][g]:scoped["ids"][g].append(actor["id"])
                ids.update(x for x in [actor.get("state_var_id"),actor.get("params",{}).get("state_var_id"),*actor.get("params",{}).get("inputs",[])] if x)
    changed=True
    while changed:
        n=len(ids)
        for state in raw.get("derived_state_variables",[]):
            if state["id"] in ids:ids.update(state.get("inputs",[]))
        changed=len(ids)>n
    for g in ("state_variables","derived_state_variables"):
        scoped["ids"][g]=list(dict.fromkeys(scoped["ids"].get(g,[])+[s["id"] for s in raw.get(g,[]) if s["id"] in ids]))
    scoped["source_active_actor_review_guidance"]=gaps
    return scoped
