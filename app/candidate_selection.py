"""Evidence-based selection of compiled repair candidates within ONE graph variant.

Do not confuse successful compilation with motion correctness. Source compliance
and blocking causal failures take precedence over small residuals. Scores are
advisory and preserve all candidates; not a scientific certification.
"""
import math

def rigid_ids(data):
    return {(c["id"],c["target_component_id"]) for c in data.get("constraints",[])
            if c["type"]=="two_anchor_connection" and c["params"].get("stretch_mode","rigid")=="rigid"}

def candidate_score(data,frames,causal,endpoint,coverage,diagnostics,required_rigid=(),required_pins=()):
    expected=set(required_rigid)|rigid_ids(data)
    sampled=endpoint.get("sampled",{})
    observed={(c["constraint_id"],c["target_component_id"]):c["metrics"] for c in sampled.get("connections",[])}
    complete=len(frames)==81 and all(isinstance(f.get("progress"),(int,float)) and abs(f["progress"]-i/80)<1e-6 for i,f in enumerate(frames))
    missing=[];residuals=[];joints=[];rel_residuals=[];rel_joints=[]
    for key in sorted(expected):
        for metric in ("length_residual","joint_separation_a","joint_separation_b"):
            v=observed.get(key,{}).get(metric,{})
            a,b=v.get("peak_absolute"),v.get("peak_relative")
            if v.get("samples")!=81 or not all(isinstance(x,(int,float)) and math.isfinite(x) and x>=0 for x in (a,b)):
                missing.append({"constraint_id":key[0],"component_id":key[1],"metric":metric});continue
            (residuals if metric=="length_residual" else joints).append(a)
            (rel_residuals if metric=="length_residual" else rel_joints).append(b)
    from .coincident_joints import pin_ids
    pins=set(required_pins)|pin_ids(data)
    pin_rows={tuple(x["identity"]):x for x in causal.get("coincident_joint_audit",{}).get("joints",[])}
    missing_pins=[list(k) for k in sorted(pins) if k not in pin_rows or pin_rows[k]["status"]=="unverified"]
    open_pins=[list(k) for k in sorted(pins) if k in pin_rows and pin_rows[k]["status"]=="open_by_samples"]
    # No rigid constraints is not the same as an unmeasured required one.
    def peak(values):return max(values) if values else 0. if not expected else None
    checks=coverage.get("checks",[])
    eq_checks=coverage.get("equation_audit",{}).get("checks",[])
    contradicted=sum(x["status"]=="contradicted" for x in checks+eq_checks)
    unverified=sum(x["status"] not in ("contradicted","supported_by_samples") for x in checks+eq_checks)
    semantic_gaps=len({(r.get("stage_id"),r.get("requirement_id"),r.get("target_component_id")) for r in coverage.get("semantic_mechanism_checks",[]) if any(d in r.get("diagnostics",[]) for d in ("missing_required_behavior_primitive","unimplemented_source_mechanism","mechanism_motion_unmeasured"))})
    actor_gaps=coverage.get("component_mechanism_coverage",{}).get("gap_count",0)
    static_deficits=sum(x["status"]=="contradicted" for x in coverage.get("static_rotation_checks",[]))
    blockers=len(coverage.get("causal_blockers",[]))
    causal_count=len(causal.get("diagnostics",[]))
    static_count=len(endpoint.get("diagnostics",[]))
    unresolved=int(bool(diagnostics.get("dependency_inference",{}).get("requires_repair")))
    reconciliation=int(bool(diagnostics.get("anchor_reconciliation",{}).get("requires_review")))
    event_warnings=len(diagnostics.get("event_coordinate_diagnostics",[]))+sum(x.get("status")!="reachable" for x in diagnostics.get("event_intervals",[]))
    errors=len(causal.get("measurement_errors",[]))
    residual=peak(rel_residuals);joint=peak(rel_joints)
    # Stable lexicographic priority; residuals in normalized physical length
    # units to avoid scale bias. Round tiny floating differences for ties.
    key=[int(not complete or bool(errors)),len(missing)+len(missing_pins),unresolved,blockers+len(open_pins),semantic_gaps+actor_gaps,contradicted,static_deficits,unverified,
         reconciliation,causal_count,event_warnings,static_count,
         round(max(residual or 0.,joint or 0.),9),round(residual or 0.,9),round(joint or 0.,9)]
    return {"rank_key":key,"complete_81_phase_scan":complete,"measurement_errors":errors,
            "required_rigid_connections":[list(x) for x in sorted(expected)],"missing_rigid_measurements":missing,
            "required_coincident_joints":[list(k) for k in sorted(pins)],"missing_coincident_joint_measurements":missing_pins,"open_coincident_joints":open_pins,
            "dependency_repair_required":bool(unresolved),"causal_blocker_count":blockers,"causal_diagnostic_count":causal_count,
            "contradicted_stage_checks":sum(x["status"]=="contradicted" and x.get("stage_id") is not None for x in checks),
            "equation_contradictions":sum(x["status"]=="contradicted" for x in eq_checks),"semantic_mechanism_gaps":semantic_gaps,"source_actor_coverage_gaps":actor_gaps,"contradicted_requirement_count":contradicted,"unverifiable_requirement_count":unverified,"static_rotation_deficits":static_deficits,
            "reconciliation_review_required":bool(reconciliation),"static_endpoint_diagnostic_count":static_count,"event_warning_count":event_warnings,
            "max_rigid_link_residual":peak(residuals),"max_joint_separation":peak(joints),
            "max_relative_rigid_link_residual":residual,"max_relative_joint_separation":joint,
            "behavioral_status":coverage.get("behavioral_status","unverifiable"),
            "note":"Rank priority: complete evidence, retained rigid measurements, dependency/causal blockers, missing or unmeasured source mechanisms, contradicted source checks, static deficits, unknown checks, reconciliation/diagnostic counts, then relative residuals. A lower residual cannot excuse missing motion. Exact ties retain earliest candidate."}

