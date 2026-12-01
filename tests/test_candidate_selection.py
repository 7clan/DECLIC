from app.candidate_selection import candidate_score,select_candidate,rigid_ids

def make(residual,contradicted=0,blockers=0,missing=False,short=False,removed=False):
    data={"constraints":[] if removed else [{"id":"link","target_component_id":"rod","type":"two_anchor_connection","params":{"stretch_mode":"rigid"}}]}
    frames=[{"progress":i/80} for i in range(80 if short else 81)]
    metrics={m:{"peak_absolute":residual,"peak_relative":residual,"samples":80 if missing else 81} for m in ("length_residual","joint_separation_a","joint_separation_b")}
    endpoint={"sampled":{"connections":[] if removed else [{"constraint_id":"link","target_component_id":"rod","metrics":metrics}]}}
    coverage={"checks":[{"status":"contradicted","stage_id":"s"}]*contradicted,"causal_blockers":[{}]*blockers}
    return candidate_score(data,frames,{},endpoint,coverage,{},[("link","rod")])

def choose(*scores):
    return select_candidate([{"stage":str(i),"score":s} for i,s in enumerate(scores)])

def test_low_residual_does_not_beat_real_motion_or_missing_evidence():
    assert choose(make(0,4,4),make(.4),make(.5))=="1"
    assert choose(make(0,missing=True),make(.4),make(0,removed=True),make(0,short=True))=="1"

def test_equal_compliance_chooses_smallest_relative_residual_and_stable_tie():
    assert choose(make(.5),make(.4),make(.4))=="1"
    assert choose(make(.4,1),make(.5,0))=="1"

def test_unmeasured_link_is_not_zero_error():
    s=make(0,removed=True)
    assert len(s["missing_rigid_measurements"])==3 and s["max_rigid_link_residual"] is None

def test_semantic_mechanism_gap_precedes_raw_contradiction_count():
    frames=[{"progress":i/80} for i in range(81)]
    missing={"checks":[{"status":"supported_by_samples"}],"semantic_mechanism_checks":[{"stage_id":"s","requirement_id":"r","target_component_id":"p","diagnostics":["missing_required_behavior_primitive","unimplemented_source_mechanism"]}]}
    moving={"checks":[{"status":"contradicted"}],"semantic_mechanism_checks":[{"stage_id":"s","requirement_id":"r","target_component_id":"p","diagnostics":[]}]}
    a=candidate_score({},frames,{}, {},missing,{})
    b=candidate_score({},frames,{}, {},moving,{})
    assert a["semantic_mechanism_gaps"]==1 and b["semantic_mechanism_gaps"]==0
    assert choose(a,b)=="1"

def test_refinement_guard_preserves_existing_interfaces_even_if_new_links_hide_loss():
    from app.candidate_selection import choose_refinement
    def audit(rows):return {"functional_connections":[{"component_ids":list(k),"status":v} for k,v in rows]}
    good="bounded_interface_candidate";gap="gap_review"
    original=audit([(("a","b"),good),(("b","c"),gap)])
    refined=audit([(("a","b"),gap),(("b","c"),good),(("c","d"),good)])
    assert choose_refinement(original,refined)["selected_variant"]=="original"
    assert choose_refinement(original,audit([(("a","b"),good),(("b","c"),good)]))["selected_variant"]=="refined"
    assert choose_refinement(original,audit([(("a","b"),good)]))["refinement_rejected"]

def test_motion_only_selection_requires_evidence_and_preserves_source_checks():
    from app.candidate_selection import motion_only_selection
    old={"rank_key":[1,2],"required_rigid_connections":[["r","a"]],"max_relative_joint_separation":0.1}
    better={"rank_key":[0,2],"complete_81_phase_scan":True,"measurement_errors":0,"missing_rigid_measurements":[],"required_rigid_connections":[["r","a"]],"max_relative_joint_separation":0.1}
    source={"checks":[{"stage_id":"s","requirement_id":"a","status":"supported_by_samples"},{"stage_id":"s","requirement_id":"b","status":"contradicted"}]}
    fixed={"checks":[source["checks"][0],{**source["checks"][1],"status":"supported_by_samples"}]}
    assert motion_only_selection(old,better,source,fixed,True)["selected"]
    assert not motion_only_selection(old,better,source,fixed,False)["selected"]
    assert not motion_only_selection(old,better,source,{"checks":[fixed["checks"][1]]},True)["selected"]
    assert not motion_only_selection(old,{**better,"required_rigid_connections":[]},source,fixed,True)["selected"]
    assert not motion_only_selection(old,{**better,"rank_key":[1,2]},source,fixed,True)["selected"]

def test_combined_variant_rejects_more_contradictions_even_with_better_joints():
    from app.candidate_selection import choose_combined_variant
    interfaces={"functional_connections":[{"component_ids":["a","b"],"status":"bounded_interface_candidate"}]}
    old={"complete_81_phase_scan":True,"measurement_errors":0,"required_rigid_connections":[["r","a"]],"max_relative_joint_separation":.3125}
    new={**old,"max_relative_joint_separation":0.}
    a={"checks":[{"stage_id":"s","requirement_id":"a","status":"supported_by_samples"},{"stage_id":"s","requirement_id":"b","status":"unverifiable"}]}
    worse={"checks":[a["checks"][0],{**a["checks"][1],"status":"contradicted"}]}
    assert choose_combined_variant(interfaces,interfaces,old,new,a,worse)["selected_variant"]=="original"
    better={"checks":[a["checks"][0],{**a["checks"][1],"status":"supported_by_samples"}]}
    assert choose_combined_variant(interfaces,interfaces,old,new,a,better)["selected_variant"]=="refined"
    assert choose_combined_variant(interfaces,interfaces,old,new,a,{"checks":[a["checks"][0]]},"motion-only")["selected_variant"]=="motion-only"

def test_motion_repair_eligibility_ignores_advisory_gap_count_not_missing_geometry():
    from app.candidate_selection import motion_repair_eligibility
    assembly={"component_id_yield":1,"spatial_dependency_valid":True}
    interfaces={"gap_review_count":3,"functional_connections":[{"status":"unmeasured"}]}
    selection={"preview_only":False}
    coverage={"behavioral_status":"incorrect"}
    assert motion_repair_eligibility(assembly,interfaces,selection,coverage)["eligible"]
    assert not motion_repair_eligibility({**assembly,"component_id_yield":.9},interfaces,selection,coverage)["eligible"]
    assert not motion_repair_eligibility({**assembly,"empty_physical_component_ids":["x"]},interfaces,selection,coverage)["eligible"]
