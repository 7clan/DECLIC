"""Opt-in source acquisition and process-scene author. Same question, no presets."""
import asyncio,json,os,shutil,struct,sys
from pathlib import Path
import fitz,httpx,numpy as np
from app.experimental_gemini import complete
from app.source_evidence_index import build_index
from app.scientific_response_recovery import single_plan
from app.process_scene_recovery import prefer_revision
from app.process_reference_composition import LIBRARY,enrich_geometry_inventory
from app.process_authoring_contract import evidence_catalog,prompt_for,compile_authored,apply_plan_repairs
from scripts.specialist_model_agent import discover
from app.library_structural import ImagePrompt
from scripts.process_visual_feedback import (source_sheet,render_preview,image_record,review_prompt as rendered_review_prompt,validate_review,improvement,acceptance)
from functools import partial
from app.process_geometry import mesh_data,inspect_geometry,audit_scene
from app.process_motion_policy import required_mode,enforce_motion,enforce_compiled,schema_for,REQUIRED_GUIDE
from app.illustrative_motion import shared_groups
from scripts.biological_motion_fresh import run,sha,save

def load(p):return json.loads(p.read_text(encoding="utf-8"))
SCHEMA={"decision":"scene or static","reason":"explain actual visual scope","limitations":["explicit omissions"],"evidence_ids":["exact source IDs"],"duration":6,"reveal":[{"component":"exact loaded ID","mode":"transparent or section","opacity":.2,"axis":"x/y/z","position":.5}],"actors":[{"id":"unique ID","label":"schematic actor name","anchor":"exact loaded ID","shape":"sphere/ellipsoid/box/capsule","size":[.04,.04,.04],"color":"#rrggbb","count":1,"stagger":0,"internal":True,"evidence_ids":["exact IDs"],"keyframes":[{"phase":0,"position":[.5,.5,1],"scale":1,"visible":True},{"phase":1,"position":[.5,.5,.5],"scale":1,"visible":True}]}],"stages":[{"start":0,"label":"observable event","actors":["actor IDs"],"components":["loaded IDs"],"evidence_ids":["exact IDs"]}],"motion":"optional object with groups, waves, signals as documented; omit if unnecessary"}
MOTION={"groups":[{"components":["exact IDs"],"pivot":[0,0,0],"rotation_axis":[0,0,1],"keyframes":[{"phase":0,"scale":[1,1,1],"shift":[0,0,0],"angle_deg":0},{"phase":.5,"scale":[1.1,1.1,1.1],"shift":[0,0,0],"angle_deg":0},{"phase":1,"scale":[1,1,1],"shift":[0,0,0],"angle_deg":0}]}],"waves":[{"components":["exact IDs"],"origin":[0,0,0],"axis":[0,0,1],"start":-.3,"end":.3,"width":.12,"strength":-.15}],"signals":[{"components":["2 or more distinct IDs"],"label":"schematic activation"}]}
async def author(source,out):
    required=required_mode(os.getenv("DECLIC_REQUIRE_PROCESS_MOTION","0"))
    meta=load(source/"fresh-source.json");discovery=load(source/"discovery/result.json");decision=discovery["decision"]
    if decision["decision"]!="reuse":raise ValueError("Source acquisition unresolved: "+decision["reason"])
    folder=source/"discovery"/("loaded-"+str(discovery["loaded"].index(decision["id"])))
    receipt=load(folder/"package-receipt.json");model=folder/"model.glb";track=load(folder/"track.json")
    assert sha(model)==receipt["model_sha256"] and sha(source/"source.pdf")==meta["excerpt_sha256"]
    with fitz.open(source/"source.pdf") as doc: evidence=build_index([{"page":i+1,"text":p.get_text()} for i,p in enumerate(doc)])
    raw=model.read_bytes();size,typ=struct.unpack_from("<II",raw,12);assert raw[:4]==b"glTF" and typ==0x4E4F534A
    gltf=json.loads(raw[20:20+size]);bounds={};shape_profiles={}
    binary=memoryview(raw)[20+size+8:]
    for node in gltf["nodes"]:
        gid=node.get("name")
        if gid not in track["meshes"] or "mesh" not in node:continue
        acc=[gltf["accessors"][p["attributes"]["POSITION"]] for p in gltf["meshes"][node["mesh"]]["primitives"]]
        low=[min(a["min"][i] for a in acc) for i in range(3)];high=[max(a["max"][i] for a in acc) for i in range(3)]
        matrix=np.asarray(track["phases"][0]["world_transforms"][gid])
        from itertools import product
        points=np.asarray([(matrix@np.r_[p,1])[:3] for p in product(*zip(low,high))])
        bounds[gid]={"min":points.min(0).tolist(),"max":points.max(0).tolist(),"vertices":track["meshes"][gid]["vertices"]}
        # Sample actual mesh positions from the immutable GLB. Slice profiles
        # describe exterior surface extent only, never inferred lumen or openings.
        samples=[]
        for a in acc:
            if a.get("componentType")!=5126 or a.get("type")!="VEC3" or "bufferView" not in a:continue
            view=gltf["bufferViews"][a["bufferView"]];stride=view.get("byteStride",12)
            offset=view.get("byteOffset",0)+a.get("byteOffset",0)
            vertices=np.ndarray((a["count"],3),dtype="<f4",buffer=binary,offset=offset,strides=(stride,4))
            step=max(1,(len(vertices)+2999)//3000)
            pts=np.asarray(vertices[::step],dtype=float)
            samples.append(pts@matrix[:3,:3].T+matrix[:3,3])
        if samples:
            p=np.concatenate(samples);lo=np.asarray(bounds[gid]["min"]);hi=np.asarray(bounds[gid]["max"])
            q=(p-lo)/np.maximum(hi-lo,1e-9);profile={}
            for axis in range(3):
                slices=[]
                for i in range(8):
                    selected=q[(q[:,axis]>=i/8)&(q[:,axis]<(i+1)/8+1e-8)]
                    if len(selected):slices.append({"range":[i/8,(i+1)/8],"surface_min":np.round(selected.min(0),3).tolist(),"surface_max":np.round(selected.max(0),3).tolist(),"sample_count":len(selected)})
                profile["xyz"[axis]]=slices
            shape_profiles[gid]=profile
    geometry=mesh_data(model,track)
    geometry_inventory=enrich_geometry_inventory(geometry,inspect_geometry(geometry),track['phases'][0])
    save(out/"source-geometry-inventory.json",geometry_inventory)
    context={"geometry_inspection":geometry_inventory,"question":meta["question"],"components":receipt["components"],"source_bounds":bounds,"sampled_exterior_surface_slices":shape_profiles,"source_transforms":track["phases"][0]["world_transforms"],"shared_surfaces":shared_groups(track),"missing":decision.get("edits_needed",[])}
    # A single coherent interface and compact, exact evidence references.
    # The source evidence remains immutable; aliases resolve deterministically.
    aliases,catalog=evidence_catalog(evidence,meta["question"])
    for gid,item in geometry_inventory.items():
        for i,sample in enumerate(item["interior_envelope_samples"]):sample["id"]=gid+":sample:"+str(i)
    save(out/"source-geometry-inventory.json",geometry_inventory)
    save(out/"evidence-catalog.json",{"aliases":aliases,"catalog":catalog})
    # Slice profiles were long and repeated bounding information; retain
    # them as evidence but do not force the model to read every slice.
    concise={k:v for k,v in context.items() if k!="sampled_exterior_surface_slices"}
    # Inspect the actual retrieved reference before authoring. Source images
    # remain immutable; the same renderer is used for candidate comparison.
    pdf_sheet=source_sheet(source/"source.pdf",catalog,out/"source-pdf-contact.png")
    reference_sheet=await asyncio.to_thread(render_preview,out/"reference-preview",model,track,track,{"decision":"static"},False)
    source_images=[image_record(pdf_sheet,"source PDF excerpt"),image_record(reference_sheet,"actual retrieved source geometry")]
    prompt=prompt_for(meta["question"],catalog,concise,required)
    prompt+="\nAttached images: actual PDF excerpt and actual retrieved reference. Use their visible geometry and source information; do not infer invisible internal structures." 
    async def visual_review(p,t,r,name):
        sheet=await asyncio.to_thread(render_preview,out/name,model,track,t,r,required)
        task=rendered_review_prompt(meta["question"],concise,p,r,pdf_sheet,reference_sheet,sheet)
        async with httpx.AsyncClient(timeout=90,trust_env=False) as client:
            answer=validate_review(single_plan(await complete(client,"gemini",os.environ["DECLIC_AUTHOR_MODEL"],os.environ["GEMINI_API_KEY"],task,2000)))
        return answer,sheet
    def compile_checked(candidate,attempt):
        compiled,report,normalized=compile_authored(track,bounds,candidate,evidence,geometry,aliases,geometry_inventory,required)
        audit=report["geometry_guard"]
        save(out/("normalized-plan-"+attempt+".json"),normalized)
        save(out/("geometry-audit-"+attempt+".json"),audit)
        if audit["status"] in ("rejected","unverified"):
            raise ValueError("Geometry guard: "+"; ".join(audit["violations"])[:1800])
        return compiled,report,normalized
    save(out/"output-contract.json",{"required_motion":required,"static_allowed":not required,"preserve_reference":True,"authoring":"compact_exact_mode_contract"})
    diagnostic="";previous=None
    async with httpx.AsyncClient(timeout=90,trust_env=False) as client:
        for attempt in range(4):
            # Repair in place; only the final independent retry may re-author.
            # Do not force a different representation just because a field failed.
            repairing=previous is not None and previous.get("decision")=="scene" and attempt<3
            task=prompt
            if repairing:
                example={"repairs":[{"op":"replace","path":["actors",0,"size"],"value":[.04,.04,.04]}]}
                task+="\nREPAIR MODE: Prefer a targeted edit object like "+json.dumps(example)+". Example is syntax only; choose actual paths and values from the candidate and error. Use add/remove/replace, integer list indices, at most eight edits. Preserve all valid instructions, source IDs, evidence and representation. Explicitly tag world positions; do not invent geometry. If several errors are obvious, fix them together. If a structural representation is wrong or the repair format is impractical, return a complete corrected scene preserving all valid instructions.\nPrevious candidate: "+json.dumps(previous,ensure_ascii=False)
            elif previous is not None:
                task+="\nIndependent retry: choose any scientifically appropriate allowed representation, using the actual source and evidence. Avoid the recorded validation failures."
            response=await complete(client,"gemini",os.environ["DECLIC_AUTHOR_MODEL"],os.environ["GEMINI_API_KEY"],ImagePrompt(task+diagnostic,source_images),5000)
            (out/f"process-response-{attempt}.txt").write_text(response,encoding="utf-8")
            try:
                parsed=single_plan(response)
                if repairing and set(parsed)=={"repairs"}:
                    save(out/f"repair-{attempt}.json",parsed)
                    plan=apply_plan_repairs(previous,parsed)
                else:plan=parsed
                previous=plan
                save(out/f"candidate-{attempt}.json",plan)
                compiled,report,plan=compile_checked(plan,str(attempt))
                break
            except (ValueError,KeyError,TypeError,RuntimeError,StopIteration) as exc:
                diagnostic="\nRepair exact schema or representation error: "+str(exc)[:1000]
                if required:diagnostic+="\nStatic is not an accepted result. For targeted repairs keep the representation; for an independent retry use source or geometry-checked hybrid if feasible, otherwise explicitly separate schematic."
                save(out/f"candidate-error-{attempt}.json",{"error":str(exc)[:1800]})
                print(diagnostic,flush=True)
        else:raise ValueError("No valid required animation authored" if required else "No valid process scene authored")
    try:
        review,first_sheet=await visual_review(plan,compiled,report,"initial-render")
        save(out/"coverage-review.json",review)
    except Exception as exc:
        first_sheet=None
        save(out/"coverage-review.json",{"coverage":"unverified","visual_evidence":False,"error":type(exc).__name__,"detail":str(exc)[:500]})
    # Bounded correction after coverage review; keep original evidence and
    # do not claim that an advisory reviewer establishes scientific validity.
    first_review=load(out/"coverage-review.json")
    save(out/"initial-plan.json",plan)
    save(out/"initial-review.json",first_review)
    revision_status="not_needed"
    if first_sheet is not None and first_review.get("coverage") in ("partial","insufficient"):
        revision_status="attempted_no_valid_replacement"
        revision_prompt=prompt+"\nRevise the valid initial plan to address concrete visual gaps, using available capabilities only. Use the attached rendered defects as the primary evidence for repair; preserve the source model and scientifically useful geometry. A static source reference may become a scientifically meaningful visualization if that would answer the question. Preserve useful parts and do not invent verified anatomy or physics. Initial plan and review: "+json.dumps({"plan":plan,"review":first_review},ensure_ascii=False)
        try:
            async with httpx.AsyncClient(timeout=90,trust_env=False) as client:
                for attempt in range(2):
                    candidate_raw=await complete(client,"gemini",os.environ["DECLIC_AUTHOR_MODEL"],os.environ["GEMINI_API_KEY"],ImagePrompt(revision_prompt,source_images+[image_record(first_sheet,"actual original candidate render")]),6000)
                    (out/f"revision-response-{attempt}.txt").write_text(candidate_raw,encoding="utf-8")
                    try:
                        candidate=single_plan(candidate_raw);new_track,new_report,candidate=compile_checked(candidate,'revision-'+str(attempt))
                        break
                    except (ValueError,KeyError,TypeError,RuntimeError,StopIteration) as exc:
                        revision_prompt+="\nRepair exact validation issue: "+str(exc)[:600]
                else:raise ValueError("No valid revision")
            new_review,revision_sheet=await visual_review(candidate,new_track,new_report,"revision-render")
            save(out/"revision-plan.json",candidate);save(out/"revision-review.json",new_review)
            rank={"insufficient":0,"partial":1,"adequate":2}
            if improvement(first_review,new_review,report,new_report):
                plan,compiled,report=candidate,new_track,new_report
                save(out/"coverage-review.json",new_review);revision_status="selected_improved_rendered_coverage"
            else:revision_status="retained_initial"
        except Exception as exc:
            revision_status="revision_unavailable_or_invalid"
            save(out/"revision-error.json",{"type":type(exc).__name__,"message":str(exc)[:500]})
    enforce_motion(plan,required)
    enforce_compiled(compiled,report,required)
    report["required_motion"]=required
    report["revision_status"]=revision_status
    save(out/"geometry-guard.json",report["geometry_guard"])
    report["coverage"]=load(out/"coverage-review.json").get("coverage","unverified")
    report["rendered_review_required"]=True
    save(out/"source-shape-profiles.json",shape_profiles)
    shutil.copy2(model,out/"model.glb");shutil.copy2(folder/"track.json",out/"original-track.json")
    save(out/"track.json",compiled);save(out/"authored-plan.json",plan);save(out/"capability-library.json",LIBRARY)
    report.update(source_model_sha256=sha(model),output_model_sha256=sha(out/"model.glb"),source_pdf_sha256=sha(source/"source.pdf"),source_components=[{"id":c["id"],"name":c["name"]} for c in receipt["components"]],source_selected_model=decision["id"],source_run=int(os.getenv("GITHUB_RUN_ID","0")),source_mode="fresh_process_scene",question=meta["question"])
    save(out/"motion-report.json",report);print(json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":
    asyncio.run(run(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4],sys.argv[5],sys.argv[6],author_fn=author,discovery_fn=partial(discover,process_review=True),discovery_context="Select compatible actual source geometry that supports the requested process, including relevant connected structures and identifiable entrances, exits, cavities or passage geometry where available. Inspect alternate source models if the first is only an exterior shell and the question involves internal movement. Preserve the correct common source frame. Do not invent source openings or register unrelated meshes automatically. The subsequent process-scene author can add explicitly schematic supplementary material, reveal existing geometry, and choreograph qualitative motion; it cannot invent verified anatomy or perform physical simulation. Use the existing source tools; do not attempt tools from later stages."))
