"""Localized, auditable behavior patching. No automatic physical inference."""
from copy import deepcopy
from hashlib import sha256
import json
from typing import Literal
from pydantic import Field, TypeAdapter, ValidationError
from .structural_scene3d import Strict
from .physical_behavior import StateVariable, DerivedState, Anchor, Constraint, Event, TelemetryTarget
from .spatial_interfaces import SpatialInterfaces, NewAnchor, OwnershipTransfer

class TelemetryEdit(Strict):
    index: int=Field(ge=0,le=128)
    value: TelemetryTarget

class BehaviorPatchProposal(Strict):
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
ITEM_TYPES={"upsert_state_variables":StateVariable,"upsert_derived_state_variables":DerivedState,
            "upsert_constraints":Constraint,"upsert_events":Event,"upsert_anchors":Anchor,"upsert_telemetry_targets":TelemetryEdit}
INTERFACE_TYPES={"new_anchors":NewAnchor,"ownership_transfers":OwnershipTransfer}
def operation_id(group,item):
    if not isinstance(item,dict):return None
    key="index" if group=="telemetry_targets" else "anchor_id" if group=="ownership_transfers" else "id"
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
            if item.get("type")=="two_anchor_connection":
                row["hint"]="Choose distinct target-local functional endpoints with nonzero separation. Inspect actual assembled local_bounds and source geometry; bounds alone do not identify joints. Preserve justified length and dependencies."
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
    known=set(ITEM_TYPES)|{"proposed_spatial_interfaces","justification",*SCALARS}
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

def physical_scope(raw,diagnostics,endpoint,causal,reconciliation,ownership_guidance=(),process=None):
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
    for item in inf.get("multiple_writers",[]):
        if item.get("ordered"):continue
        # Different inference versions expose writer IDs in different fields.
        for key in ("writer_ids","constraint_ids","writers"):
            ids.update(x if isinstance(x,str) else x.get("constraint_id") for x in item.get(key,[]) if isinstance(x,(str,dict)))
    for item in diagnostics.get("event_intervals",[]):
        if item.get("status")!="reachable":ids.add(item.get("event_id"))
    for item in endpoint.get("diagnostics",[])+endpoint.get("sampled",{}).get("diagnostics",[])+causal.get("diagnostics",[]):
        for k in ("constraint_id","state_id","event_id","from","to"):ids.add(item.get(k))
        ids.add((item.get("length_source") or {}).get("constraint_id"))
        if item.get("code") in ("negligible_motion_propagation","low_guide_axis_projection"):
            ids.update(item.get("upstream_driver_constraint_ids",[]))
    for check in (process or {}).get("checks",[]):
        if check.get("status")=="contradicted":
            ids.update(check.get("actor_ids",[]))
            ids.update(check.get("state_ids",[]))
    # Interface requests are explicit and audited independently; no mesh edits.
    return {"stage":"physical","ids":{g:[x["id"] for x in raw.get(g,[]) if x.get("id") in ids] for g in GROUPS},
            "allow_new":["state_variables","derived_state_variables","constraints","events"],
            "telemetry_indices":sorted(set(telemetry)),"scalars":[],"interfaces":True,
            "ownership_repair_guidance":list(ownership_guidance),
            "stationary_target_guidance":[{"constraint_id":d.get("constraint_id"),"target_component_id":d.get("target_component_id"),
                 "action":"Inspect varying upstream states, actual driver interfaces and transform inheritance. Repair the causal chain, not the residual alone. Preserve intended stationary supports and dwell phases; explain them if source-supported."}
                 for d in causal.get("diagnostics",[]) if d.get("code")=="stationary_constrained_component"]}

def apply_patch(raw,patch,scope):
    """Return a copy and per-item hashes. Reject out-of-scope edits individually."""
    out=deepcopy(raw);edits=[];rejected=[];preserved=[]
    patch_data=patch.model_dump(mode="json")
    def reject(group,key,reason):rejected.append({"group":group,"id":key,"reason":reason})
    def allowed_retry(group,key):return "retry_items" not in scope or [group,key] in scope["retry_items"]
    for group in GROUPS:
        changes=patch_data["upsert_"+group]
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
                prior=old[matches[0]];old[matches[0]]=item
            else:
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
    for group,key in (("new_anchors","id"),("ownership_transfers","anchor_id")):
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
    return out,{"scope":scope,"edits":edits,"rejected":rejected,"preserved":preserved,"before_sha256":digest(raw),"after_sha256":digest(out),
                "preservation":"canonical JSON item hashes; not original source whitespace"}

def normalize_telemetry(raw,component_ids):
    """Normalize angular displacement only when source state has exactly one driver."""
    out=deepcopy(raw);records=[]
    states={x["id"] for x in out.get("state_variables",[])+out.get("derived_state_variables",[])}
    rotations=[c for c in out.get("constraints",[]) if c.get("type")=="driven_rotation"]
    valid=set(component_ids)|{c["id"] for c in rotations}
    for i,t in enumerate(out.get("telemetry_targets",[])):
        source=t["source_id"]
        if t["metric"]!="angular_displacement" or source in valid or source not in states:continue
        matches=[c["id"] for c in rotations if c["params"].get("state_var_id")==source]
        if len(matches)==1:
            t["source_id"]=matches[0]
            records.append({"index":i,"status":"normalized_unique_rotation_driver","before":source,"after":matches[0]})
        else:records.append({"index":i,"status":"ambiguous_or_missing_rotation_driver","before":source,"candidate_ids":matches})
    return out,records