def select_candidate(scores):
    if not scores:return None
    return min(scores,key=lambda x:x["score"]["rank_key"])["stage"]

def choose_refinement(original,refined):
    """Conservative variant selection over the SAME original interface identities.
    Rest AABB proximity is advisory, not measured joint correctness. Preserve
    both variants. A new link is not comparable to a lost old one.
    """
    def links(a):
        return {tuple(sorted(r["component_ids"])):r["status"] for r in a.get("functional_connections",[])}
    a,b=links(original),links(refined)
    missing=sorted(set(a)-set(b))
    common=set(a)&set(b)
    degraded=sorted(k for k in common if a[k]=="bounded_interface_candidate" and b[k]!="bounded_interface_candidate")
    original_gaps=sum(a[k]=="gap_review" for k in common)
    refined_gaps=sum(b[k]=="gap_review" for k in common)
    reject=bool(missing or degraded or refined_gaps>original_gaps)
    return {"selected_variant":"original" if reject else "refined","refinement_rejected":reject,
            "original_comparable_gap_count":original_gaps,"refined_comparable_gap_count":refined_gaps,
            "lost_interface_ids":[list(k) for k in missing],"degraded_interface_ids":[list(k) for k in degraded],
            "comparable_interface_count":len(common),"note":"Conservative rest-interface guard; retains both evidence sets; does not certify geometry or scientific quality."}

def pin_nonregression(before,after):
    reasons=[]
    if after.get("missing_coincident_joint_measurements"):reasons.append("Missing positional joint closure measurements")
    if not {tuple(x) for x in before.get("required_coincident_joints",[])}<={tuple(x) for x in after.get("required_coincident_joints",[])}:reasons.append("Previously measured positional joint identities lost")
    if {tuple(x) for x in after.get("open_coincident_joints",[])}-{tuple(x) for x in before.get("open_coincident_joints",[])}:reasons.append("New open positional joints")
    return reasons

def motion_only_selection(original_score,candidate_score_,original_coverage,candidate_coverage,geometry_unchanged):
    """Compare the same frozen geometry and source-check identities; no certification."""
    reasons=[]
    if not geometry_unchanged:reasons.append("Frozen graph changed")
    if not candidate_score_.get("complete_81_phase_scan") or candidate_score_.get("measurement_errors"):reasons.append("Incomplete measured evidence")
    if candidate_score_.get("missing_rigid_measurements"):reasons.append("Missing required rigid measurements")
    reasons.extend(pin_nonregression(original_score,candidate_score_))
    if not {tuple(x) for x in original_score.get("required_rigid_connections",[])}<={tuple(x) for x in candidate_score_.get("required_rigid_connections",[])}:reasons.append("Required rigid connection lost")
    def checks(c):
        rows={("requirement",r.get("stage_id"),r.get("requirement_id")):r["status"] for r in c.get("checks",[])}
        rows.update({("equation",r["equation_id"]):r["status"] for r in c.get("equation_audit",{}).get("checks",[])})
        return rows
    a,b=checks(original_coverage),checks(candidate_coverage)
    if set(a)!=set(b):reasons.append("Source check identities changed")
    if any(v=="supported_by_samples" and b.get(k)!=v for k,v in a.items()):reasons.append("Previously supported source check regressed")
    if any(v=="contradicted" and a.get(k)!="contradicted" for k,v in b.items()):reasons.append("New source contradiction")
    for key in ("max_relative_rigid_link_residual","max_relative_joint_separation"):
        old,new=original_score.get(key),candidate_score_.get(key)
        if old is not None and (new is None or new>old+1e-7):reasons.append("Rigid metric regression: "+key)
    if candidate_score_["rank_key"]>=original_score["rank_key"]:reasons.append("No strict measured rank improvement")
    return {"selected":not reasons,"reasons":reasons,"geometry_unchanged":geometry_unchanged,"scientific_certification":False}

