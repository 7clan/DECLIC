"""First local, unstructured PDF-to-illustrative-scene trial.
The language model declares data only. Existing code creates every mesh and
animation. Source names are restricted to exact extracted candidates; geometry
and timing are explicitly schematic, not source measurements or certification.
No subject templates, external inference, or reuse of cloud-generated scenes.
"""
import json,sys,time,math,hashlib,resource
from pathlib import Path
import spacy
from app.ai_declic_reader import open_model,normalize
from app.ai_declic_geometry_codes import decode_geometry_codes
from app.ai_declic_plan_codes import motion_menu,decode_motion,selected_ids
from app.ai_declic_extractive import retrieve_pages,extract_candidates
from app.ai_declic_layout_selection import extract_layout_candidates,selection_consensus
from app.structural_scene3d import Blueprint,Graph
from app.library_structural import compile_lesson
from app.physical_behavior import PhysicalBehaviorModel
from app.scientific_library import evaluate

OUT=Path("ai-declic-unstructured-proof");OUT.mkdir(exist_ok=True)
model,identity=open_model(sys.argv[1])
nlp=spacy.load("en_core_web_sm",disable=["ner"])
manifest=json.loads(Path(sys.argv[2]).read_text())
report={"model":identity,"cloud_inference_calls":0,"scientific_certification":False,"cases":{}}
compiled={}
for case in manifest:
    name=case["name"];pdf=Path(case["pdf"]);question=case["question"]
    start=time.perf_counter()
    row={"scope":"illustrative source-grounded candidate scene; not measured geometry or physics","question":question}
    report["cases"][name]=row
    try:
        digest=hashlib.sha256(pdf.read_bytes()).hexdigest()
        assert digest==case["sha256"],"source identity mismatch"
        pages,docs=retrieve_pages(nlp,pdf,question,limit=8,include_zero=True)
        candidates=extract_layout_candidates(nlp,pdf,pages,limit=36)
        if not candidates:raise ValueError("No layout-grounded candidates")
        by={i+1:r for i,r in enumerate(candidates)}
        row.update(source_sha256=digest,candidate_inventory=by)
        # First decide which source candidates are physical objects. Only then
        # ask for geometry and motion; reuse the same model and source evidence.
        selection_schema={"type":"object","properties":{"ids":{"type":"array","minItems":0,"maxItems":6,"items":{"type":"integer","enum":list(by)}}},"required":["ids"],"additionalProperties":False}
        def choose(order):
            select_prompt="Question: "+question+"\\nSelect distinct physical objects ONLY. Quantities, events, equations, headings, abstract states and processes are not physical parts. Select [] if no evidence. SOURCE "+json.dumps([{"id":i,"name":by[i]["name"],"evidence":by[i]["evidence"][:160]} for i in order],ensure_ascii=False)
            sel=model.create_chat_completion(messages=[{"role":"user","content":select_prompt}],response_format={"type":"json_object","schema":selection_schema},temperature=0,max_tokens=200,seed=42)
            raw=sel["choices"][0]["message"]["content"]
            return raw,json.loads(raw)["ids"]
        first_raw,first=choose(list(by))
        second_raw,second=choose(list(reversed(by)))
        row["selection_raw"]=first_raw;row["reordered_selection_raw"]=second_raw
        receipt=selection_consensus(first,second,set(by));row["selection_consensus"]=receipt
        chosen=receipt["stable_ids"];row["selected_candidate_ids"]=chosen
        if not chosen:raise ValueError("No order-stable physical candidate; no model fabricated")
        vec={"type":"array","minItems":3,"maxItems":3,"items":{"type":"integer","enum":list(range(-8,9))}}
        item={"type":"object","properties":{"id":{"type":"integer","enum":chosen},"parent":{"type":"integer","enum":[0,*chosen]},"shape":{"type":"string","enum":["box","sphere","cylinder","cone"]},"offset":vec,"size":{"type":"array","minItems":3,"maxItems":3,"items":{"type":"integer","enum":list(range(1,17))}},"motion_code":{"type":"string","enum":motion_menu()}},"required":["id","parent","shape","offset","size","motion_code"],"additionalProperties":False}
        schema={"type":"object","properties":{"parts":{"type":"array","minItems":len(chosen),"maxItems":len(chosen),"items":item}},"required":["parts"],"additionalProperties":False}
        prompt=("Task: "+question+"\\nConstruct each previously selected physical component exactly once. Shape: choose box for angular solid, sphere only for approximately spherical object, cylinder for axial round solid, cone for taper. No generic placeholder spheres. Parent 0 means root; other parents must be selected. Offset integer code -8..8, size code 1..16, each half a scene unit. Motion code fixed or hinge/slide_axis_p/m_number, where number is half-unit magnitude, p positive and m negative. Example hinge_z_p2 means one radian about local Z. Only use motion justified by source. Code fixed means no motion. All dimensions and motion illustrative; never claim scientific measurements. Source selected components: "+json.dumps([{"id":i,"name":by[i]["name"],"evidence":by[i]["evidence"][:180]} for i in chosen],ensure_ascii=False))
        response=model.create_chat_completion(messages=[{"role":"system","content":"Return a compact scientific scene data object, not code."},{"role":"user","content":prompt}],response_format={"type":"json_object","schema":schema},temperature=0,max_tokens=950,seed=42)
        raw=response["choices"][0]["message"]["content"];row["raw_response"]=raw;row["usage"]=response.get("usage")
        data=json.loads(raw)["parts"];ids={p["id"] for p in data}
        row["selected_parts"]=data
        if ids!=set(chosen):raise ValueError("Geometry stage omitted or replaced selected components")
        if not 1<=len(data)<=6 or len(ids)!=len(data) or not ids<=set(by):raise ValueError("invalid part IDs")
        components=[];parts=[];constraints=[];states=[];calls=[];bindings=[]
        for i,p in enumerate(data):
            cid="p"+str(p["id"]);parent=p["parent"]
            if parent and (parent not in ids or parent==p["id"]):raise ValueError("invalid parent")
            r=by[p["id"]];kind=p["shape"];motion,axis,amount=decode_motion(p["motion_code"]);size,offset,_=decode_geometry_codes({**p,"amount":0})
            if len(size)!=3 or len(offset)!=3 or not all(math.isfinite(x) and .05<=x<=8 for x in size) or not all(math.isfinite(x) and abs(x)<=8 for x in offset):raise ValueError("invalid geometry")
            if axis not in "xyz" or len(axis)!=1 or not math.isfinite(amount) or abs(amount)>6.3:raise ValueError("invalid motion")
            shape={"kind":kind,"color":"#8fa5ba"}
            if kind=="box":shape["size"]=size
            elif kind=="sphere":shape["radius"]=size[0]/2
            elif kind in ("cylinder","cone"):shape.update(radius=size[0]/2,height=size[1])
            else:raise ValueError("unsupported shape")
            components.append({"id":cid,"name":r["name"][:80],"function":"Local source candidate; scientific relevance unverified","system_id":"assembly","connects_to":["p"+str(parent)] if parent else [],"source_basis":"Page "+str(r["page"])+": "+r["evidence"],"geometry_intent":"simple_primitive"})
            parts.append({"id":cid,"parent_id":"p"+str(parent) if parent else None,"local_offset":offset,"shapes":[shape],"label":r["name"][:80]})
            if motion=="fixed":
                if amount!=0:raise ValueError("fixed part has nonzero motion")
                continue
            if motion not in ("hinge","slide") or amount==0:raise ValueError("invalid motion declaration")
            sid="state"+str(i);tid="track"+str(i);unit="rad" if motion=="hinge" else "1"
            calls.append({"id":tid,"capability":"expression","operation":{"expression":repr(amount)+"*sin(2*pi*p)","unit":unit}})
            states.append({"id":sid,"unit":unit,"domain":[-abs(amount),abs(amount)],"rate_per_second":0,"cyclic":False})
            bindings.append({"state_id":sid,"track_id":tid})
            prop=("rotation." if motion=="hinge" else "position.")+axis
            val=sid if motion=="hinge" else repr(float(offset["xyz".index(axis)]))+"+"+sid
            constraints.append({"id":"motion"+str(i),"type":"custom_expression","target_component_id":cid,"params":{"inputs":[sid],"target_property":prop,"expression":val}})
        row["static_candidate_parts"]=parts
        if not constraints:
            row["selected_parts"]=data
            row["static_candidate_parts"]=parts
            raise ValueError("no locally inferred moving component; static geometry candidate archived, no animation fabricated")
        plan=Blueprint.model_validate({"systems":[{"id":"assembly","name":"Illustrative local reconstruction","function":"Unverified local PDF interpretation","parent_system_id":None}],"components":components,"missing_if_omitted_critique":["Source completeness and geometry require review"],"assumptions":["All geometry and timing illustrative; candidate semantics unverified"]})
        graph=Graph.model_validate({"parts":parts,"steps":[{"title":"Unverified local reconstruction","narration":"Illustrative local model from PDF text. Geometry and motion are unverified."}]})
        workspace=evaluate({"calls":calls,"parameters":[]})
        behavior=PhysicalBehaviorModel.model_validate({"state_variables":states,"constraints":constraints,"events":[],"telemetry_targets":[]})
        lesson,audit=compile_lesson(plan,graph,behavior,workspace,bindings)
        (OUT/(name+".json")).write_text(json.dumps({"lesson":lesson,"blueprint":plan.model_dump(mode="json"),"graph":graph.model_dump(mode="json"),"behavior":behavior.model_dump(mode="json"),"binding_audit":audit,"source_sha256":digest,"scientific_certification":False},indent=2))
        compiled[name]=[];row["status"]="compiled";row["selected_parts"]=data
    except Exception as exc:
        row["status"]="unavailable";row["error"]=str(exc)[:1000]
    row["seconds"]=time.perf_counter()-start
    (OUT/"report.json").write_text(json.dumps(report,indent=2))
(OUT/"expected-contracts.json").write_text(json.dumps(compiled))
report["peak_rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
(OUT/"report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
if not compiled:raise SystemExit("No valid locally generated unstructured scene")
