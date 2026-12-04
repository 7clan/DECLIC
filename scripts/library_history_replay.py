"""Offline historical replay. A completed audit is not a recovered animation."""
import hashlib,json,sys,copy
from pathlib import Path
from zipfile import ZipFile
from app.structural_scene3d import Blueprint,Graph,missing_components
from app.library_structural import (geometry_candidate,normalize_identity_prefixes,
    normalize_progress_events,bind_states,compile_lesson)
from app.scientific_intent_compiler import normalize_intent,compile_intent
from app.intent_repair import repair_scope,public_scope
from app.physical_behavior import PhysicalBehaviorModel,compile_bound_behavior

def sha(b):return hashlib.sha256(b).hexdigest()
def dump(path,d):path.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False))
def failure(e):return {"status":"unresolved","error_type":type(e).__name__,"diagnostic":str(e)[:12000]}
def replay(case,archive,out):
    with ZipFile(archive) as z:
        info=z.getinfo("results.json")
        if info.file_size>20_000_000:raise ValueError("Historical report exceeds size limit")
        body=z.read(info)
    if sha(body)!=case["report_sha256"]:raise ValueError("Historical report hash mismatch: "+str(case["artifact"]))
    report=json.loads(body);lib=report["scientific_library"]
    plan=Blueprint.model_validate(lib["blueprint"])
    graph=Graph.model_validate(lib["graph"])
    before=graph.model_dump(mode="json")
    geometry,proposals=geometry_candidate(lib.get("original_graph",before))
    original_geometry=geometry.model_dump(mode="json")
    normalized,_,aliases=normalize_identity_prefixes(plan,geometry,proposals)
    locked=lambda g:[{k:v for k,v in p.items() if k not in ("id","parent_id","attachment")} for p in g.model_dump(mode="json")["parts"]]
    if locked(geometry)!=locked(normalized):raise AssertionError("Identity normalization altered locked geometry")
    for old,new in zip(geometry.parts,normalized.parts):
        if old.attachment is not None:
            a=old.attachment.model_dump(mode="json");b=new.attachment.model_dump(mode="json")
            a["target_id"]=aliases["aliases"].get(a["target_id"],a["target_id"])
            if a!=b:raise AssertionError("Attachment geometry altered")
    row={**case,"archive_sha256":sha(archive.read_bytes()),"report_verified":True,
         "source_sha256":report.get("source_sha256"),"geometry":{"missing_before":[x.id for x in missing_components(plan,geometry)],
         "missing_after":[x.id for x in missing_components(plan,normalized)],"identity_edits":aliases,"locked_geometry_preserved":True},
         "candidates":[],"scientific_certification":False}
    for stage in lib["stage_attempts"]:
        if stage["stage"] not in ("behavior_and_library","behavior_repair"):continue
        for raw in stage.get("raw_responses",[]):
            i=len(row["candidates"]);target=out/f"candidate-{i}.json.txt";target.write_text(raw)
            item={"stage":stage["stage"],"raw_sha256":sha(raw.encode()),"original_errors":stage.get("errors",[]),"normalizations":[]}
            try:d=json.loads(raw)
            except ValueError as e:
                item.update(baseline=failure(e),normalized_physics=failure(e),compiler=failure(e));row["candidates"].append(item);continue
            try:
                baseline=PhysicalBehaviorModel.model_validate(d["behavior"])
                compile_bound_behavior(baseline,graph)
                item["baseline"]={"status":"physical_compiled"}
            except (ValueError,KeyError,TypeError,AttributeError) as e:item["baseline"]=failure(e)
            try:
                prepared,edits=normalize_intent(d)
                b,event_edits=normalize_progress_events(prepared["behavior"])
                item["normalizations"]=edits+[{"kind":"redundant_progress_event",**x} for x in event_edits]
                physical=PhysicalBehaviorModel.model_validate(b)
                compile_bound_behavior(physical,graph)
                item["normalized_physics"]={"status":"physical_compiled"}
            except (ValueError,KeyError,TypeError,AttributeError) as e:item["normalized_physics"]=failure(e)
            try:
                behavior,lp,bindings,edits,workspace=compile_intent(d,graph,normalize_progress_events,bind_states)
                lesson,audit=compile_lesson(plan,graph,behavior,workspace,bindings)
                dump(out/f"compiled-{i}.json",lesson)
                item["compiler"]={"status":"compiled","binding_audit":audit,"normalizations":edits,
                                  "runtime_verified":False}
            except (ValueError,KeyError,TypeError,AttributeError) as e:item["compiler"]=failure(e)
            scope=repair_scope(d,item["compiler"].get("diagnostic",""),normalize_progress_events)
            item["scoped_repair"]=public_scope(scope) if scope is not None else None
            row["candidates"].append(item)
    if len(row["candidates"])!=case["response_count"]:raise ValueError("Historical candidate count changed")
    if graph.model_dump(mode="json")!=before or geometry.model_dump(mode="json")!=original_geometry:raise AssertionError("Historical inputs mutated")
    dump(out/"replay-report.json",row)
    return row

def main():
    manifest=json.loads(Path(sys.argv[1]).read_text());inputs=Path(sys.argv[2]);out=Path(sys.argv[3]);out.mkdir(parents=True,exist_ok=True)
    rows=[];errors=[]
    for case in manifest["cases"]:
        folder=out/str(case["artifact"]);folder.mkdir(exist_ok=True)
        try:rows.append(replay(case,inputs/(str(case["artifact"])+".zip"),folder))
        except Exception as e:errors.append({"artifact":case["artifact"],**failure(e)})
    candidates=[c for r in rows for c in r["candidates"]]
    summary={"archives_expected":len(manifest["cases"]),"archives_verified":len(rows),"candidates_replayed":len(candidates),
             "geometry_missing_before":sum(len(r["geometry"]["missing_before"]) for r in rows),
             "geometry_missing_after":sum(len(r["geometry"]["missing_after"]) for r in rows),
             "physical_compiled_before":sum(c["baseline"]["status"]=="physical_compiled" for c in candidates),
             "physical_compiled_after":sum(c["normalized_physics"]["status"]=="physical_compiled" for c in candidates),
             "full_compiler_recovered":sum(c["compiler"]["status"]=="compiled" for c in candidates),
             "still_unresolved":sum(c["compiler"]["status"]!="compiled" for c in candidates),
             "runtime_verified":0,"scientific_certification":False,"errors":errors}
    dump(out/"summary.json",summary);print(json.dumps(summary))
    # This gate measures evidence integrity and replay execution, not recovery.
    if errors or len(rows)!=len(manifest["cases"]) or len(candidates)!=sum(c["response_count"] for c in manifest["cases"]):raise SystemExit(1)
if __name__=="__main__":main()
