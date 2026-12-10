"""Replay a previously validated AI-authored plan, never count it as fresh AI."""
import hashlib,json,shutil,sys
from pathlib import Path
import fitz
from app.source_evidence_index import build_index
from app.biological_motion import compile_motion

def load(p):return json.loads(p.read_text(encoding="utf-8"))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
def unique(xs):
    xs=list(xs)
    if len(xs)!=1:raise ValueError("Expected exact single source: "+str(xs))
    return xs[0]

def main(archive,previous,out):
    out.mkdir(parents=True,exist_ok=True)
    prior=load(previous/"motion-report.json")
    plan=load(previous/"authored-plan.json")
    track=load(previous/"original-track.json")
    original=load(previous/"track.json")
    asset=unique(p.parent for p in archive.rglob("track.json") if p.parent.name=="focused" and p.parent.parent.name=="library")
    pdf=unique(archive.rglob("source.pdf"));lesson=load(asset.parent.parent/"result.json")
    assert prior["decision"]=="animate" and plan["decision"]=="animate"
    assert sha(asset/"model.glb")==sha(previous/"model.glb")==prior["source_model_sha256"]
    assert sha(pdf)==lesson["document_sha256"]==prior["source_pdf_sha256"]
    assert load(asset/"track.json")==track
    with fitz.open(pdf) as doc:
        pages=[{"page":i+1,"text":p.get_text()} for i,p in enumerate(doc) if i+1 in lesson["source_pages"]]
    evidence=build_index(pages)
    compiled,report=compile_motion(track,plan,evidence)
    assert report["decision"]=="animate" and compiled["phases"]==original["phases"],"Replay changed previously verified motion"
    shutil.copy2(asset/"model.glb",out/"model.glb")
    save(out/"original-track.json",track);save(out/"track.json",compiled);save(out/"authored-plan.json",plan)
    report.update(source_model_sha256=sha(asset/"model.glb"),output_model_sha256=sha(out/"model.glb"),source_pdf_sha256=sha(pdf),source_selected_model=lesson["selected_model"],source_components=prior["source_components"],source_run=prior["source_run"],source_mode="archived_plan_replay",planner_stage="deterministic_replay",previous_motion_run=48552897567,previous_track_sha256=sha(previous/"track.json"),identical_prior_phases=True,fresh_ai_calls=0)
    save(out/"motion-report.json",report);print(json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":main(*(Path(x) for x in sys.argv[1:]))
