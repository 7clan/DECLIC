"""Prepare a disposable CI checkout for a controlled geometry ablation.

Only geometry size limits and the availability of one geometry helper change.
Worker isolation, execution deadlines, motion mode and provider stay unchanged.
"""
import os
from pathlib import Path

large=os.environ["DECLIC_GEOMETRY_BUDGET"]=="large"
ban=os.environ["DECLIC_BAN_REVOLVE"]=="1"

def edit(path, pairs):
    p=Path(path); s=p.read_text()
    for old,new in pairs:
        if old not in s:raise RuntimeError(f"Missing expected source in {path}: {old[:90]}")
        s=s.replace(old,new)
    p.write_text(s)

if large:
    edit("app/structural_scene3d.py",[
        ('module_code: str=Field(default="",max_length=5000)','module_code: str=Field(default="",max_length=60000)'),
        ("len(code)>24000","len(code)>240000")])
    edit("app/custom_scene3d.py",[("len(raw)>180000","len(raw)>1000000"),("<=24000","<=240000")])
    edit("app/library_ai_motion.py",[('len(lesson["world_code"])>24000','len(lesson["world_code"])>240000')])
    edit("app/automatic_rigid_relationships.py",[("len(code)>24000","len(code)>240000")])
    edit("app/static/studio3d-sandbox-entry.mjs",[("m.code.length>24000","m.code.length>240000")])
    edit("app/library_structural.py",[
        ("len(raw)>180000","len(raw)>1000000"),
        ("raw[:180000]","raw[:1000000]"),
        ("len(code)>5000","len(code)>60000"),
        ("len(code)>24000","len(code)>240000"),
        ("geometry_candidate,11000)","geometry_candidate,32768)"),
        ("lambda d:d,7500)","lambda d:d,32768)"),
        ("lambda d:patch_failed_geometry_module(graph,cid,d),4000)","lambda d:patch_failed_geometry_module(graph,cid,d),32768)"),
        ("Return compact JSON fitting the existing 24000-character assembled graph limit.","Use as much geometry detail as needed for a faithful model. The scene ceiling is 240000 characters and each module may contain up to 60000 characters. Do not simplify merely to save tokens. Avoid padding and unnecessary tessellation.")])

if ban:
    edit("app/library_geometry_contracts.py",[('    for r in ranked:\n        out.append','    for r in ranked:\n        if r["id"]=="revolve":continue\n        out.append')])
    edit("app/library_structural.py",[
        ('    geometry_contract=geometry_master_prompt(plan,question)','    geometry_catalogue=[r for r in geometry_catalogue if "api.revolve" not in encode(r) and r.get("id")!="revolve"]\n    geometry_contract=geometry_master_prompt(plan,question)'),
        ("api.revolve, ",""),
        ("A module receives THREE, group, api;","EXPERIMENT: api.revolve is unavailable. Use alternative helpers or native THREE geometry; use rotational surfaces only if the source supports symmetry. A module receives THREE, group, api;")])
    edit("app/static/studio3d-graph.mjs",[
        ("  const local=Object.freeze(helpers);",'  helpers.revolve=()=>{throw new Error("api.revolve disabled by geometry experiment")};\n  const local=Object.freeze(helpers);')])
print("Geometry ablation:", {"large":large,"ban_revolve":ban})
