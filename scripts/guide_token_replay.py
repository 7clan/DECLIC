"""Replay measured Run 69 guide and quota evidence; no new simulation or AI."""
import hashlib,json,sys,zipfile
from app.causal_diagnostics import moving_guide_reference_audit
from app.behavior_patch import physical_scope
from app.gemini_retry import RequestPacer
path=sys.argv[1];digest=hashlib.sha256(open(path,"rb").read()).hexdigest()
assert digest=="3c7c3d88238ae42ab201b0183f5d1b053758348ffafd173b2826cb2129607da8"
with zipfile.ZipFile(path) as z:
    read=lambda n:json.loads(z.read(n))
    data=read("original-physics-final.json")
    coverage=read("original/source-process-coverage.json")
    frames=read("original-physical-candidate-2-causal-samples.json")["frames"]
    report=read("report.json")
rows,flags=moving_guide_reference_audit(data,frames,coverage["checks"])
assert len(frames)==81
moving=next(x for x in flags if x["code"]=="moving_guide_reference")
assert moving["constraint_id"]=="slide" and moving["guide_origin"]=="anchor_crank_pin"
assert len(moving["source_direction_conflicts"])==4 and moving["target_world_lateral_excursion"]>.9
assert any(x["code"]=="self_referential_bridge_endpoints" and x["constraint_id"]=="rod_connection" for x in flags)
scope=physical_scope(data,{}, {},{"diagnostics":flags},{},process=coverage)
assert {"slide","rod_connection"}<=set(scope["ids"]["constraints"])
quota=[x["quota_error"] for x in report["rate_limit_retries"] if x.get("http_status")==429]
assert any(v["quotaId"]=="GenerateContentInputTokensPerModelPerMinute-FreeTier" and v["quotaValue"]=="250000" for q in quota for v in q["quota_violations"])
# Stress replay uses recorded successful prompt sizes in a synthetic dense burst,
# not fabricated historical request timings or actual failed-request token counts.
sizes=[s["usage"]["promptTokenCount"] for s in report["stages"] if s.get("model")==report["model"] and s.get("usage",{}).get("promptTokenCount")]
now=[0.];p=RequestPacer(4.2,token_budgets={report["model"]:210000},clock=lambda:now[0],sleep=lambda d:now.__setitem__(0,now[0]+d))
reservations=[p.acquire(report["model"],n) for n in sizes]
assert all(r["reserved_input_tokens_60s"]<=210000 for r in reservations)
print(json.dumps({"archive_sha256":digest,"guide_observations":rows,"diagnostics":flags,
    "scoped_constraint_ids":scope["ids"]["constraints"],"quota":quota,"synthetic_dense_replay":reservations,
    "real_ai_calls":0,"new_physics_solve":False},indent=2))
