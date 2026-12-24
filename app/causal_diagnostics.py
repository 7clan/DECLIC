"""Advisory causal diagnostics for sampled scene properties; not a physics oracle."""
import math
from .motion_diagnostics import guide_motion,finite_vector,sub,dot,norm,max_excursion

EPS = 1e-7


def distance(a, b):
    return math.dist(a, b)


def channel_delta(a, b, channel):
    if channel == "rotation":
        qa, qb = a.get("quaternion"), b.get("quaternion")
        if qa is None or qb is None:
            return None
        dot = abs(sum(x*y for x, y in zip(qa, qb))/(math.hypot(*qa)*math.hypot(*qb)))
        return 2*math.acos(min(1., dot))
    key = {"position":"position", "scale":"scale", "visible":"visible", "material":"material", "geometry.position":"vertex_excursion"}.get(channel)
    if key is None or key not in a or key not in b:
        return None
    x, y = a[key], b[key]
    if channel == "visible":
        return float(x != y)
    if channel == "geometry.position":
        return abs(x-y)
    if len(x) != len(y):
        return None
    return distance(x, y)


def signature(actor):
    p = actor.get("params", actor.get("effect_params", {}))
    kind = actor.get("type", actor.get("effect"))
    if kind == "driven_rotation": return ["rotation"]
    if kind == "guided_translation": return ["position"]
    if kind == "two_anchor_connection": return ["position", "rotation", "scale"]
    if kind == "fixed_distance": return ["position"] if p.get("mode") == "move_target" else []
    if kind == "directed_transport": return ["position", "visible"]
    if kind == "spatial_expression": return ["geometry.position"]
    if kind in ("color_shift", "emissive_pulse"): return ["material"]
    if kind == "visibility_toggle": return ["visible"]
    if kind in ("custom_expression", "custom_property", "state_dependent_activation"):
        return [p.get("target_property",p.get("property", "")).split(".")[0]]
    return []


