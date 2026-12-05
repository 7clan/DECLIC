"""Isolated ICM experiment; baseline server and generator stay byte-identical."""
import json,os
from scripts import studio3d_master_fresh_server as base
from app.library_structural import ImagePrompt
from scripts.icm_scientific_router import route,digest
policy=os.environ["DECLIC_ICM_POLICY"]
assert policy in ("control","icm")
original=base.providers.route
async def routed(prompt,validator,budget=3000,**kwargs):
    if kwargs.get("role")!="custom3d":return await original(prompt,validator,budget,**kwargs)
    text=str(prompt)
    addition,receipt=route(text)
    use=policy=="icm" and bool(addition)
    sent=ImagePrompt(text+addition,getattr(prompt,"declic_images",())) if use else prompt
    record={**receipt,"policy":policy,"applied":use,"base_sha256":digest(text),"sent_sha256":digest(str(sent)),"sequence":base.sequence+1,"extra_chars":len(addition) if use else 0}
    with (base.root/"icm-routing.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps(record)+"\n")
    return await original(sent,validator,budget,**kwargs)
base.providers.route=routed
app=base.app
