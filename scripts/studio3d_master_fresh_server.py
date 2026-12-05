"""Test-only observation of an unchanged master generator; ablate source images at geometry calls only."""
import os,json,hashlib,base64
from pathlib import Path
from scripts.studio3d_pinned_server import app,providers,provider,model
original=providers.route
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
    stage="functional_blueprint" if text.startswith("Interpret the actual original PDF") else "geometry" if text.startswith("Construct a detailed, recognizable original model") else "geometry_delta" if text.startswith("Append ONLY missing declared components") else "geometry_repair" if text.startswith("Correct ONLY the failing component module") else "ai_motion" if text.startswith("Animate the already constructed, locked scene") else "other"
    geometry_stage=stage in ("geometry","geometry_delta","geometry_repair")
    available=[{"page":x["page"],"sha256":sha(base64.b64decode(x["data"]))} for x in list(getattr(prompt,"declic_images",()))[:3]]
    # Preserve the prompt text, newly generated blueprint, source text, model,
    # budgets, temperature and renderer exactly. Only remove attached pixels
    # during geometry construction and its scoped repairs in this test arm.
    sent=text if policy=="text-guided" and geometry_stage else prompt
    delivered=[{"page":x["page"],"sha256":sha(base64.b64decode(x["data"]))} for x in list(getattr(sent,"declic_images",()))[:3]]
    stem="request-"+str(sequence).zfill(2)
    (root/(stem+".txt")).write_text(text,encoding="utf-8")
    record={"sequence":sequence,"stage":stage,"geometry_stage":geometry_stage,"prompt_sha256":sha(text.encode()),"prompt_chars":len(text),"available_images":available,"sent_images":delivered,"provider":provider,"model":model,"requested_budget":budget,"gemini_max_output_tokens":max(6000,budget),"temperature":0.4,"archived_blueprint":False}
    raw_count=0
    def capture(raw):
        nonlocal raw_count
        raw_count+=1
        if isinstance(raw,str):(root/(stem+"-response-"+str(raw_count)+".txt")).write_text(raw,encoding="utf-8")
        return validator(raw)
    try:
        result=await original(sent,capture,budget,**kwargs)
        record["parsed"]=bool(result)
        return result
    finally:
        record["raw_response_count"]=raw_count
        with (root/"generation-requests.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps(record)+"\n")
providers.route=audited
