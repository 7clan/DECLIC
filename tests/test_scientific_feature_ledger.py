import copy,pytest
from app.scientific_feature_ledger import *
from app.structural_scene3d import Blueprint,Graph
def fixture():
    p=Blueprint.model_validate({"systems":[{"id":"s","name":"test","function":"test","parent_system_id":None}],"components":[{"id":"a","name":"A","function":"outer surface","system_id":"s","source_basis":"source","connects_to":["b"]},{"id":"b","name":"B","function":"internal element","system_id":"s","source_basis":"source"}],"missing_if_omitted_critique":["Internal opening must remain visible"]})
    g=Graph.model_validate({"parts":[{"id":"a","parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"box","size":[1,2,3]}]}],"steps":[{"title":"test","narration":"test"}]})
    raw={"features":[{"id":"opening","owners":["a"],"kind":"geometry","requirement":"Visible internal opening","page":1,"evidence":"Opening shown on page","basis":"source_depicted","operation":"extrudedProfile"},{"id":"inside","owners":["b"],"kind":"geometry","requirement":"Separate inner body","page":1,"evidence":"Inner body shown on page","basis":"source_depicted","operation":"box"}]}
    return p,g,raw
def test_ledger_never_drops_earlier_requirements():
    p,g,raw=fixture();_,l=compile_plan(p,raw,{1})
    assert l["requirements"][:len(base_requirements(p))]==base_requirements(p)
    assert len(l["requirements"])==6
    progress=measure_progress(l,g,{"inventory":[{"id":"a","meshes":1}]})
    by={r["id"]:r for r in progress}
    assert by["feature:opening"]["status"]=="owner_meshes_observed"
    assert by["feature:opening"]["planned_typed_family_present"] is False
    assert by["feature:opening"]["feature_correctness"]=="unverified"
    assert by["feature:inside"]["status"]=="missing_owner"
def test_omissions_and_false_claims_remain_visible():
    p,g,raw=fixture();_,l=compile_plan(p,raw,{1});progress=measure_progress(l,g)
    r=apply_review(l,progress,{"findings":[{"id":"feature:inside","status":"depicted","evidence":"Claimed depicted in screenshot"}]},"abc")
    assert r["unreviewed_count"]==len(l["requirements"])-1
    assert next(x for x in r["rows"] if x["id"]=="feature:inside")["review_status"]=="contradicted_by_geometry_inventory"
    assert all(x["feature_correctness"]=="unverified" for x in r["rows"])
def test_unknown_tools_pages_and_rewritten_ledger_rejected():
    p,g,raw=fixture()
    for field,value in [("operation","fictional_tool"),("page",99),("owners",["not_real"])]:
        bad=copy.deepcopy(raw);bad["features"][0][field]=value
        with pytest.raises(ValueError):compile_plan(p,bad,{1})
    _,l=compile_plan(p,raw,{1});l["requirements"].pop()
    with pytest.raises(ValueError):measure_progress(l,g)
def test_additive_component_discovery_preserves_original_records():
    p,g,raw=fixture();raw["additional_components"]=[{"component":{"id":"c","name":"C","function":"additional body","system_id":"s","source_basis":"source figure","connects_to":["a"]},"page":1,"evidence":"Additional body shown in source"}]
    new,l=compile_plan(p,raw,{1})
    assert new.components[:2]==p.components
    assert "c" in l["owners_without_geometry_feature_plan"]
    assert any(r["id"]=="component:c" for r in l["requirements"])
def test_static_image_cannot_verify_motion():
    p,g,raw=fixture();raw["features"][0].update(kind="motion",operation="not_applicable")
    _,l=compile_plan(p,raw,{1});progress=measure_progress(l,g)
    result=apply_review(l,progress,{"findings":[{"id":"feature:opening","status":"depicted","evidence":"Motion supposedly visible"}]},"abc")
    assert next(x for x in result["rows"] if x["id"]=="feature:opening")["review_status"]=="unverifiable_static_image"


def test_partial_plan_preserves_requirements_with_wrong_tool():
    p,g,raw=fixture()
    raw["features"][0].update(kind="interface",operation="box")
    raw["features"].append({"id":"bad"})
    new,l=recover_plan_records(p,raw,{1})
    assert new==p and l["status"]=="partially_recovered"
    assert l["planning_recovery"]["accepted_feature_count"]==2
    assert l["planning_recovery"]["repairs"][0]["original"]=="box"
    assert len(l["planning_recovery"]["rejected_records"])==1
    row=next(r for r in l["requirements"] if r["id"]=="feature:opening")
    assert row["operation"]=="unresolved" and row["requirement"]==raw["features"][0]["requirement"]
    assert_locked(l)


def test_nonphysical_facts_and_direction_survive_recovery():
    p,g,raw=fixture()
    raw["facts"]=[{"id":"pressure","kind":"quantity","owners":["a"],"statement":"Pressure is a scalar quantity","page":1,"evidence":"Pressure is stated in the source","basis":"source_text","value":10,"unit":"Pa"},{"id":"bad","kind":"equation","owners":["unknown"],"statement":"Unknown owner","page":1,"evidence":"Source evidence","basis":"source_text"}]
    revised,l=recover_plan_records(p,raw,{1})
    assert revised==p
    fact=next(r for r in l["requirements"] if r["id"]=="fact:pressure")
    assert fact["unit"]=="Pa" and fact["representation"]=="nongeometry"
    progress=measure_progress(l,g,{"inventory":[{"id":"a","meshes":1}]})
    assert next(r for r in progress if r["id"]=="fact:pressure")["status"]=="fact_recorded_not_executed"
    r=apply_review(l,progress,{"findings":[{"id":"fact:pressure","status":"depicted","evidence":"Claimed visible on screenshot"}]},"abc")
    assert next(x for x in r["rows"] if x["id"]=="fact:pressure")["review_status"]=="unverifiable_from_mesh_presence"
    assert any(x["record_type"]=="fact" for x in l["planning_recovery"]["rejected_records"])
def test_directed_functional_relationships_do_not_collapse():
    p,g,raw=fixture()
    d=p.model_dump(mode="json")
    d["components"][1]["connects_to"]=["a"]
    revised=Blueprint.model_validate(d)
    ids={r["id"] for r in base_requirements(revised)}
    assert {"relationship:a:b","relationship:b:a"}<=ids


def test_source_receipts_distinguish_quote_from_image_and_inference():
    p,g,raw=fixture()
    raw["features"][0].update(basis="source_text",evidence="Visible internal opening")
    raw["features"][1].update(basis="source_depicted")
    raw["facts"]=[{"id":"guess","kind":"quantity","statement":"Illustrative dimension","page":1,"evidence":"Visible internal opening","basis":"inferred_illustrative","value":1,"unit":"m"}]
    _,l=compile_plan(p,raw,{1})
    result=source_evidence_receipts(l,[{"page":0,"excerpt":"A visible internal opening in the model."}],[{"page":1,"sha256":"example"}])
    rows={r["id"]:r for r in result["rows"]}
    assert rows["feature:opening"]["status"]=="exact_excerpt_match"
    assert rows["feature:inside"]["status"]=="image_reference_available_not_verified"
    assert rows["fact:guess"]["status"]=="illustrative_inference"
    assert all(r["semantic_truth"]=="unverified" for r in result["rows"])
    result=source_evidence_receipts(l,[{"page":1,"excerpt":"Visible internal opening"}],[])
    assert next(r for r in result["rows"] if r["id"]=="feature:opening")["status"]=="excerpt_match_not_established"


def test_late_discovery_enters_inventory_without_replacing_original_requirements():
    p,g,raw=fixture()
    _,l=compile_plan(p,raw,{1})
    old=l["requirements_sha256"]
    data=p.model_dump(mode="json")
    data["components"].append({"id":"late","name":"Late physical part","function":"additional source part","system_id":"s","source_basis":"late source discovery","connects_to":["a"]})
    changed=Blueprint.model_validate(data)
    new=append_discovered_requirements(l,changed)
    assert new["requirements"][:len(l["requirements"])]==l["requirements"]
    assert new["inventory_revisions"][-1]["prior_sha256"]==old
    assert "component:late" in new["inventory_revisions"][-1]["added_ids"]
    assert "relationship:late:a" in new["inventory_revisions"][-1]["added_ids"]
    assert "late" in new["owners_without_geometry_feature_plan"]
    assert next(r for r in measure_progress(new,g) if r["id"]=="component:late")["status"]=="missing_owner"
    assert_locked(l);assert_locked(new)


def test_persistent_failure_receipts_do_not_reuse_wrong_source_or_context(tmp_path):
    from app.scientific_failure_memory import save_failure_receipt,recall_failure_codes
    p,g,raw=fixture();raw["features"][0].update(kind="interface",operation="box")
    _,l=recover_plan_records(p,raw,{1})
    identity={"source_sha256":"a"*64,"context_sha256":"b"*64,"scope_sha256":"c"*64}
    l["geometry_progress"]=measure_progress(l,g)
    save_failure_receipt(tmp_path,identity,l,"d"*64)
    r=recall_failure_codes(tmp_path,identity)
    assert "invalid_tool_assignment_recovered" in r["codes"]
    assert "missing_owner_or_geometry" in r["codes"]
    assert r["report_count"]==1
    assert recall_failure_codes(tmp_path,{**identity,"context_sha256":"e"*64})["report_count"]==0
    assert recall_failure_codes(tmp_path,{**identity,"scope_sha256":"f"*64})["report_count"]==0
    assert "Visible internal opening" not in next(tmp_path.glob("*.json")).read_text()

def test_failure_receipts_are_immutable_and_idempotent(tmp_path):
    from app.scientific_failure_memory import save_failure_receipt,recall_failure_codes
    identity={"source_sha256":"a"*64,"context_sha256":"b"*64,"scope_sha256":"c"*64}
    original={"status":"planning_unavailable"}
    p=save_failure_receipt(tmp_path,identity,original,"d"*64)
    assert save_failure_receipt(tmp_path,identity,original,"d"*64)==p
    before=p.read_bytes()
    with pytest.raises(ValueError,match="Conflicting immutable"):save_failure_receipt(tmp_path,identity,{},"d"*64)
    assert p.read_bytes()==before
    assert recall_failure_codes(tmp_path,identity)["codes"]==["planning_unavailable"]


def test_recurring_failure_summary_requires_distinct_sources_and_same_scope(tmp_path):
    from app.scientific_failure_memory import save_failure_receipt,summarize_scoped_recurring_failures
    i={"source_sha256":"a"*64,"context_sha256":"b"*64,"scope_sha256":"c"*64}
    l={"status":"planning_unavailable"}
    save_failure_receipt(tmp_path,i,l,"d"*64)
    save_failure_receipt(tmp_path,i,l,"e"*64)
    save_failure_receipt(tmp_path,{**i,"source_sha256":"f"*64,"scope_sha256":"0"*64},l,"d"*64)
    assert summarize_scoped_recurring_failures(tmp_path,"c"*64)["recurring"]==[]
    save_failure_receipt(tmp_path,{**i,"source_sha256":"1"*64},l,"d"*64)
    r=summarize_scoped_recurring_failures(tmp_path,"c"*64)
    assert r["recurring"]==[{"code":"planning_unavailable","distinct_source_count":2}]
    assert r["matching_report_count"]==3


def test_runtime_ledger_requires_explicit_complete_independent_evidence():
    p,g,raw=fixture();raw["features"][0].update(kind="motion",operation="not_applicable")
    _,l=compile_plan(p,raw,{1});key="feature:opening"
    def row(b,r):return next(x for x in runtime_evidence_inventory(l,b,r)["rows"] if x["id"]==key)
    assert row({},[])["status"]=="unbound_runtime_requirement"
    assert row({key:"m"},[])["status"]=="missing_runtime_receipt"
    samples=[{"phase":i/80,"error":0.} for i in range(81)]
    r={"check_id":"m","tolerance":1e-6,"samples":samples}
    assert row({key:"m"},[r])["status"]=="measured_declared_check_matches"
    samples[40]["error"]=.2
    assert row({key:"m"},[r])["status"]=="measured_declared_check_mismatch"
    samples.pop()
    assert row({key:"m"},[r])["status"]=="incomplete_runtime_evidence"
