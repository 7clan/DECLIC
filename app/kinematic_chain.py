"""Separate, bounded repair of diagnosed anchor ownership inversions.

This pass cannot replace meshes, add physical parts, alter a clock or change
link dimensions. Candidate transfers are source-reviewed hypotheses.
"""
from copy import deepcopy
import math
from pydantic import Field
from .structural_scene3d import Strict, anchor_inventory
from .physical_behavior import Id, behavior_diagnostics
from .spatial_interfaces import BehaviorProposal, OwnershipTransfer, ReparentRequest, SpatialInterfaces, reconcile
from .behavior_patch import ownership_repair_guidance
from .causal_diagnostics import EPS, channel_delta, signature
from .candidate_selection import motion_only_selection

class ChainTransfer(OwnershipTransfer):
    source_page: int
    source_location: str=Field(min_length=1,max_length=300)

class ChainDependencies(Strict):
    constraint_id: Id
    depends_on: list[Id]=Field(default_factory=list,max_length=96)

class KinematicChainPatch(Strict):
    transfers: list[ChainTransfer]=Field(default_factory=list,max_length=16)
    dependency_edits: list[ChainDependencies]=Field(default_factory=list,max_length=48)
    reparent_requests: list[ReparentRequest]=Field(default_factory=list,max_length=16)
    limitations: list[str]=Field(default_factory=list,max_length=16)

def chain_scope(data,inference,causal,frames,parents):
    flags=[d for d in causal.get("diagnostics",[]) if d.get("code") in ("blocked_by_ownership_inversion","cyclic_anchor_ownership") and d.get("anchor_id")]
    affected={(d["anchor_id"],d.get("constraint_id")) for d in flags}
    guidance=[g for g in ownership_repair_guidance(data,inference,frames,parents) if (g["anchor_id"],g["constraint_id"]) in affected]
    actors={c["id"]:c for c in data.get("constraints",[])}
    stationary={d.get("constraint_id") for d in causal.get("diagnostics",[]) if d.get("code")=="stationary_constrained_component"}
    ids=set();followers={};owners={}
    for g in guidance:
        ids.update(g["cycle_constraint_ids"]);ids.update(g["anchor_reader_ids"])
        choices=[c for c in g["driver_candidates"] if "transfer_request" in c and not c.get("measurement_error") and c.get("off_axis_local") is not False]
        owners[g["anchor_id"]]=choices
        for i in g["cycle_constraint_ids"]:
            c=actors.get(i)
            if not c or i not in stationary:continue
            channels=sorted(set(signature(c))&{"position","rotation","geometry.position"})
            if channels:followers[c["target_component_id"]]={"constraint_id":i,"channels":channels}
    reparent=sorted({x["component_id"] for x in inference.get("hierarchy_induced_cycles",[]) if set(x.get("cycle_constraint_ids",[]))&ids})
    return {"eligible":bool(guidance and followers and any(owners.values())),"guidance":guidance,"driver_candidates":owners,
            "follower_targets":followers,"constraint_ids":sorted(ids&set(actors)),"reparent_component_ids":reparent,
            "note":"Only diagnosed transfers and affected dependency/hierarchy edits. No arbitrary source interpretation or automatic driver choice."}

def apply_chain_patch(graph,behavior,patch,scope,frames,pages):
    """Atomic narrow patch. A failed request leaves the baseline untouched."""
    if not scope["eligible"] or not patch.transfers:raise ValueError("No eligible diagnosed transfer")
    raw=behavior.model_dump(mode="json")
    old=deepcopy(raw);actors={c["id"]:c for c in raw["constraints"]}
    requests=[];seen=set()
    for t in patch.transfers:
        aid=t.anchor_id
        if aid in seen or t.source_page not in pages or not t.source_location.strip() or not t.justification.strip():raise ValueError("Duplicate or ungrounded transfer")
        seen.add(aid)
        allowed=scope["driver_candidates"].get(aid,[])
        if not any(c["transfer_request"]=={"anchor_id":aid,"from_component_id":t.from_component_id,"to_component_id":t.to_component_id} for c in allowed):
            raise ValueError("Transfer not in diagnosed independent driver scope")
        requests.append(OwnershipTransfer.model_validate(t.model_dump(exclude={"source_page","source_location"})))
    seen_edits=set()
    for e in patch.dependency_edits:
        if e.constraint_id in seen_edits or e.constraint_id not in scope["constraint_ids"] or e.constraint_id not in actors:raise ValueError("Unrelated or duplicate dependency edit")
        seen_edits.add(e.constraint_id)
        c=actors[e.constraint_id]
        # Preserve explicit dependencies outside the diagnosed cycle.
        if not (set(c.get("depends_on",[]))-set(scope["constraint_ids"]))<=set(e.depends_on):raise ValueError("Independent driver dependency removed")
        c["depends_on"]=e.depends_on
    if len({r.component_id for r in patch.reparent_requests})!=len(patch.reparent_requests) or any(r.component_id not in scope["reparent_component_ids"] for r in patch.reparent_requests):
        raise ValueError("Unrelated hierarchy edit")
    proposal=BehaviorProposal.model_validate({**raw,"proposed_spatial_interfaces":SpatialInterfaces(ownership_transfers=requests,reparent_requests=patch.reparent_requests).model_dump(mode="json")})
    merged,resolved,audit=reconcile(graph,proposal,frames)
    if audit["unapplied"] or audit["applied"]!=len(requests)+len(patch.reparent_requests) or not audit["mesh_geometry_unchanged"] or audit["requires_review"]:raise ValueError("Transfer reconciliation incomplete")
    a,b={x["id"]:x for x in anchor_inventory(graph)},{x["id"]:x for x in anchor_inventory(merged)}
    if set(a)!=set(b) or any(a[k]!=b[k] for k in a if k not in seen):raise ValueError("Unrelated anchor changed")
    allowed_parents={r.component_id for r in patch.reparent_requests}
    before=graph.model_dump(mode="json");after=merged.model_dump(mode="json")
    def frozen(g):
        g=deepcopy(g)
        for p in g["parts"]:
            p["named_anchors"]=[x for x in p["named_anchors"] if x["id"] not in seen]
            if p["id"] in allowed_parents:
                for k in ("parent_id","local_offset","rotation","attachment"):p.pop(k,None)
        return g
    if frozen(before)!=frozen(after):raise ValueError("Unrelated construction fields changed")
    resolved_raw=resolved.model_dump(mode="json")
    def locked(d):
        d=deepcopy(d);d.pop("anchors",None)
        for c in d["constraints"]:
            if c["id"] in seen_edits:c.pop("depends_on",None)
        return d
    if locked(old)!=locked(resolved_raw):raise ValueError("Unrelated physics fields changed")
    audit["source_transfer_evidence"]=[x.model_dump(mode="json") for x in patch.transfers]
    audit["outside_mesh_bound_warnings"]=[r for r in audit["requests"] if r.get("spatial_classification")=="outside_with_justification"]
    audit["scope_preserved"]=True
    return merged,resolved,audit

