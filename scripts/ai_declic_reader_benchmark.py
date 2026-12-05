"""Real university PDF text-layer benchmark; no claim of end-to-end 3D generation."""
import hashlib,json,os,time,resource,sys
from pathlib import Path
from app.ai_declic_reader import open_model,retrieve,interpret,normalize
OUT=Path("ai-declic-reader-proof");OUT.mkdir(exist_ok=True)
cases=[
    ("arm","Identify physical components of the two-link articulated manipulator.", "9f85e06dcb28e08b65cc45b4101132fbdb4f2873655f5efb1ffe1c32d55709b0", [["base"],["link"],["joint"],["end effector","end-effector"]]),
    ("heart","Identify physical components involved in the cardiac cycle.","d76d48f487af8f23ce494f89f2436f19efaf1b9f999a9704d5f21bf66d8d697a",[["atrium","atria"],["ventricle"],["valve"],["aorta"]]),
    ("pump","Identify physical components of a centrifugal pump.","a88e51547fd8368b35fa08aa54e6a90d952257753f02db5de132674cb841631b",[["impeller"],["casing","volute"],["inlet","suction"],["outlet","discharge"]]),
    ("nephron","Identify physical components of the nephron and filtration mechanism.","e759c49aec48a44586d85f728e9643501c7d97c89ecd4799c50a4ec603ba9eab",[["glomerul"],["bowman"],["tubule"],["henle"],["collecting"]]),
]
model,identity=open_model(sys.argv[1])
report={"model":identity,"cases":{},"cpu_threads":2,"context_tokens":4096,"gpu_layers":0,"cloud_inference_calls":0,"scope":"text evidence extraction only; target concepts are evaluation hints from prior lesson tasks, not gold labels","scientific_certification":False}
for name,question,digest,groups in cases:
    pdf=Path(sys.argv[2])/(name+".pdf")
    assert hashlib.sha256(pdf.read_bytes()).hexdigest()==digest,(name,"source changed")
    start=time.perf_counter()
    pages=retrieve(pdf,question)
    extraction=time.perf_counter()-start
    try:
        result=interpret(model,pages,question)
    except (ValueError,RuntimeError,TypeError) as e:
        result={"status":"inference_error","error":str(e),"grounded_candidates":[],"scientific_certification":False}
    names=[normalize(r["name"]) for r in result["grounded_candidates"]]
    # Score only evidence-backed names, never ungrounded output or prompt text.
    matches=[{"concept":g,"found":any(term in n for n in names for term in g)} for g in groups]
    (OUT/(name+".json")).write_text(json.dumps({"source_sha256":digest,"question":question,"selected_pages":pages,"result":result,"lesson_target_matches":matches},indent=2))
    report["cases"][name]={"status":result["status"],"grounded_candidates":result["grounded_candidates"],"rejected_count":len(result.get("rejected",[])),"lesson_target_matches":matches,"retrieval_seconds":extraction,"inference_seconds":result.get("seconds"),"usage":result.get("usage"),"source_sha256":digest}
    report["peak_process_rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
    (OUT/"reader-report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
# This workflow intentionally fails when no grounded candidates are extracted.
# A successful workflow is still not a certification of completeness.
assert any(c["grounded_candidates"] for c in report["cases"].values()),"No grounded component candidates"
