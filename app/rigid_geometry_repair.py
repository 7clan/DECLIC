"""Source-reviewed, scoped dimensional repair of measured rigid connectors.

The required length is a locked simulation constraint, not a calibrated PDF
dimension. AABB span is a necessary geometric check, not surface-contact proof.
"""
from copy import deepcopy
import math
import numpy as np
from pydantic import Field
from .structural_scene3d import Strict, Shape, Vec, Graph, anchor_inventory
from .physical_behavior import Id, PhysicalBehaviorModel
from .endpoint_consistency import ABS_TOL, REL_TOL, tolerance, compare_residuals
from .spatial_interfaces import matrix, point, verify_rest_frames
from .causal_diagnostics import channel_delta
from .candidate_selection import choose_combined_variant

class EndpointAnchorEdit(Strict):
    anchor_id: Id
    local_point: Vec

class RigidGeometryEdit(Strict):
    constraint_id: Id
    component_id: Id
    shapes: list[Shape]=Field(min_length=1,max_length=32)
    local_endpoint_a: Vec
    local_endpoint_b: Vec
    endpoint_anchor_edits: list[EndpointAnchorEdit]=Field(default_factory=list,max_length=16)
    source_page: int
    source_location: str=Field(min_length=1,max_length=300)
    justification: str=Field(min_length=1,max_length=1500)

class RigidGeometryPatch(Strict):
    edits: list[RigidGeometryEdit]=Field(default_factory=list,max_length=16)
    limitations: list[str]=Field(default_factory=list,max_length=16)

def geometry_repair_scope(graph,behavior,endpoint,frames,guidance):
    data=behavior.model_dump(mode="json")
    parts={p.id:p for p in graph.parts}
    constraints={c["id"]:c for c in data["constraints"]}
    rest={f["id"]:f for f in frames}
    sampled={r["constraint_id"]:r["metrics"] for r in endpoint.get("sampled",{}).get("connections",[])}
    routed={r["constraint_id"]:r for r in guidance}
    rows=[];excluded=[]
    for r in endpoint.get("connections",[]):
        cid=r["constraint_id"];target=r["target_component_id"];part=parts.get(target)
        if r.get("stretch_mode")!="rigid" or cid not in routed:continue
        reasons=[];lengths=[x["length"] for x in r.get("declared_lengths",[])]
        required=max(lengths,default=0.)
        span=r.get("world_endpoint_span");bound=r.get("projected_aabb_span_upper_bound")
        if not lengths or not math.isfinite(required) or required<=ABS_TOL or any(abs(v-required)>tolerance(required) for v in lengths):reasons.append("Missing or conflicting locked length sources")
        if not all(isinstance(v,(int,float)) and math.isfinite(v) for v in (span,bound)):reasons.append("Unmeasured rest geometry")
        metrics=sampled.get(cid,{})
        measured=all(metrics.get(k,{}).get("samples")==81 and isinstance(metrics[k].get("peak_relative"),(int,float)) and math.isfinite(metrics[k]["peak_relative"]) for k in ("joint_separation_a","joint_separation_b","length_residual"))
        if not measured or endpoint.get("sampled",{}).get("sample_count")!=81:reasons.append("Incomplete rigid telemetry")
        elif max(metrics[k]["peak_relative"] for k in ("joint_separation_a","joint_separation_b"))<=REL_TOL:reasons.append("No sampled joint separation failure")
        if not reasons and not (required-bound>tolerance(required) or required-span>tolerance(required) or max(r.get("endpoint_axial_outside_aabb",[0]))>tolerance(required)):reasons.append("No measured dimension or endpoint shortfall")
        if part is None or part.helper or not part.shapes or part.module_code.strip():reasons.append("Requires separately reviewed procedural or missing geometry")
        if target not in rest or cid not in constraints:reasons.append("Missing assembled connector")
        if sum(c["type"]=="two_anchor_connection" and c["target_component_id"]==target for c in constraints.values())!=1:reasons.append("Multiple bridge definitions on same connector need coupled review")
        if reasons:excluded.append({"constraint_id":cid,"component_id":target,"reasons":reasons});continue
        # Only a named anchor already coincident with a declared bridge endpoint
        # may move with that endpoint. Unrelated/ambiguous connector anchors lock.
        anchor_edits={a.id:i for a in part.named_anchors for i,q in enumerate(r["local_endpoints"]) if math.dist(a.local_point,q)<=ABS_TOL}
        rows.append({"constraint_id":cid,"component_id":target,"required_length":required,"rest_connection":r,"sampled_metrics":metrics,"length_sources":r["declared_lengths"],"editable_endpoint_anchors":anchor_edits,"rest_frame":rest[target],"part":part.model_dump(mode="json"),"guidance":routed[cid]})
    return {"eligible":bool(rows),"targets":rows,"excluded":excluded,"relative_tolerance":REL_TOL,"scientific_certification":False}

