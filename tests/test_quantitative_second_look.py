import math
from types import SimpleNamespace
from app.behavioral_review import (SourceProcess,QuantitativeTravelReview,QuantitativeSecondLookReview,merge_quantitative_travel,
    cross_stage_sum_consistency,add_sequential_rotation_floors,quantitative_second_look_scope,audit_linear_advisories)

def requirement(id,n,cid="rotor",ref=None):
    return {"id":id,"component_id":cid,"metric":"rotation_travel_rad","expected":"Source-linked cumulative travel","minimum_rotation_rad":n,
            "source_page":1,"source_location":"figure 1","source_basis":"inferred_from_source","direction_reference_component_id":ref}

def fixture(windows=((0,.5),(.5,1)),with_minima=True):
    return SourceProcess.model_validate({"kind":"staged","global_requirements":[requirement("total",1)] if with_minima else [],
        "actor_dispositions":[{"component_id":"rotor","status":"active","action_families":["rotation"],"source_page":1,"source_location":"figure 1","reason":"rotation"}],
        "stages":[{"id":str(i),"title":"phase","source_page":1,"source_location":"figure 1","phase_window":window,
                   "mapping_basis":"source ordered sequence","requirements":[requirement("stage"+str(i),1.5),requirement("duplicate"+str(i),1)] if with_minima else []} for i,window in enumerate(windows)]})

def test_complete_stage_sum_is_lower_bound_and_never_duplicate_count():
    c=fixture()
    row=cross_stage_sum_consistency(c,[1])[0]
    assert row["status"]=="insufficient_global_lower_bound" and row["stage_minimum_sum_rad"]==3
    repaired,audit=add_sequential_rotation_floors(c,[1])
    assert repaired.global_requirements[0]==c.global_requirements[0]
    assert repaired.global_requirements[-1].minimum_rotation_rad==3
    assert repaired.stages==c.stages and len(audit["added"])==1
    assert audit["after"][0]["status"]=="consistent_lower_bound"
    assert not add_sequential_rotation_floors(repaired,[1])[1]["added"]

def test_no_sum_for_overlap_or_unverified_references_or_missing_stage_evidence():
    assert not cross_stage_sum_consistency(fixture(((0,.6),(.5,1))),[1])
    c=fixture(((0,.3),(.3,.6),(.6,1)))
    c.stages[-1].requirements=[]
    assert not add_sequential_rotation_floors(c,[1])[1]["added"]
    c=fixture()
    for r in c.stages[1].requirements:r.direction_reference_component_id="other"
    assert not cross_stage_sum_consistency(c,[1])
    assert not add_sequential_rotation_floors(fixture(),[2])[1]["added"]

def test_unquantified_and_omitted_slots_get_second_look_without_inventing_values():
    c=fixture(with_minima=False)
    p=SimpleNamespace(components=[SimpleNamespace(id="rotor",kind="physical")])
    review=QuantitativeTravelReview.model_validate({"findings":[{"component_id":"rotor","status":"not_quantifiable","source_page":1,"source_location":"figure 1","derivation":"Speed unavailable."}]})
    result,audit=merge_quantitative_travel(c,p,review,[1])
    scope=quantitative_second_look_scope(result,[1],audit)
    assert {r["stage_id"] for r in scope["rotation_slots"]}=={None,"0","1"}
    assert scope["rotation_slots"][0]["prior_unquantified"]["status"]=="not_quantifiable"
    assert not add_sequential_rotation_floors(result,[1])[1]["added"]
    assert not result.global_requirements

def test_linear_advisory_sums_only_cumulative_compatible_metres():
    c=fixture()
    scope={"linear_advisories":[{"component_id":"slider"}]}
    def row(s,n,q="cumulative_absolute_travel"):
        return {"component_id":"slider","stage_id":s,"status":"source_supported","source_page":1,"source_location":"figure 1","derivation":"Measured source length converted to metres","quantity":q,"minimum_m":n}
    review=QuantitativeSecondLookReview.model_validate({"linear_findings":[row(None,.01),row("0",.02),row("1",.03)]})
    a=audit_linear_advisories(c,[1],scope,review)
    assert not a["runtime_enforcement"] and a["cross_stage_sums"][0]["status"]=="insufficient_global_lower_bound"
    review=QuantitativeSecondLookReview.model_validate({"linear_findings":[row(None,.01),row("0",.02),row("1",.03,"net_displacement")]})
    assert not audit_linear_advisories(c,[1],scope,review)["cross_stage_sums"]
