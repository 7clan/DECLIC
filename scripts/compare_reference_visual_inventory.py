"""Archive-only visual regression evidence. No AI generation, no runtime edits.
Compare exact source digests, per-component geometry inventory and motion probe
coverage. A lower primitive count is not itself a visual defect.
"""
import json,zipfile,sys,hashlib
from pathlib import Path
out=Path("visual-reference-proof");out.mkdir(exist_ok=True)
rows={}
for path in sys.argv[1:]:
    with zipfile.ZipFile(path) as z:
        name=next(n for n in z.namelist() if n.rsplit("/",1)[-1]=="results.json")
        raw=z.read(name);d=json.loads(raw)
        lib=d.get("scientific_library") or {};graph=lib.get("graph") or {};samples=d.get("scene_phase_samples") or []
        parts=graph.get("parts",[]);bp={x["id"]:x for x in (lib.get("blueprint") or {}).get("components",[])}
        inventory={p["id"]:p for p in (samples[0]["graph"].get("inventory",[]) if samples else [])}
        rows[Path(path).stem]={"report_sha256":hashlib.sha256(raw).hexdigest(),"source_sha256":d.get("source_sha256"),"phases":len(samples),"error":d.get("error"),"parts":[{"id":p["id"],"name":bp.get(p["id"],{}).get("name"),"geometry_intent":bp.get(p["id"],{}).get("geometry_intent"),"shape_kinds":[x["kind"] for x in p.get("shapes",[])],"module_chars":len(p.get("module_code","")),"actual_meshes":inventory.get(p["id"],{}).get("meshes")} for p in parts],"recording_files":[n for n in z.namelist() if n.endswith(".mp4")]}
assert len(rows)==4 and len({r["source_sha256"] for r in rows.values()})==1 and all(r["source_sha256"] for r in rows.values())
(out/"reference-visual-inventory.json").write_text(json.dumps({"scope":"archive-only comparison, no visual certification","rows":rows},indent=2))
print(json.dumps(rows,indent=2))