def apply_geometry_patch(graph,behavior,patch,scope,pages):
    """Atomic narrow patch: only dimensions, offsets and identified endpoints."""
    if not scope["eligible"] or not patch.edits:raise ValueError("No eligible dimensional repair")
    targets={r["constraint_id"]:r for r in scope["targets"]}
    g=graph.model_dump(mode="json");b=behavior.model_dump(mode="json")
    parts={p["id"]:p for p in g["parts"]};constraints={c["id"]:c for c in b["constraints"]}
    edits=[];seen=set();changed=set()
    for e in patch.edits:
        row=targets.get(e.constraint_id)
        if row is None or e.component_id!=row["component_id"] or e.constraint_id in seen or e.component_id in changed:raise ValueError("Unscoped or duplicate connector edit")
        if e.source_page not in pages or not e.source_location.strip() or not e.justification.strip():raise ValueError("Missing source-linked repair justification")
        seen.add(e.constraint_id);changed.add(e.component_id)
        part=parts[e.component_id];old=deepcopy(part)
        new_shapes=[s.model_dump(mode="json") for s in e.shapes]
        if len(new_shapes)!=len(old["shapes"]):raise ValueError("Shape count changed")
        allowed={"size","radius","height","inner_radius","tube_radius","offset"}
        for a,z in zip(old["shapes"],new_shapes):
            if {k:v for k,v in a.items() if k not in allowed}!={k:v for k,v in z.items() if k not in allowed}:raise ValueError("Shape kind, rotation or appearance changed")
        c=constraints[e.constraint_id];params=c["params"]
        old_points=[params["local_endpoint_a"],params["local_endpoint_b"]]
        new_points=[list(e.local_endpoint_a),list(e.local_endpoint_b)]
        m=matrix(row["rest_frame"])
        old_vector=np.asarray(point(m,old_points[1]))-np.asarray(point(m,old_points[0]))
        new_vector=np.asarray(point(m,new_points[1]))-np.asarray(point(m,new_points[0]))
        span=float(np.linalg.norm(new_vector));required=row["required_length"]
        if abs(span-required)>tolerance(required):raise ValueError("Proposed endpoints do not match locked required length")
        if np.linalg.norm(old_vector)<=ABS_TOL or float(np.dot(old_vector,new_vector))/(float(np.linalg.norm(old_vector))*span)<1-1e-7:raise ValueError("Endpoint order or connector axis changed")
        named={a["id"]:a for a in part["named_anchors"]};anchor_seen=set()
        for a in e.endpoint_anchor_edits:
            if a.anchor_id in anchor_seen or a.anchor_id not in row["editable_endpoint_anchors"]:raise ValueError("Unrelated or ambiguous endpoint anchor edit")
            anchor_seen.add(a.anchor_id)
            if math.dist(a.local_point,new_points[row["editable_endpoint_anchors"][a.anchor_id]])>ABS_TOL:raise ValueError("Named endpoint anchor does not match repaired endpoint")
            named[a.anchor_id]["local_point"]=list(a.local_point)
        # Identified endpoints must stay coincident even if the proposal omits
        # their named-anchor edit. Do not silently relocate anything else.
        for aid,i in row["editable_endpoint_anchors"].items():
            if math.dist(named[aid]["local_point"],new_points[i])>ABS_TOL:raise ValueError("Named endpoint anchor edit omitted")
        part["shapes"]=new_shapes
        params["local_endpoint_a"],params["local_endpoint_b"]=new_points
        edits.append({"constraint_id":e.constraint_id,"component_id":e.component_id,"before_part":old,"after_part":deepcopy(part),"before_endpoints":old_points,"after_endpoints":new_points,"locked_length":required,"predicted_world_endpoint_span":span,"source_page":e.source_page,"source_location":e.source_location,"justification":e.justification})
    merged=Graph.model_validate(g)
    b["anchors"]=anchor_inventory(merged)
    resolved=PhysicalBehaviorModel.model_validate(b)
    return merged,resolved,{"scope_preserved":True,"edited_component_ids":sorted(changed),"edits":edits,"scientific_certification":False}

