"""Measure recorded geometry; never certify appearance or physics automatically."""
import json,sys,os
from pathlib import Path
p=Path(sys.argv[1]); f=p/"results.json"
r=json.loads(f.read_text()) if f.exists() else {}
lib=r.get("scientific_library") or {}; graph=lib.get("graph") or {}
parts=graph.get("parts") or []; samples=r.get("scene_phase_samples") or []
receipts=((lib.get("geometry_audit") or {}).get("measured_geometry") or {}).get("geometry_capabilities") or []
if samples:receipts=samples[0].get("graph",{}).get("geometry_capabilities") or []
calls={}
for x in receipts:
    for k,v in x.get("calls",{}).items():calls[k]=calls.get(k,0)+v
code=max((len(s.get("code3d") or "") for s in r.get("steps",[])),default=0)
videos=[x.name for x in p.glob("*.mp4") if x.stat().st_size]
ban=os.environ["DECLIC_BAN_REVOLVE"]=="1"
out={"variant":os.environ["DECLIC_GEOMETRY_VARIANT"],"large_budget":os.environ["DECLIC_GEOMETRY_BUDGET"]=="large","revolve_banned":ban,"pipeline":lib.get("pipeline"),"part_count":len(parts),"module_count":sum(bool(x.get("module_code")) for x in parts),"module_characters":sum(len(x.get("module_code") or "") for x in parts),"assembled_scene_characters":code,"helper_calls":calls,"helper_receipts_available":bool(receipts),"native_lathe_mentions":sum("LatheGeometry" in (x.get("module_code") or "") for x in parts),"phase_count":len(samples),"recording_error":r.get("error"),"generation":r.get("generation"),"videos":videos,"frame_files":[x.name for x in p.glob("*.png")],"visual_quality_verified":False,"scientific_certification":False}
out["completed_recording"]=len(samples)==81 and not r.get("error") and bool(videos)
out["ban_verified"]=None if not ban else bool(receipts and calls.get("revolve",0)==0)
(p/"geometry-ablation-audit.json").write_text(json.dumps(out,indent=2));print(json.dumps(out))
if not out["completed_recording"] or (ban and not out["ban_verified"]):raise SystemExit("Complete recorded geometry evidence not demonstrated")