def moving_guide_reference_audit(data,frames,source_checks=()):
    """Detect measured moving guide frames against source direction evidence.
    Relative motion in an intentionally moving frame is valid. Report motion
    without declaring a contradiction unless source checks support investigation.
    No automatic anchor transfer, selection by component name, or mesh edits.
    """
    owners={a["id"]:a["component_id"] for a in data.get("anchors",[])}
    rows=[];flags=[]
    for c in data.get("constraints",[]):
        if c.get("type")!="guided_translation":continue
        p=c.get("params",{});cid=c["id"];target=c["target_component_id"]
        origin=p.get("guide_origin");owner=owners.get(origin)
        if not owner or len(frames)<2:continue
        origins=[f.get("anchor_positions",{}).get(origin) for f in frames]
        axes=[f.get("guide_axes",{}).get(cid,p.get("guide_axis") if p.get("guide_space")=="world" else None) for f in frames]
        positions=[f.get("components",{}).get(target,{}).get("position") for f in frames]
        if not all(finite_vector(v) for v in origins+positions+axes) or not all(norm(v)>EPS for v in axes):continue
        unit=[[x/norm(v) for x in v] for v in axes]
        origin_span=max_excursion(origins)
        axis_span=max(math.acos(max(-1.,min(1.,dot(unit[0],u)))) for u in unit)
        # A rotation about the guide axis does not rotate that axis.
        owner_samples=[f.get("components",{}).get(owner,{}) for f in frames]
        owner_rotation=[channel_delta(owner_samples[0],x,"rotation") for x in owner_samples]
        owner_rotation=max((x for x in owner_rotation if x is not None),default=None)
        def lateral(points,axis):
            u=[x/norm(axis) for x in axis]
            displacements=[sub(v,points[0]) for v in points]
            return max(norm([x-dot(d,u)*q for x,q in zip(d,u)]) for d in displacements)
        drift=lateral(positions,unit[0])
        source=[]
        for check in source_checks:
            if check.get("component_id")!=target or check.get("status")!="contradicted":continue
            direction=check.get("direction_measurement") or {};axis=direction.get("axis")
            if not finite_vector(axis) or norm(axis)<=EPS:continue
            reference=direction.get("reference_component_id")
            if reference:
                # Legitimate moving reference: do not assume world-fixed motion.
                poses=[f.get("components",{}).get(reference,{}) for f in frames]
                ds=[channel_delta(poses[0],pose,ch) for pose in poses for ch in ("position","rotation")]
                if any(d is None or d>EPS for d in ds):continue
            source.append({"requirement_id":check.get("requirement_id"),"stage_id":check.get("stage_id"),
                "source_page":check.get("source_page"),"source_location":check.get("source_location"),
                "reference_component_id":reference,"source_axis":axis,"lateral_excursion":lateral(positions,axis)})
        moving=origin_span>EPS or axis_span>EPS
        row={"constraint_id":cid,"target_component_id":target,"guide_origin":origin,"guide_owner":owner,
            "driver_anchor_id":p.get("driver_anchor_id"),"origin_is_driver":origin==p.get("driver_anchor_id"),
            "origin_excursion":origin_span,"guide_axis_rotation_rad":axis_span,
            "owner_rotation_rad":owner_rotation,"target_world_lateral_excursion":drift,
            "samples":len(frames),"source_direction_conflicts":source,
            "status":"moving_reference_observed" if moving else "stationary_reference_observed"}
        # Candidate frames are measured suggestions, not a proof of guide ownership.
        stationary=[]
        for aid,other in owners.items():
            pts=[f.get("anchor_positions",{}).get(aid) for f in frames]
            if other==target or not all(finite_vector(x) for x in pts):continue
            if max_excursion(pts)>EPS:continue
            poses=[f.get("components",{}).get(other,{}) for f in frames]
            ds=[channel_delta(poses[0],pose,ch) for pose in poses for ch in ("position","rotation")]
            if all(d is not None and d<=EPS for d in ds):stationary.append({"anchor_id":aid,"component_id":other,"world_point":pts[0]})
        row["stationary_anchor_candidates"]=stationary
        rows.append(row)
        if moving and source and any(s["lateral_excursion"]>EPS for s in source):
            flags.append({"code":"moving_guide_reference",**row,
                "note":"Measured guide motion and lateral excursion conflict with source direction checks. Verify intended reference frame; bind to a source-supported guide, not merely any stationary anchor. Preserve moving driver, link length and intended relative motion."})
    # A rigid connector measuring both endpoints on itself cannot establish
    # closure to two external actors, even if its reported residual is zero.
    for c in data.get("constraints",[]):
        if c.get("type")!="two_anchor_connection":continue
        p=c.get("params",{});target=c["target_component_id"]
        a,b=p.get("anchor_a_id"),p.get("anchor_b_id")
        if owners.get(a)==owners.get(b)==target:
            flags.append({"code":"self_referential_bridge_endpoints","constraint_id":c["id"],
                "target_component_id":target,"anchor_ids":[a,b],
                "endpoint_owners":[target,target],
                "note":"Both endpoints belong to the connector itself. Residual alone does not establish an external functional connection. Verify and bind source-supported external endpoint owners; preserve rigid dimensions."})
    return rows,flags