def geometry_rest_verification(before,after,endpoint,scope,edited):
    """Measured renderer evidence. All rest transforms stay frozen."""
    checked=verify_rest_frames(before,after);changed=set(edited)
    reasons=[]
    for row in checked["components"]:
        if not row["pose_preserved"] or (row["component_id"] not in changed and not row["bounds_preserved"]):reasons.append("Unrelated rest geometry or pose changed: "+row["component_id"])
    rest={r["id"]:r for r in after}
    measured={r["constraint_id"]:r for r in endpoint.get("connections",[])}
    checks=[]
    for target in scope["targets"]:
        if target["component_id"] not in changed:continue
        cid=target["constraint_id"];r=measured.get(cid,{});length=target["required_length"];bounds=rest.get(target["component_id"],{}).get("local_bounds")
        span=r.get("world_endpoint_span");bound=r.get("projected_aabb_span_upper_bound")
        within=bool(bounds and len(r.get("local_endpoints",[]))==2 and all(bounds["min"][j]-ABS_TOL<=p[j]<=bounds["max"][j]+ABS_TOL for p in r["local_endpoints"] for j in range(3)))
        passed=bool(isinstance(span,(int,float)) and abs(span-length)<=tolerance(length) and isinstance(bound,(int,float)) and bound+tolerance(length)>=length and within)
        checks.append({"constraint_id":cid,"passed":passed,"required_length":length,"measured_endpoint_span":span,"measured_projected_aabb_span":bound,"endpoints_within_local_bounds":within})
        if not passed:reasons.append("Measured dimension or endpoint remains inconsistent: "+cid)
    if not checks:reasons.append("No repaired connector measured")
    return {"passed":not reasons,"reasons":reasons,"rest_frames":checked,"connector_checks":checks,"note":"AABB containment is necessary, not proof of mesh-surface contact."}

def unchanged_motion(before,after,edited):
    """Preserve all unedited actors' measured spatial trajectories and clocks."""
    changed=set(edited);reasons=[];maximum={}
    def complete(f):return len(f)==81 and all(abs(x.get("progress",-1)-i/80)<1e-6 for i,x in enumerate(f))
    if not complete(before) or not complete(after):return {"passed":False,"reasons":["Incomplete matched motion scan"],"max_deltas":{}}
    for a,b in zip(before,after):
        if a.get("states")!=b.get("states") or a.get("events")!=b.get("events"):
            if "Clock or event trajectory changed" not in reasons:reasons.append("Clock or event trajectory changed")
        for cid in set(a.get("components",{}))|set(b.get("components",{})):
            if cid in changed:continue
            for channel in ("position","rotation","scale","visible"):
                d=channel_delta(a.get("components",{}).get(cid,{}),b.get("components",{}).get(cid,{}),channel)
                key=cid+":"+channel
                if d is None or not math.isfinite(d):
                    if "Missing unchanged motion channel: "+key not in reasons:reasons.append("Missing unchanged motion channel: "+key)
                else:maximum[key]=max(maximum.get(key,0.),d)
    reasons.extend("Unrelated motion changed: "+k for k,v in maximum.items() if v>1e-6)
    return {"passed":not reasons,"reasons":reasons,"max_deltas":maximum}

def select_geometry_candidate(old_score,new_score,old_coverage,new_coverage,old_interfaces,new_interfaces,rest_check,motion_check,residual_comparison):
    decision=choose_combined_variant(old_interfaces,new_interfaces,old_score,new_score,old_coverage,new_coverage)
    reasons=list(decision["combined_rejection_reasons"])+rest_check["reasons"]+motion_check["reasons"]
    if not rest_check["passed"] or not motion_check["passed"]:reasons.append("Rest or frozen-motion verification failed")
    for key in ("max_relative_joint_separation","max_relative_rigid_link_residual"):
        v=new_score.get(key)
        if not isinstance(v,(int,float)) or not math.isfinite(v) or v>=REL_TOL:reasons.append("Rigid closure tolerance not met: "+key)
    if not residual_comparison.get("complete_phase_alignment") or any(set(r.get("metrics",{}))!={"joint_separation_a","joint_separation_b","length_residual"} or any(v.get("matched_samples")!=81 for v in r["metrics"].values()) for r in residual_comparison.get("matched_connections",[])):reasons.append("Incomplete per-interface comparison")
    if not residual_comparison.get("matched_connections") or residual_comparison.get("unmatched_connections") or residual_comparison.get("regressions"):reasons.append("Rigid interface lost or regressed")
    return {"selected":not reasons,"reasons":reasons,"combined_guard":decision,"rest_verification":rest_check,"frozen_motion_verification":motion_check,"residual_comparison":residual_comparison,"scientific_certification":False}
