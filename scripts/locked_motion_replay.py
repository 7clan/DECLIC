"""Replay exact historical inputs through the latest compiler, without AI.
Only cases with no compiler-created tracer or anchor annotations are used.
Archive and compiler-generated render payloads remain separately recorded.
"""
import json,sys,zipfile,hashlib
from pathlib import Path
from app.structural_scene3d import Blueprint,Graph
from app.library_code_motion import compile_code_motion
out=Path("locked-replay-proof");out.mkdir(exist_ok=True)
cases={"run3-arm":15982736435,"run5-arm":15988143286,"current-arm":16010898210};report={};expected={}
prefix="return api.assembleGraph("
for name,aid in cases.items():
    with zipfile.ZipFile(Path(sys.argv[1])/(str(aid)+".zip")) as z:
        d=json.loads(z.read(next(n for n in z.namelist() if n.rsplit("/",1)[-1]=="results.json")))
    lib=d["scientific_library"];m=lib["motion_audit"];assert not m["added_illustrative_tracers"] and not m.get("proposed_waypoint_receipts")
    plan=Blueprint.model_validate(lib["blueprint"]);graph=Graph.model_validate(lib["graph"])
    frames=d["scene_phase_samples"][0]["graph"]["rest_frames"]
    lesson,audit,behavior,binding,p,g=compile_code_motion(plan,graph,m["intent"],measured_frames=frames)
    assert g==graph and p==plan and audit["geometry_definitions_preserved"]
    old=d["full_response"]["steps"][0]["code3d"];new=lesson["world_code"]
    def payload(code):
        assert code.startswith(prefix) and code.endswith(");")
        return json.loads(code[len(prefix):-2])
    before=payload(old);after=payload(new)
    assert before["parts"]==after["parts"],name
    report[name]={"artifact":aid,"source_sha256":d["source_sha256"],"same_parts":True,"same_payload":before==after,"archive_geometry_sha256":m["geometry_sha256"],"new_geometry_sha256":audit["geometry_sha256"],"changed_payload_keys":sorted(k for k in set(before)|set(after) if before.get(k)!=after.get(k)),"new_motion":behavior.model_dump(mode="json")}
    for tag,code in [("archive",old),("recompiled",new)]:
        key=name+"-"+tag
        (out/(key+".json")).write_text(json.dumps({"lesson":{"world_code":code}}));expected[key]=[]
(out/"expected-contracts.json").write_text(json.dumps(expected))
(out/"replay-report.json").write_text(json.dumps({"cases":report,"no_ai_calls":True,"scientific_certification":False},indent=2))
print(json.dumps({k:{"same_parts":r["same_parts"],"same_payload":r["same_payload"],"changed_payload_keys":r["changed_payload_keys"]} for k,r in report.items()},indent=2))
