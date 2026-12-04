"""Optional hybrid experiment: AI writes only animation code.

No numerical library calls, typed physical behavior, or motion library tracks.
Geometry is authored and reconciled by the unchanged structural library path.
Code executes only in the existing isolated browser worker.
"""
import json,hashlib
from .structural_scene3d import Graph,assemble_payload

def compile_ai_motion(plan,graph,raw):
    if not isinstance(raw,dict) or set(raw)!={"motion_code"} or not isinstance(raw["motion_code"],str) or not raw["motion_code"].strip():
        raise ValueError("Return exactly one nonempty motion_code string")
    if len(raw["motion_code"])>8000:raise ValueError("Motion code exceeds existing 8000 character limit")
    original=assemble_payload(plan,graph)
    candidate=Graph.model_validate({**graph.model_dump(mode="json"),"motion_code":raw["motion_code"]})
    lesson=assemble_payload(plan,candidate)
    prefix="return api.assembleGraph("
    before=json.loads(original["world_code"][len(prefix):-2])
    after=json.loads(lesson["world_code"][len(prefix):-2])
    assert before["parts"]==after["parts"] and original["steps"]==lesson["steps"]
    assert "behavior" not in after
    after["motion_mode"]="ai_authored_transform_only"
    lesson["world_code"]=prefix+json.dumps(after,ensure_ascii=False,separators=(",",":"),allow_nan=False)+");"
    if len(lesson["world_code"])>24000:raise ValueError("Hybrid graph exceeds existing worker limit")
    audit={"geometry_sha256":hashlib.sha256(graph.model_dump_json().encode()).hexdigest(),"geometry_definitions_preserved":True,"motion_sha256":hashlib.sha256(raw["motion_code"].encode()).hexdigest(),"motion_mode":"ai_authored_transform_only","library_motion_enabled":False,"scientific_certification":False}
    return lesson,audit
