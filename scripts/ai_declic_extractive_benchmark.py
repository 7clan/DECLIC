"""Real university PDF text-layer benchmark; no claim of end-to-end 3D generation."""
import hashlib,json,os,time,resource,sys
from pathlib import Path
from app.ai_declic_reader import open_model,normalize
from app.ai_declic_extractive import retrieve_pages,extract_candidates,interpret_candidates
import spacy
nlp=spacy.load("en_core_web_sm",disable=["ner"])
OUT=Path("ai-declic-reader-proof");OUT.mkdir(exist_ok=True)
cases=[
    ("arm","Identify physical components of the two-link articulated manipulator.", "9f85e06dcb28e08b65cc45b4101132fbdb4f2873655f5efb1ffe1c32d55709b0", [["base"],["link"],["joint"],["end effector","end-effector"]]),
    ("heart","Identify physical components involved in the cardiac cycle.","d76d48f487af8f23ce494f89f2436f19efaf1b9f999a9704d5f21bf66d8d697a",[["atrium","atria"],["ventricle"],["valve"],["aorta"]]),
    ("pump","Identify physical components of a centrifugal pump.","a88e51547fd8368b35fa08aa54e6a90d952257753f02db5de132674cb841631b",[["impeller"],["casing","volute"],["inlet","suction"],["outlet","discharge"]]),
    ("nephron","Identify physical components of the nephron and filtration mechanism.","e759c49aec48a44586d85f728e9643501c7d97c89ecd4799c50a4ec603ba9eab",[["glomerul"],["bowman"],["tubule"],["henle"],["collecting"]]),
]
model,identity=open_model(sys.argv[1])
class SelectiveModel:
    """Same pinned weights; stricter generic selection, no subject target hints."""
    def __init__(self, model): self.model=model
    def create_chat_completion(self, **kwargs):
        messages=[dict(m) for m in kwargs["messages"]]
        messages[-1]["content"] += "\\nReject abstract quantities, coordinate variables, malformed equation fragments, lecture topics and broad categories. Select only the most relevant source-supported physical objects; choose fewer or none when uncertain. Maximum three IDs, not a quota."
        kwargs["messages"]=messages
        response_format=json.loads(json.dumps(kwargs["response_format"]))
        response_format["schema"]["properties"]["ids"]["maxItems"]=3
        kwargs["response_format"]=response_format
        kwargs["max_tokens"]=50
        return self.model.create_chat_completion(**kwargs)

report={"model":identity,"cases":{},"cpu_threads":2,"context_tokens":4096,"gpu_layers":0,"cloud_inference_calls":0,"scope":"text evidence extraction only; target concepts are evaluation hints from prior lesson tasks, not gold labels","scientific_certification":False}
for name,question,digest,groups in cases:
    pdf=Path(sys.argv[2])/(name+".pdf")
    assert hashlib.sha256(pdf.read_bytes()).hexdigest()==digest,(name,"source changed")
    start=time.perf_counter()
    pages,docs=retrieve_pages(nlp,pdf,question)
    candidates=extract_candidates(pages,docs)
    extraction=time.perf_counter()-start
    baseline={"grounded_candidates":[],"seconds":None}
    try:
        baseline=interpret_candidates(model,pages,candidates,question)
        result=interpret_candidates(SelectiveModel(model),pages,candidates,question)
    except (ValueError,RuntimeError,TypeError) as e:
        result={"status":"inference_error","error":str(e),"grounded_candidates":[],"scientific_certification":False}
    names=[normalize(r["name"]) for r in result["grounded_candidates"]]
    baseline_names=[normalize(r["name"]) for r in baseline["grounded_candidates"]]
    # Score only evidence-backed names, never ungrounded output or prompt text.
    candidate_names=[normalize(r["name"]) for r in candidates]
    matches=[{"concept":g,"found":any(term in n for n in names for term in g),"candidate_available":any(term in n for n in candidate_names for term in g),"retrieved_text_available":any(term in normalize(p["text"]) for p in pages for term in g)} for g in groups]
    (OUT/(name+".json")).write_text(json.dumps({"source_sha256":digest,"question":question,"selected_pages":pages,"candidate_inventory":candidates,"result":result,"baseline":baseline,"lesson_target_matches":matches},indent=2))
    report["cases"][name]={"status":result["status"],"grounded_candidates":result["grounded_candidates"],"candidate_count":len(candidates),"baseline_selected_count":len(baseline_names),"baseline_target_groups":sum(any(term in n for n in baseline_names for term in g) for g in groups),"baseline_inference_seconds":baseline.get("seconds"),"rejected_count":len(result.get("rejected",[])),"lesson_target_matches":matches,"retrieval_seconds":extraction,"inference_seconds":result.get("seconds"),"usage":result.get("usage"),"source_sha256":digest}
    report["peak_process_rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
    (OUT/"reader-report.json").write_text(json.dumps(report,indent=2))
all_matches=[m for c in report["cases"].values() for m in c["lesson_target_matches"]]
report["target_coverage"]={"total":len(all_matches),"retrieved":sum(m["retrieved_text_available"] for m in all_matches),"candidates":sum(m["candidate_available"] for m in all_matches),"selected":sum(m["found"] for m in all_matches),"previous_selected":0}
report["acceptance"]={"minimum_selected":8,"minimum_each_document":1,"semantic_precision_review":"pending; substring target coverage is only a proxy","comparison":"full selection versus stricter three-per-batch limit; same candidates and weights; no latency or precision claim until measured"}
(OUT/"reader-report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
assert report["target_coverage"]["selected"]>=8 and all(any(m["found"] for m in c["lesson_target_matches"]) for c in report["cases"].values()),"Insufficient source-grounded target coverage"
