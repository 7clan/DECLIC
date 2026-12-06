"""Trace original source delivery and directed relationships through generation.
Archive-only analysis; never treat an accepted schema as fidelity evidence.
"""
import json,zipfile,sys,hashlib
from pathlib import Path
out=Path("source-trace-proof");out.mkdir(exist_ok=True)
def edges(bp):
    cs=bp.get("components",[]);ids={c["id"] for c in cs if isinstance(c,dict) and isinstance(c.get("id"),str)}
    return {(c["id"],t) for c in cs if isinstance(c,dict) and c.get("id") in ids and isinstance(c.get("connects_to"),list) for t in c["connects_to"] if isinstance(t,str) and t in ids and t!=c["id"]}
def audit(d):
    lib=d.get("scientific_library") or {};accepted=lib.get("blueprint") or {}
    final=edges(accepted);stage=[]
    for a in lib.get("stage_attempts",[]):
        if a.get("stage") not in ("functional_blueprint","functional_blueprint_repair","blueprint_repair"):continue
        for raw in a.get("raw_responses",[]):
            try:bp=json.loads(raw)
            except (ValueError,TypeError):continue
            if not isinstance(bp,dict) or not isinstance(bp.get("components"),list):continue
            initial=edges(bp)
            stage.append({"stage":a.get("stage"),"raw_sha256":hashlib.sha256(raw.encode()).hexdigest(),"valid_directed_references":sorted(initial),"retained":sorted(initial&final),"missing_same_id_references":sorted(initial-final),"new_same_id_references":sorted(final-initial)})
    # Exact IDs are not semantic correspondence: renames are unresolved.
    images=lib.get("source_images",[])
    pages=[{"page":x.get("page"),"sha256":x.get("sha256")} for x in images if isinstance(x,dict)]
    return {"source_sha256":d.get("source_sha256"),"delivered_source_image_identity":pages,"accepted_component_ids":[c["id"] for c in accepted.get("components",[])],"accepted_directed_references":sorted(final),"stage_comparisons":stage,"scientific_certification":False,"limitations":["Exact-ID retention only; semantic renames require review.","An absent raw response is unavailable, not proof that nothing was forgotten.","Functional references are not automatically physical joints."]}
cases={}
for p in sys.argv[1:]:
    with zipfile.ZipFile(p) as z:
        d=json.loads(z.read(next(n for n in z.namelist() if n.rsplit("/",1)[-1]=="results.json")))
    cases[Path(p).stem]=audit(d)
(out/"source-trace-report.json").write_text(json.dumps(cases,indent=2))
print(json.dumps({k:{"accepted_directed_references":len(v["accepted_directed_references"]),"comparisons":len(v["stage_comparisons"]),"source_pages":len(v["delivered_source_image_identity"])} for k,v in cases.items()},indent=2))
