"""Adapt external static references to the existing PDF lesson asset contract."""
import json,hashlib,shutil
from pathlib import Path
def prepare(folder,motion,library):
    folder=Path(folder);motion=Path(motion);library=Path(library);motion.mkdir(parents=True,exist_ok=True)
    receipt=json.loads((folder/"package-receipt.json").read_text(encoding="utf-8"))
    if receipt["kind"]!="external_static" or hashlib.sha256((folder/"model.glb").read_bytes()).hexdigest()!=receipt["model_sha256"]:raise ValueError("External model integrity mismatch")
    track=json.loads((folder/"track.json").read_text(encoding="utf-8"));assert len(track["phases"])==1
    dest=library/"focused";dest.mkdir(parents=True,exist_ok=True)
    for name in ("model.glb","track.json"):shutil.copy2(folder/name,dest/name)
    report={"meshes":track["meshes"],"phases":1,"static_reference":True,"scope":receipt["scope"],"directed_control":{"scope":"No physical solver or motion was executed."}}
    focus={"labels":track["labels"],"label_status":"source_metadata","focus_status":"source_metadata"}
    descriptor={"id":"focused","label":receipt["source"],"animated":False,"external_static":True,"source_url":receipt["source_url"],"scope":receipt["scope"],"attribution":[{"name":r["name"],"license":r["license"],"credit":r["attribution"],"source_url":r["source_url"]} for r in receipt["components"]]}
    for path,obj in ((motion/"reference-motion-report.json",report),(motion/"focus-plan.json",focus),(library/"catalogue.json",[descriptor])):
        path.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False),encoding="utf-8")
