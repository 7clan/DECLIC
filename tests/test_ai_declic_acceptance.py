import json
from scripts.ai_declic_acceptance import assess,evidence,DIMENSIONS,digest

def fixture(tmp):
    root=tmp/"scalar-revision";studio=tmp/"revised-studio-proof"
    (root/"causality").mkdir(parents=True);studio.mkdir()
    def dump(path,data):path.write_text(json.dumps(data))
    for f in ("source.pdf","before-contact-sheet.png","causality/contact-sheet.png","causality/phase-receipts.json","revised-response.json"):
        (root/f).write_text("synthetic fixture "+f)
    (studio/"structural-lesson-trimmed.mp4").write_text("synthetic fixture video")
    sha=digest(root/"source.pdf")
    dump(root/"revision-report.json",{"status":"authored","source_sha256":sha})
    dump(root/"causality/report.json",{"status":"technical_pass_visual_review_required","rendered_phases":81,"browser_errors":[]})
    dump(studio/"results.json",{"source_sha256":sha,"library_replay_sha256":digest(root/"revised-response.json"),"browser_errors":[],"checks":{"english_neural_narration":True,"visible_3d_motion":True,"actual_81_phase_scene_telemetry":True}})
    dump(studio/"independent-numerical-review.json",{"matching_declared_bound_tracks":{"x":["x"]}})
    review={"reviewer":"fixture","independent_of_author":True,"evidence_sha256":evidence(root,studio),"criteria":{k:{"status":"pass","finding":"synthetic positive control","evidence":["contact_sheet","video","source"]} for k in DIMENSIONS}}
    return root,studio,review

def test_technical_green_without_review_is_not_accepted(tmp_path):
    r,s,v=fixture(tmp_path)
    out=assess(r,s)
    assert out["status"]=="not_accepted_pending_review" and not out["accepted"]

def test_one_visual_failure_overrides_technical_green(tmp_path):
    r,s,v=fixture(tmp_path);v["criteria"]["geometry"]["status"]="fail"
    assert assess(r,s,v)["status"]=="failed"

def test_positive_fixture_requires_all_bound_reviews(tmp_path):
    r,s,v=fixture(tmp_path)
    assert assess(r,s,v)["accepted"]
    del v["criteria"]["regression"]
    assert not assess(r,s,v)["accepted"]

def test_changed_candidate_invalidates_prior_review(tmp_path):
    r,s,v=fixture(tmp_path)
    (r/"revised-response.json").write_text("different")
    out=assess(r,s,v)
    assert not out["accepted"] and "exact_candidate_replayed" in out["failed_technical_checks"]

def test_failed_causality_never_passes_even_with_positive_review(tmp_path):
    r,s,v=fixture(tmp_path)
    (r/"causality/report.json").write_text(json.dumps({"status":"rejected","rendered_phases":81}))
    v["evidence_sha256"]=evidence(r,s)
    assert assess(r,s,v)["status"]=="failed"

def test_missing_evidence_cannot_be_approved(tmp_path):
    r,s,v=fixture(tmp_path);(s/"structural-lesson-trimmed.mp4").unlink()
    assert not assess(r,s,v)["accepted"]

def test_required_independent_geometry_audit_is_fail_closed(tmp_path):
    r,s,v=fixture(tmp_path)
    audit=r/"geometry-audit.json"
    assert not assess(r,s,None,audit)["technical_checks"]["independent_geometry"]
    audit.write_text(json.dumps({"status":"rejected"}))
    v["evidence_sha256"]=evidence(r,s,audit)
    assert assess(r,s,v,audit)["status"]=="failed"
    audit.write_text(json.dumps({"status":"passed"}))
    assert not assess(r,s,v,audit)["accepted"]
    v["evidence_sha256"]=evidence(r,s,audit)
    assert assess(r,s,v,audit)["accepted"]
