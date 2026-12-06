"""Test-only observation of an unchanged master generator; ablate source images at geometry calls only."""
import os,json,hashlib,base64
from pathlib import Path
from scripts.studio3d_pinned_server import app,providers,provider,model
import asyncio,httpx
from scripts.gemini_quota_fallback import GeminiFallback,MODELS,eligible_models
pinned=providers.route
assert provider=="gemini" and model==MODELS[0]
assert os.getenv("DECLIC_GEMINI_STAGE_FAILOVER")=="1"
fallback=None
catalog_lock=asyncio.Lock()
async def get_fallback():
    global fallback
    async with catalog_lock:
        if fallback is None:
            catalog=await providers.list_gemini_models()
            candidates=eligible_models(catalog)
            fallback=GeminiFallback(models=candidates)
            (root/"gemini-model-catalog.json").write_text(json.dumps({"status":catalog.get("status"),"listed_candidates":[x for x in catalog.get("models",[]) if x.get("id") in MODELS],"enabled_candidates":candidates,"generation_verified_by_listing":False},indent=2),encoding="utf-8")
        return fallback
async def original(prompt,validator,budget=3000,**kwargs):
    if kwargs.get("role","lesson") not in ("lesson","scene3d","custom3d"):return await pinned(prompt,validator,budget,**kwargs)
    if providers.mode() not in ("cloud","hybrid"):return None
    key=os.getenv("GEMINI_API_KEY") or os.getenv("GEMEINI")
    if not key:raise RuntimeError("Gemini audit credential missing")
    request_sequence=sequence
    async with httpx.AsyncClient(timeout=httpx.Timeout(45,connect=6,read=180),trust_env=False) as client:
        async def complete(candidate):
            return await asyncio.wait_for(providers.complete(client,"gemini",candidate,key,prompt,budget),timeout=210)
        def emit(event):
            receipt={"request_sequence":request_sequence,"role":kwargs.get("role","lesson"),**event}
            with (root/"gemini-fallback.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps(receipt)+"\n")
            print("GEMINI_FALLBACK",json.dumps(receipt),flush=True)
        selected=await get_fallback()
        return await selected.route(complete,validator,emit)
root=Path(os.environ.get("DECLIC_PROOF_OUT","engine-pdf-3d-proof"))
root.mkdir(parents=True,exist_ok=True)
policy=os.environ["DECLIC_IMAGE_POLICY"]
assert policy in ("source-images","text-guided")
assert not any(os.getenv(k) for k in ("DECLIC_ARCHIVED_BLUEPRINT","DECLIC_STRUCTURAL_REPLAY","DECLIC_LIBRARY_REPLAY_RESPONSE","DECLIC_ZERO_AI_REPLAY","DECLIC_HELPER_VARIANT"))
sequence=0
def sha(b):return hashlib.sha256(b).hexdigest()
async def audited(prompt,validator,budget=3000,**kwargs):
    global sequence
    if kwargs.get("role")!="custom3d":return await original(prompt,validator,budget,**kwargs)
    sequence+=1
    text=str(prompt)
    stage=("functional_blueprint_recovery" if "\nReturn a populated strict JSON instance, not schema definitions." in text else "functional_blueprint") if text.startswith("Interpret the actual original PDF") else ("geometry_repair" if "\nRepair the original response\u0027s JSON syntax or schema" in text else "geometry") if text.startswith("Construct a detailed, recognizable original model") else "geometry_delta" if text.startswith("Append ONLY missing declared components") else "geometry_repair" if text.startswith("Correct ONLY the failing component module") else "ai_motion" if text.startswith("Animate the already constructed, locked scene") else "other"
    if text.startswith("Independently inspect the delivered source figures"):stage="scientific_feature_plan"
    elif text.startswith("Review every locked feature ID"):stage="scientific_feature_review"
    elif text.startswith("Compare the actual rendered model"):stage="source_visual_delta"
    elif text.startswith("Compare these three images"):stage="source_visual_comparison"
    geometry_stage=stage in ("geometry","geometry_delta","geometry_repair","source_visual_delta","source_visual_comparison")
    available=[{"page":x["page"],"sha256":sha(base64.b64decode(x["data"]))} for x in list(getattr(prompt,"declic_images",()))[:3]]
    # Preserve the prompt text, newly generated blueprint, source text, model,
    # budgets, temperature and renderer exactly. Only remove attached pixels
    # during geometry construction and its scoped repairs in this test arm.
    sent=text if policy=="text-guided" and geometry_stage else prompt
    delivered=[{"page":x["page"],"sha256":sha(base64.b64decode(x["data"]))} for x in list(getattr(sent,"declic_images",()))[:3]]
    stem="request-"+str(sequence).zfill(2)
    (root/(stem+".txt")).write_text(text,encoding="utf-8")
    record={"sequence":sequence,"stage":stage,"geometry_stage":geometry_stage,"prompt_sha256":sha(text.encode()),"prompt_chars":len(text),"available_images":available,"sent_images":delivered,"provider":provider,"primary_model":model,"requested_budget":budget,"gemini_max_output_tokens":max(6000,budget),"temperature":0.4,"archived_blueprint":False}
    raw_count=0
    def capture(raw):
        nonlocal raw_count
        raw_count+=1
        if isinstance(raw,str):(root/(stem+"-response-"+str(raw_count)+".txt")).write_text(raw,encoding="utf-8")
        return validator(raw)
    try:
        result=await original(sent,capture,budget,**kwargs)
        record["parsed"]=bool(result)
        record["selected_model"]=result[2] if result else None
        return result
    finally:
        record["raw_response_count"]=raw_count
        with (root/"generation-requests.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps(record)+"\n")
providers.route=audited