def downstream_motion_gain(scope,old_frames,new_frames,old_causal,new_causal,transferred,threshold=1e-5):
    """Require repeated sampled spatial motion AND an independent upstream
    counterfactual response, never visibility changes or merely zero residuals.
    """
    reasons=[];rows=[]
    def complete(frames):
        return len(frames)==81 and all(abs(f.get("progress",-1)-i/80)<1e-6 for i,f in enumerate(frames))
    if not complete(old_frames) or not complete(new_frames):
        return {"passed":False,"reasons":["Incomplete 81-phase measurements"],"followers":[]}
    def excursions(frames,cid,channels):
        samples=[f.get("components",{}).get(cid,{}) for f in frames]
        return {ch:max(ds) if len(ds)==81 and all(d is not None and math.isfinite(d) for d in ds) else None
                for ch in channels for ds in [[channel_delta(samples[0],s,ch) for s in samples]]}
    drivers=set()
    for aid,owner in transferred.items():
        matches=[c for c in scope["driver_candidates"].get(aid,[]) if c["transfer_request"]["to_component_id"]==owner]
        if not matches:reasons.append("Unknown transferred driver: "+aid)
        drivers.update(c["constraint_id"] for c in matches)
    upstream_states={p["source_id"] for p in old_causal.get("counterfactual_probes",[]) if p.get("source_kind")=="state" and any(any(abs(v)>threshold for v in p.get("target_responses",{}).get(d,{}).values()) for d in drivers)}
    probes=[p for p in new_causal.get("counterfactual_probes",[]) if p.get("source_kind")=="state" and p.get("source_id") in upstream_states and any(any(abs(v)>threshold for v in p.get("target_responses",{}).get(d,{}).values()) for d in drivers)]
    for cid,target in scope["follower_targets"].items():
        channels=target["channels"];a=excursions(old_frames,cid,channels);b=excursions(new_frames,cid,channels)
        improved=[ch for ch in channels if a[ch] is not None and b[ch] is not None and b[ch]>max(threshold,a[ch]+threshold)]
        responsive=[p for p in probes if any(abs(p.get("deltas",{}).get(cid,{}).get(ch,0))>threshold for ch in improved)]
        rows.append({"component_id":cid,"constraint_id":target["constraint_id"],"before":a,"after":b,"improved_channels":improved,"upstream_response_count":len(responsive)})
        if not improved or not responsive:reasons.append("No measured downstream causal gain: "+cid)
    for aid in transferred:
        pos=[f.get("anchor_positions",{}).get(aid) for f in new_frames]
        if any(x is None for x in pos) or max(math.dist(pos[0],x) for x in pos)<=threshold:reasons.append("Transferred anchor remains stationary or unmeasured: "+aid)
    blocked=[d for d in new_causal.get("diagnostics",[]) if d.get("code") in ("blocked_by_ownership_inversion","cyclic_anchor_ownership","unresolved_dependency_preview")]
    if blocked:reasons.append("Ownership or dependency blocker remains")
    if not rows:reasons.append("No diagnosed follower measurements")
    return {"passed":not reasons,"reasons":reasons,"followers":rows,"transferred_anchors":dict(transferred),"upstream_state_ids":sorted(upstream_states),"threshold_scene_units_or_radians":threshold,"scientific_certification":False}

def select_chain_candidate(old_score,new_score,old_coverage,new_coverage,scope_preserved,rest_preserved,gain):
    decision=motion_only_selection(old_score,new_score,old_coverage,new_coverage,scope_preserved and rest_preserved)
    reasons=decision["reasons"]+gain["reasons"]
    if not gain["passed"] and not gain["reasons"]:reasons.append("Downstream gain not verified")
    return {"selected":not reasons,"reasons":reasons,"scope_preserved":scope_preserved,"rest_pose_preserved":rest_preserved,"downstream_motion_gain":gain,"scientific_certification":False}
