"""Benchmark-only request evidence on the unmodified historical generator."""
import os,json,hashlib,base64
from pathlib import Path
from scripts.studio3d_pinned_server import app,providers,provider,model
original=providers.route
root=Path(os.environ.get("DECLIC_PROOF_OUT","engine-pdf-3d-proof"))
root.mkdir(parents=True,exist_ok=True)
sequence=0
archive=os.getenv("DECLIC_ARCHIVED_BLUEPRINT")
def sha(b):return hashlib.sha256(b).hexdigest()
async def audited(prompt,validator,budget=3000,**kwargs):
    global sequence
    if kwargs.get("role")!="custom3d":return await original(prompt,validator,budget,**kwargs)
    sequence+=1
    text=str(prompt)
    stage="functional_blueprint" if text.startswith("Interpret the actual original PDF") else "geometry" if text.startswith("Construct a detailed, recognizable original model") else "ai_motion" if text.startswith("Animate the already constructed, locked scene") else "other"
    use_archive=bool(archive and stage=="functional_blueprint" and sequence==1)
    images=list(getattr(prompt,"declic_images",()))[:3]
    image_receipts=[{"page":x["page"],"sha256":sha(base64.b64decode(x["data"]))} for x in images]
    if use_archive:
        assert os.environ["EXPECTED_SHA256"]=="9f85e06dcb28e08b65cc45b4101132fbdb4f2873655f5efb1ffe1c32d55709b0"
        assert os.environ["DECLIC_TEST_QUESTION"] in text
        assert [x["sha256"] for x in image_receipts]==["e12bcaaf3998ec8c6e0915062c2ec4eafc6302e187a4b35e79f24805179c2c50","02207ab089a84a77e8d8ca18bda5848d3a43e5d00ced06ac0ba4b6d2a4b3e7d2","e65d4be128c08a4830cf2b964e338537ec4cd03caa7258ae52e3529bba56a40c"]
    stem="request-"+str(sequence).zfill(2)
    (root/(stem+".txt")).write_text(text,encoding="utf-8")
    record={"sequence":sequence,"stage":stage,"prompt_sha256":sha(text.encode()),"prompt_chars":len(text),"images":image_receipts,"provider":provider,"model":model,"requested_budget":budget,"gemini_max_output_tokens":max(6000,budget),"temperature":0.4,"archived_blueprint":use_archive}
    raw_count=0
    def capture(raw):
        nonlocal raw_count
        raw_count+=1
        if isinstance(raw,str):
            (root/(stem+"-response-"+str(raw_count)+".txt")).write_text(raw,encoding="utf-8")
        return validator(raw)
    try:
        if use_archive:
            result=(capture(Path(archive).read_text(encoding="utf-8")),provider,model)
        else:result=await original(prompt,capture,budget,**kwargs)
        record["parsed"]=bool(result)
        return result
    finally:
        record["raw_response_count"]=raw_count
        with (root/"generation-requests.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps(record)+"\n")
providers.route=audited
