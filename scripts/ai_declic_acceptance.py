"""Evidence-bound acceptance, separate from execution success.

This is a release gate, not an AI visual judge. An independent reviewer must
inspect the exact source, frames, video, and comparison evidence. The author
and the technical test cannot approve their own output. Missing review remains
not accepted. A failed check is never converted into a pass.
"""
import argparse,hashlib,json
from pathlib import Path

DIMENSIONS=("geometry","scientific","visual","educational","completeness","regression")
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def evidence(root,studio,geometry_audit=None):
    candidates={
        "source":root/"source.pdf",
        "candidate":root/"revised-response.json",
        "technical":root/"causality/report.json",
        "phase_receipts":root/"causality/phase-receipts.json",
        "contact_sheet":root/"causality/contact-sheet.png",
        "comparison":root/"before-contact-sheet.png",
        "studio_report":studio/"results.json",
        "video":studio/"structural-lesson-trimmed.mp4",
    }
    if geometry_audit is not None:candidates["independent_geometry"]=geometry_audit
    return {k:digest(p) for k,p in candidates.items() if p.is_file() and p.stat().st_size>0}

def assess(root,studio,review=None,geometry_audit=None):
    hashes=evidence(root,studio,geometry_audit)
    issues=[]
    def read(path):
        if not path.is_file():return {}
        try:return json.loads(path.read_text())
        except (ValueError,OSError):return {}
    technical=read(root/"causality/report.json")
    studio_report=read(studio/"results.json")
    revision=read(root/"revision-report.json")
    numerical=read(studio/"independent-numerical-review.json")
    required=("source","candidate","technical","phase_receipts","contact_sheet","comparison","studio_report","video")
    checks=studio_report.get("checks",{})
    technical_checks={
        "authored":revision.get("status")=="authored",
        "source_identity":bool(hashes.get("source") and hashes["source"]==revision.get("source_sha256")==studio_report.get("source_sha256")),
        "exact_candidate_replayed":bool(hashes.get("candidate") and hashes["candidate"]==studio_report.get("library_replay_sha256")),
        "causal":technical.get("status")=="technical_pass_visual_review_required",
        "phases":technical.get("rendered_phases")==81,
        "narration":checks.get("english_neural_narration") is True,
        "visible_motion":checks.get("visible_3d_motion") is True,
        "studio_phases":checks.get("actual_81_phase_scene_telemetry") is True,
        "independent_numerical":bool(numerical.get("matching_declared_bound_tracks")) and all(numerical["matching_declared_bound_tracks"].values()),
        "no_browser_errors":bool(studio_report) and not studio_report.get("browser_errors") and not technical.get("browser_errors"),
        "complete_evidence":all(k in hashes for k in required),
    }
    if geometry_audit is not None:
        technical_checks["independent_geometry"]=bool(hashes.get("independent_geometry")) and read(geometry_audit).get("status")=="passed"
    failed=[k for k,v in technical_checks.items() if not v]
    states={k:"not_reviewed" for k in DIMENSIONS}
    findings={}
    if review is not None:
        if not isinstance(review,dict) or review.get("evidence_sha256")!=hashes:
            issues.append("Review does not identify this exact evidence set")
        elif not review.get("reviewer") or review.get("independent_of_author") is not True:
            issues.append("Independent reviewer identity and attestation required")
        elif not isinstance(review.get("criteria"),dict):
            issues.append("No review criteria")
        else:
            for k in DIMENSIONS:
                v=review["criteria"].get(k,{})
                if not isinstance(v,dict) or v.get("status") not in ("pass","fail") or not isinstance(v.get("finding"),str) or not v["finding"].strip():
                    issues.append("Missing substantive finding: "+k);continue
                refs=v.get("evidence",[])
                if not isinstance(refs,list) or not refs or any(x not in hashes for x in refs):
                    issues.append("Missing grounded evidence reference: "+k);continue
                states[k]=v["status"];findings[k]=v["finding"]
    failed_review=any(v=="fail" for v in states.values())
    approved=not failed and not issues and all(v=="pass" for v in states.values())
    status="accepted" if approved else "failed" if failed or failed_review else "not_accepted_pending_review"
    return {"status":status,"accepted":approved,"technical_checks":technical_checks,
            "failed_technical_checks":failed,"review_status":states,"review_findings":findings,
            "review_errors":issues,"evidence_sha256":hashes,
            "scope":"Technical tests do not certify scientific or educational quality. Independent review required for exact artifact."}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("scalar-revision"))
    p.add_argument("--studio",type=Path,default=Path("revised-studio-proof"))
    p.add_argument("--review",type=Path)
    p.add_argument("--geometry-audit",type=Path)
    p.add_argument("--out",type=Path,default=Path("acceptance-report.json"))
    p.add_argument("--require-accepted",action="store_true")
    a=p.parse_args()
    review=json.loads(a.review.read_text()) if a.review else None
    result=assess(a.root,a.studio,review,a.geometry_audit)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False))
    print(json.dumps(result),flush=True)
    if a.require_accepted and not result["accepted"]:raise SystemExit(1)
if __name__=="__main__":main()
