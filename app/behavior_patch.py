"""Localized, auditable behavior patching. No automatic physical inference."""
from copy import deepcopy
from hashlib import sha256
import json
from typing import Literal
from pydantic import Field
from .structural_scene3d import Strict
from .physical_behavior import StateVariable, DerivedState, Anchor, Constraint, Event, TelemetryTarget
from .spatial_interfaces import SpatialInterfaces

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

def physical_scope(raw,diagnostics,endpoint,causal,reconciliation):
    ids=set()
    telemetry=[]
    for u in diagnostics.get("unresolved_bindings",[]):
        if u["owner"]=="telemetry":
            telemetry.extend(i for i,t in enumerate(raw.get("telemetry_targets",[])) if t.get("metric")==u["field"] and t.get("source_id")==u["value"])
        else:ids.add(u["owner"])
    inf=diagnostics.get("dependency_inference",{})
    for cycle in inf.get("dependency_cycles",[]):ids.update(cycle.get("cycle_constraint_ids",[]))
    for item in inf.get("ownership_inversions",[]):ids.add(item.get("constraint_id"))
    for item in inf.get("multiple_writers",[]):
        # Different inference versions expose writer IDs in different fields.
        for key in ("writer_ids","constraint_ids","writers"):
            ids.update(x if isinstance(x,str) else x.get("constraint_id") for x in item.get(key,[]) if isinstance(x,(str,dict)))
    for item in diagnostics.get("event_intervals",[]):
        if item.get("status")!="reachable":ids.add(item.get("event_id"))
    for item in endpoint.get("diagnostics",[])+endpoint.get("sampled",{}).get("diagnostics",[])+causal.get("diagnostics",[]):
        for k in ("constraint_id","state_id","event_id","from","to"):ids.add(item.get(k))
        ids.add((item.get("length_source") or {}).get("constraint_id"))
    # Interface requests are explicit and audited independently; no mesh edits.
    return {"stage":"physical","ids":{g:[x["id"] for x in raw.get(g,[]) if x.get("id") in ids] for g in GROUPS},
            "allow_new":["state_variables","derived_state_variables","constraints","events"],
            "telemetry_indices":sorted(set(telemetry)),"scalars":[],"interfaces":True}

def apply_patch(raw,patch,scope):
    """Return a copy and per-item hashes. Reject out-of-scope edits individually."""
    out=deepcopy(raw);edits=[];rejected=[];preserved=[]
    patch_data=patch.model_dump(mode="json")
    def reject(group,key,reason):rejected.append({"group":group,"id":key,"reason":reason})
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
        if i in seen or not isinstance(telemetry,list) or i not in scope["telemetry_indices"] or i>=len(telemetry):
            reject("telemetry_targets",i,"invalid or out-of-scope index");continue
        seen.add(i);prior=telemetry[i];telemetry[i]=edit["value"]
        edits.append({"group":"telemetry_targets","id":i,"before_sha256":digest(prior),"after_sha256":digest(edit["value"])})
    for key in SCALARS:
        if patch_data[key] is not None:
            if key not in scope["scalars"]:reject(key,key,"outside repair scope")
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
