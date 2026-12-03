"""Run the opt-in live compiler and actual isolated worker on exact archives."""
import json,sys,hashlib
from zipfile import ZipFile
from pathlib import Path
from app.structural_scene3d import Blueprint,Graph
from app.unified_live_pipeline import build_unified_lesson,summarize_inspection
from scripts.studio3d_rest_inspection import inspect_assembled_world
from scripts.unified_archive_replay import PINNED

def run(name,path):
    out=Path("unified-browser-evidence");out.mkdir(exist_ok=True)
    sha=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert sha=={**PINNED,"stanford97":"0af08464c6acb5252223068144fa8b5fa8d04cc4ee9df01748c8680b33cbf05b"}[name]
    with ZipFile(path) as z:
        def read(s):
            matches=[n for n in z.namelist() if n==s or n.endswith("/"+s)]
            assert len(matches)==1,(s,matches)
            return json.loads(z.read(matches[0]))
        plan=Blueprint.model_validate(read("original-reconciled-blueprint.json"))
        graph=Graph.model_validate(read("original/original-construction.json"))
        raw=read("original-physics-planner-declaration-raw.json")
        frames=read("original-rest-frames.json")
    lesson,report=build_unified_lesson(plan,graph,raw,frames)
    (out/(name+"-lesson.json")).write_text(json.dumps(lesson))
    (out/(name+"-solver.json")).write_text(json.dumps(report))
    trace={}
    try:
        observed=inspect_assembled_world(lesson["world_code"],causal=True,inspection_only=True,unified_behavior=lesson["unified_behavior"],trace=trace)
    finally:
        (out/(name+"-browser-trace.json")).write_text(json.dumps(trace,indent=2))
    summary=summarize_inspection(observed)
    (out/(name+"-browser.json")).write_text(json.dumps({"summary":summary,"observed":observed}))
    print(name,json.dumps(summary),flush=True)
    assert summary["status"]=="compiled_and_sampled"
    assert not trace.get("page_errors"),trace["page_errors"]
    assert trace.get("sandbox_http_statuses")==[200],trace["sandbox_http_statuses"]
if __name__=="__main__":
    run(sys.argv[1],sys.argv[2])
