"""Recheck actual archived author failures using identical evidence and source.

No new AI calls or changes to authored coordinates. A successful normalization
is not necessarily a successful geometry audit or animation.
"""
import hashlib,json,sys
from pathlib import Path
import fitz
from app.source_evidence_index import build_index
from app.process_geometry import mesh_data
from app.process_reference_composition import compile_reference_scene
from app.process_authoring_contract import compile_authored,normalize_plan

def read(p):return json.loads(p.read_text())
def main(failed,reference,out):
    failed=Path(failed);reference=Path(reference);out=Path(out)
    folders=sorted((failed/"fresh-source/discovery").glob("loaded-*"))
    if len(folders)!=1:raise ValueError("Replay requires exact single archived source selection")
    receipt=read(folders[0]/"package-receipt.json");track=read(folders[0]/"track.json")
    model=reference/"process-proof/model.glb"
    assert hashlib.sha256(model.read_bytes()).hexdigest()==receipt["model_sha256"],"Different archived source geometry"
    assert track==read(reference/"process-proof/original-track.json"),"Different source track"
    pdf=failed/"fresh-source/source.pdf"
    meta=read(failed/"fresh-source/fresh-source.json")
    assert hashlib.sha256(pdf.read_bytes()).hexdigest()==meta["excerpt_sha256"]
    with fitz.open(pdf) as doc:evidence=build_index([{"page":i+1,"text":p.get_text()} for i,p in enumerate(doc)])
    geometry=mesh_data(model,track)
    bounds={gid:{"min":d["bounds"][0].tolist(),"max":d["bounds"][1].tolist()} for gid,d in geometry.items()}
    inventory=read(failed/"process-proof/source-geometry-inventory.json")
    results=[]
    for file in sorted((failed/"process-proof").glob("candidate-*.json")):
        if "error" in file.name:continue
        plan=read(file)
        record={"file":file.name,"representation":plan.get("representation","source")}
        try:
            _,r=compile_reference_scene(track,bounds,plan,evidence,geometry)
            record["previous"]={"status":r["geometry_guard"]["status"],"violations":r["geometry_guard"]["violations"]}
        except Exception as exc:record["previous"]={"error":type(exc).__name__+": "+str(exc)[:800]}
        try:
            normalized,changes=normalize_plan(plan,bounds,evidence,{},inventory)
            record["normalization"]={"status":"ok","changes":changes}
            _,r,_=compile_authored(track,bounds,plan,evidence,geometry,{},inventory,True)
            record["new"]={"status":r["geometry_guard"]["status"],"violations":r["geometry_guard"]["violations"],"representation":r.get("representation")}
        except Exception as exc:record["new"]={"error":type(exc).__name__+": "+str(exc)[:800]}
        results.append(record)
    assert results
    out.parent.mkdir(parents=True,exist_ok=True)
    result={"source_model_sha256":receipt["model_sha256"],"source_pdf_sha256":meta["excerpt_sha256"],"replayed_candidates":results,"scope":"Archived author plan replay, not fresh AI or rendered visual proof"}
    out.write_text(json.dumps(result,indent=2))
    print(json.dumps(result),flush=True)
if __name__=="__main__":main(*sys.argv[1:])