def summarize(data, frames, edges=(), probes=(), dependency_inference=None):
    """Frames contain observed properties, not inferred physical correctness."""
    actors = {c["id"]:c for c in data.get("constraints",[])+data.get("events",[])}
    anchors = {a["id"]:a["component_id"] for a in data.get("anchors",[])}
    state_ids = {s["id"] for s in data.get("state_variables",[])+data.get("derived_state_variables",[])}
    inference=dependency_inference or {}
    flags=[]
    # A suppressed preview edge is not a resolved physical dependency.
    # Report structural blockers even when runtime observations are absent.
    for item in inference.get("ownership_inversions",[]):
        flags.append({"code":"blocked_by_ownership_inversion",**item,
                      "note":"Suspected ownership inversion; sequential preview is not a coupled solution."})
    if inference.get("execution_status")=="unresolved_preview":
        flags.append({"code":"unresolved_dependency_preview",
                      "constraint_ids":sorted({i for c in inference.get("dependency_cycles",[]) for i in c.get("cycle_constraint_ids",[])}),
                      "suppressed_edge_count":len(inference.get("suppressed_preview_edges",[])),
                      "note":"The preview order cannot establish physical consistency."})
    excursion={}
    components={}
    first=frames[0] if frames else {}
    for i, pos in first.get("anchor_positions",{}).items():
        excursion[i]=max(distance(pos,f["anchor_positions"][i]) for f in frames if i in f.get("anchor_positions",{}))
    for i, base in first.get("components",{}).items():
        components[i]={}
        for ch in ("position","rotation","scale","visible","material","geometry.position"):
            ds=[channel_delta(base,f["components"][i],ch) for f in frames if i in f.get("components",{})]
            ds=[x for x in ds if x is not None]
            if ds:components[i][ch]=max(ds)
    def active_frames(actor):
        p=actor.get("params",{})
        gates=[p["gate_event_id"]] if p.get("gate_event_id") else []
        gates += [e["id"] for e in data.get("events",[]) if e.get("effect")=="particle_flow" and e.get("effect_params",{}).get("transport_id")==actor["id"]]
        return [f for f in frames if all(f.get("events",{}).get(g,{}).get("active",False) for g in gates)]
    def spans(actor, selected):
        i=actor["target_component_id"]
        if not selected or i not in selected[0].get("components",{}):return {}
        base=selected[0]["components"][i]
        out={}
        for ch in signature(actor):
            ds=[channel_delta(base,f["components"][i],ch) for f in selected if i in f.get("components",{})]
            ds=[d for d in ds if d is not None]
            if ds:out[ch]=max(ds)
        return out
    for c in data.get("constraints",[]):
        a=c.get("params",{}).get("driver_anchor_id")
        if a in excursion and a in anchors:
            upstream=components.get(anchors[a],{})
            if any(upstream.get(k,0)>EPS for k in ("position","rotation","scale")) and excursion[a]<=EPS:
                flags.append({"code":"zero_excursion_driver_anchor","constraint_id":c["id"],"anchor_id":a,"owner_component_id":anchors[a],"anchor_excursion":excursion[a]})
    propagation=[]
    for edge in edges:
        src,dst=edge["from"],edge["to"]
        if src not in actors or dst not in actors:continue
        # An order-only edge is not evidence of causal motion transmission.
        refs=[r for r in edge.get("reasons",[]) if r.get("anchor_id") and r.get("field") not in ("target_anchor_id",)]
        if not refs:continue
        selected=active_frames(actors[dst]);a=spans(actors[src],selected);b=spans(actors[dst],selected)
        entry={"from":src,"to":dst,"responsible_anchors":sorted({r["anchor_id"] for r in refs}),"active_samples":len(selected),"source_excursion":a,"target_excursion":b}
        propagation.append(entry)
        if len(selected)>1 and a and b and max(a.values())>EPS and max(b.values())<=EPS:
            flags.append({"code":"blocked_transform_propagation",**entry})
    links={i:set() for i in state_ids|set(actors)}
    for d in data.get("derived_state_variables",[]):
        for i in d.get("inputs",[]):links.setdefault(i,set()).add(d["id"])
    for c in actors.values():
        p=c.get("params",c.get("effect_params",{}));deps=list(p.get("inputs",[]))+list((c.get("predicate") or {}).get("inputs",[]))
        deps += [c.get("state_var_id"),p.get("state_var_id"),p.get("event_id"),p.get("gate_event_id")]
        deps += c.get("depends_on",[])
        for i in filter(None,deps):links.setdefault(i,set()).add(c["id"])
        if c.get("effect")=="particle_flow":links[c["id"]].add(p.get("transport_id"))
    for e in edges:links.setdefault(e["from"],set()).add(e["to"])
    paths={}
    for i in sorted(state_ids):
        seen=set();todo=list(links.get(i,[]))
        while todo:
            j=todo.pop()
            if j in seen:continue
            seen.add(j);todo.extend(links.get(j,[]))
        targets=sorted(j for j in seen if j in actors and signature(actors[j]))
        paths[i]={"reachable_nodes":sorted(x for x in seen if x is not None),"observable_targets":targets}
        if not targets:flags.append({"code":"unused_state_variable","state_id":i,"reachable_nodes":paths[i]["reachable_nodes"],"note":"No declared visible target; may be intentional explanatory state."})
    # Use sampled variation, not merely a nonzero declared domain: a state
    # may be constant in physical-time mode, gated, or intentionally unused.
    # Explicit ordering dependencies are suggestive, not proof of causation.
    for c in data.get("constraints",[]):
        kind=c.get("type");params=c.get("params",{})
        if kind not in ("guided_translation","two_anchor_connection","fixed_distance"):continue
        if kind=="fixed_distance" and params.get("mode")!="move_target":continue
        if kind=="guided_translation" and params.get("mode")=="direct_state" and abs(params.get("amplitude",1))<=EPS:continue
        selected=active_frames(c)
        if len(selected)<2:continue
        observed=spans(c,selected)
        expected=set(signature(c))
        if not expected or not expected.issubset(observed) or any(observed[k]>EPS for k in expected):continue
        varying={}
        for sid,path in paths.items():
            if c["id"] not in path["reachable_nodes"]:continue
            values=[f.get("states",{}).get(sid) for f in selected]
            if not all(isinstance(x,(int,float)) and math.isfinite(x) for x in values):continue
            span=max(values)-min(values)
            if span>EPS:varying[sid]=span
        if not varying:continue
        flags.append({"code":"stationary_constrained_component","constraint_id":c["id"],
                      "target_component_id":c["target_component_id"],"constraint_type":kind,
                      "varying_upstream_states":varying,"observed_excursion":observed,
                      "active_samples":len(selected),"status":"suspected_blocked_motion",
                      "note":"An upstream state varies while all written spatial channels are stationary. Check source intent; constant-distance supports, dwell or cancellation may be legitimate."})
    for c in data.get("events",[]):
        samples=[f.get("events",{}).get(c["id"],{}).get("active") for f in frames]
        if samples and all(x is False for x in samples):flags.append({"code":"event_not_observed_active","event_id":c["id"],"note":"Narrow or intentionally inactive events may be missed."})
    # Counterfactual evidence is channel-specific. A zero at selected phases
    # is not a mathematical proof of no influence over the entire domain.
    for p in probes:
        if p.get("error"):continue
        src=p["source_id"]
        targets=paths.get(src,{}).get("observable_targets",[])
        if src in actors:targets=[src]
        for j in targets:
            actor=actors[j];delta=p.get("deltas",{}).get(actor["target_component_id"],{})
            p.setdefault("target_responses",{})[j]={k:delta[k] for k in signature(actor) if k in delta}
    for c in actors.values():
        if not set(signature(c))&{"geometry.position","material"}:continue
        related=[p["target_responses"][c["id"]] for p in probes if c["id"] in p.get("target_responses",{}) and p["target_responses"][c["id"]]]
        if related and all(max(x.values())<=EPS for x in related):
            flags.append({"code":"unresponsive_deformation_or_material","constraint_id":c["id"],"probe_count":len(related)})
    # Explicit group diagnostics are sampled numerical evidence, not a new scientific gate.
    grouped={}
    for c in data.get("constraints",[]):
        gid=c.get("params",{}).get("loop_group")
        if gid:grouped.setdefault(gid,[]).append(c["id"])
    coupled_reports=[]
    for gid,ids in grouped.items():
        samples=[f.get("coupled_groups",{}).get(gid,{}) for f in frames]
        failed=[{"progress":f.get("progress"),"status":s.get("status","missing"),"message":s.get("message")} for f,s in zip(frames,samples) if s.get("status")!="solved"]
        measured=[s.get("max_pose_residual") for s in samples if isinstance(s.get("max_pose_residual"),(int,float))]
        row={"group_id":gid,"constraint_ids":ids,"sample_count":len(samples),"failed_samples":failed,
             "max_external_pose_residual":max(measured,default=None),"measured_pose_samples":len(measured)}
        coupled_reports.append(row)
        if failed:
            for cid in ids:flags.append({"code":"coupled_group_unresolved","constraint_id":cid,**row,
                "note":"Inspect actual external bindings, compatible dimensions, upstream drivers, rank and assembly branch. A failed or missing numerical solve cannot establish joint closure."})
    meaningful_motion,motion_flags=guide_motion(data,frames,edges)
    flags.extend(motion_flags)
    return {**({"coupled_group_samples":coupled_reports} if grouped else {}),"sample_count":len(frames),"meaningful_motion":meaningful_motion,"anchor_excursion":excursion,"component_excursion":components,"propagation":propagation,"state_paths":paths,"counterfactual_probes":list(probes),"diagnostics":flags,"dependency_status":inference.get("execution_status","not_supplied"),"source_stage_coverage":"not_verified_without_source_stage_mapping","note":"Advisory, sampled response only. Mixed channel units are not combined into a physical gain. Missing observables are not zero. No scientific certification."}