def choose_combined_variant(original_interfaces,refined_interfaces,original_score,refined_score,original_coverage,refined_coverage,baseline_variant="original"):
    """Compare rendered candidates against the frozen baseline, never trade away
    source compliance for better rest geometry. Preserve both evidence sets."""
    decision=choose_refinement(original_interfaces,refined_interfaces)
    reasons=[]
    if decision["refinement_rejected"]:reasons.append("Functional interface regression")
    if not refined_score.get("complete_81_phase_scan") or refined_score.get("measurement_errors"):
        reasons.append("Incomplete measured evidence")
    if refined_score.get("missing_rigid_measurements"):reasons.append("Missing rigid measurements")
    reasons.extend(pin_nonregression(original_score,refined_score))
    old_rigid={tuple(x) for x in original_score.get("required_rigid_connections",[])}
    new_rigid={tuple(x) for x in refined_score.get("required_rigid_connections",[])}
    if not old_rigid<=new_rigid:reasons.append("Previously required rigid measurement identities missing")
    def checks(c):
        rows={("requirement",r.get("stage_id"),r.get("requirement_id")):r["status"] for r in c.get("checks",[])}
        rows.update({("equation",r["equation_id"]):r["status"] for r in c.get("equation_audit",{}).get("checks",[])})
        return rows
    a,b=checks(original_coverage),checks(refined_coverage)
    lost=sorted((list(k) for k in set(a)-set(b)),key=str)
    regressed=sorted((list(k) for k,v in a.items() if v=="supported_by_samples" and b.get(k)!=v),key=str)
    new_bad=sorted((list(k) for k,v in b.items() if v=="contradicted" and a.get(k)!="contradicted"),key=str)
    counts=lambda rows:{s:sum(v==s for v in rows.values()) for s in ("supported_by_samples","contradicted","unverifiable")}
    before,after=counts(a),counts(b)
    if lost:reasons.append("Source check identities lost")
    if regressed:reasons.append("Previously supported source checks regressed")
    if new_bad or after["contradicted"]>before["contradicted"]:reasons.append("New or increased source contradictions")
    if after["supported_by_samples"]<before["supported_by_samples"]:reasons.append("Supported source checks decreased")
    improved=after["supported_by_samples"]>before["supported_by_samples"] or after["contradicted"]<before["contradicted"] or decision["refined_comparable_gap_count"]<decision["original_comparable_gap_count"]
    for key in ("max_relative_rigid_link_residual","max_relative_joint_separation"):
        old,new=original_score.get(key),refined_score.get(key)
        if old is not None and (new is None or new>old+1e-7):reasons.append("Rigid metric regression: "+key)
        elif old is not None and new is not None and new<old-1e-7:improved=True
    if not improved:reasons.append("No measured structural or behavioral improvement")
    decision.update(selected_variant=baseline_variant if reasons else "refined",refinement_rejected=bool(reasons),
                    combined_rejection_reasons=reasons,baseline_variant=baseline_variant,
                    baseline_source_counts=before,refined_source_counts=after,lost_source_checks=lost,
                    regressed_supported_checks=regressed,new_contradicted_checks=new_bad,
                    baseline_relative_joint_separation=original_score.get("max_relative_joint_separation"),
                    refined_relative_joint_separation=refined_score.get("max_relative_joint_separation"),
                    scientific_certification=False,
                    note="Non-regression of shared source checks and functional interfaces, complete sampled evidence, and measured improvement. Selection is not scientific certification.")
    return decision

def motion_repair_eligibility(assembly,interfaces,selection,coverage):
    """Rest-interface proximity is advisory, not a blocker for frozen motion repair."""
    reasons=[]
    if assembly.get("component_id_yield")!=1 or any(assembly.get(k) for k in ("empty_physical_component_ids","duplicate_part_entries","undeclared_ids","invalid_helper_ids","missing_ids")) or not assembly.get("spatial_dependency_valid"):
        reasons.append("Incomplete or invalid graph")
    if not (selection.get("preview_only") or coverage.get("behavioral_status") in ("incorrect","unverifiable")):
        reasons.append("No diagnosed behavior repair")
    return {"eligible":not reasons,"reasons":reasons,"rest_gap_count":interfaces.get("gap_review_count"),"unmeasured_interfaces":sum(r.get("status")=="unmeasured" for r in interfaces.get("functional_connections",[])),"rest_interface_policy":"advisory_only; frozen graph and downstream physics non-regression still required","scientific_certification":False}
