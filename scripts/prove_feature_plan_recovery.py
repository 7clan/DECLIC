import sys,zipfile,json
from pathlib import Path
from app.scientific_feature_ledger import recover_plan_records,assert_locked
from app.structural_scene3d import Blueprint
with zipfile.ZipFile(sys.argv[1]) as z:
    d=json.loads(z.read(next(n for n in z.namelist() if n.endswith("/results.json"))))
lib=d["scientific_library"]
plan=Blueprint.model_validate(lib["blueprint"])
raw=json.loads(next(a for a in lib["stage_attempts"] if a["stage"]=="scientific_feature_plan")["raw_responses"][0])
pages={p["page"] for p in lib["source_images"]}
revised,ledger=recover_plan_records(plan,raw,pages)
assert_locked(ledger)
assert ledger["planning_recovery"]["accepted_feature_count"]==6,ledger
assert len(ledger["planning_recovery"]["repairs"])==2,ledger
assert revised.components[:len(plan.components)]==plan.components
out=Path("partial-plan-proof");out.mkdir(exist_ok=True)
(out/"actual-building-recovery.json").write_text(json.dumps({"source_sha256":d["source_sha256"],"original_raw":raw,"ledger":ledger,"source_pages":sorted(pages),"no_ai_calls":True},indent=2))
print(json.dumps(ledger["planning_recovery"],indent=2))


# Verify retrieval across independent reads using the actual archived recovery.
from app.scientific_failure_memory import save_failure_receipt,recall_failure_codes
import hashlib
report_file=out/"actual-building-recovery.json"
identity={"source_sha256":d["source_sha256"],"context_sha256":hashlib.sha256(json.dumps({"source_pages":sorted(pages),"scope":"archived-building-plan-only"},sort_keys=True).encode()).hexdigest(),"scope_sha256":hashlib.sha256(b"isolated-offline-proof").hexdigest()}
store=out/"failure-memory"
save_failure_receipt(store,identity,ledger,hashlib.sha256(report_file.read_bytes()).hexdigest())
recall=recall_failure_codes(store,identity)
assert "invalid_tool_assignment_recovered" in recall["codes"]
assert recall_failure_codes(store,{**identity,"scope_sha256":"0"*64})["report_count"]==0
(out/"failure-recall-proof.json").write_text(json.dumps(recall,indent=2))
