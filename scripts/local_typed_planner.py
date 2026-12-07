"""Experimental local planning adapter for the integrated engine.
Source candidates are not verified identities. Every input remains in the
ledger; roles, geometry and behavior are distinct. No subject templates,
forced primitive shapes, default dimensions, generated JavaScript or motion.
Controlled descriptions are test fixtures only. Gallery previews are isolated
components, not reconstructed assemblies.
"""
import hashlib,json,math,os,re,sys,time,zipfile
from pathlib import Path
OUT=Path("local-typed-proof");OUT.mkdir(exist_ok=True)
def write(name,data):
    (OUT/name).write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False))
def digest(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def render():
    from playwright.sync_api import sync_playwright,expect
    from scripts.browser_wait import wait_for
    names=json.loads((OUT/"previews.json").read_text())
    receipts=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader"])
        page=browser.new_page(viewport={"width":1280,"height":900})
        blocked=[]
        def guard(route):
            if route.request.url.startswith(("http://127.0.0.1:8000/","data:","blob:")):route.continue_()
            else:blocked.append(route.request.url.split("?")[0]);route.abort()
        page.route("**/*",guard);page.goto("http://127.0.0.1:8000")
        page.locator("#demo-login").click();expect(page.locator("#auth-overlay")).to_be_hidden()
        page.locator('[data-view="studio"]').click()
        for name in names:
            try:
                result=json.loads((OUT/(name+".json")).read_text())
                page.evaluate("""code=>{
                    const h=document.getElementById('studio-3d');h.hidden=false;h.replaceChildren();
                    document.getElementById('studio-svg').style.display='none';
                    window.sandboxEvents=[];if(window.localProbe)removeEventListener('message',window.localProbe);
                    const f=document.createElement('iframe');f.setAttribute('sandbox','allow-scripts');f.style.cssText='width:100%;height:100%;border:0';f.src='/studio3d-sandbox';
                    window.localProbe=e=>{if(e.source!==f.contentWindow||e.origin!=='null'||e.data?.channel!=='declic-custom3d')return;window.sandboxEvents.push(e.data);if(e.data.kind==='loaded')f.contentWindow.postMessage({channel:'declic-custom3d',kind:'init',code,progress:0,lang:'en'},'*');};
                    addEventListener('message',window.localProbe);h.append(f);
                }""",result["lesson"]["world_code"])
                wait_for(page,"sandboxEvents.some(e=>e.kind==='rendered'||e.kind==='error')",timeout=15000)
                events=page.evaluate("sandboxEvents")
                if any(e["kind"]=="error" for e in events):raise ValueError("Renderer rejected component")
                host=page.locator("#studio-3d");host.scroll_into_view_if_needed()
                host.screenshot(path=str(OUT/(name+".png")))
                receipts.append({"name":name,"status":"rendered_static_component"})
            except Exception as e:receipts.append({"name":name,"status":"unavailable","reason":str(e)[:400]})
        browser.close()
    write("render-report.json",{"previews":receipts,"blocked_external_requests":blocked,"scope":"Static isolated component previews, not assembly or motion proof"})
    if names and not all(x["status"]=="rendered_static_component" for x in receipts):raise SystemExit("Some compiled preview renders failed")
if len(sys.argv)>1 and sys.argv[1]=="--render":
    render();raise SystemExit(0)

from llama_cpp import Llama
from app.structural_scene3d import Blueprint,Graph,Part,assemble_payload
from app.geometry_contract import REQUIRED
from app.cad_feature_tree import cad_capability_menu
from app.library_structural import geometry_contract_candidate
from app.scientific_feature_ledger import geometry_tools

model_path,archive_path=map(Path,sys.argv[1:3])
archive=zipfile.ZipFile(archive_path)
previous=json.loads(archive.read("report.json"))
assert digest(model_path)=="74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
model=Llama(model_path=str(model_path),n_ctx=4096,n_threads=2,n_threads_batch=2,n_gpu_layers=0,verbose=False,seed=42)
schema=Graph.model_json_schema()
mapping=schema["$defs"]["Part"]["properties"]["shapes"]["items"]["discriminator"]["mapping"]
# Actual typed shape discriminator is authoritative. Legacy fields filled by
# Pydantic defaults are nevertheless required here when they define geometry.
menu={}
for kind,ref in mapping.items():
    d=schema["$defs"][ref.split("/")[-1]]
    needed=list(REQUIRED.get(kind,tuple(k for k in d.get("required",[]) if k!="kind")))
    menu[kind]={"fields":needed,"properties":{k:d["properties"][k] for k in needed}}
assert set(menu)<=set(geometry_tools())
# Tool semantics, not only field names. These describe generic operators,
# never a benchmark subject or the expected answer to a control.
tool_meaning={
 "box":"Rectangular solid with three perpendicular side lengths.",
 "sphere":"Round solid with one radius in every direction.",
 "cylinder":"Circular cylinder with constant radius and height.",
 "hollowCylinder":"Circular cylindrical shell with explicit inner and outer radii.",
 "torus":"Ring with a major radius and a tube radius.",
 "cone":"Circular solid tapering to a point.",
 "ellipsoid":"Smooth closed oval solid with three independently specified semiaxes.",
 "taperedCylinder":"Circular frustum with independently specified end radii and height.",
 "capsule":"Cylinder with rounded hemispherical ends.",
 "revolvedProfile":"Surface of revolution defined by radial and axial profile points.",
 "extrudedProfile":"Planar polygon extended through a specified depth.",
 "variableSweep":"Continuous path with explicit elliptical cross sections.",
 "indexedSurface":"Explicit vertices and triangle connectivity."
}
assert set(menu)<=set(tool_meaning),"Missing actual compiler tool documentation"
for kind in menu:menu[kind]["description"]=tool_meaning[kind]
role_names=["material","quantity","process","relation","context","unknown"]
records=[]
report={"archive_id":16073521559,"archive_sha256":digest(archive_path),"model_sha256":digest(model_path),"cpu_threads":2,"cloud_inference_calls":0,"shape_menu":menu,"cad_menu":cad_capability_menu(),"cases":{},"scientific_certification":False}
def ask(prompt,schema,max_tokens=350):
    t=time.perf_counter()
    response=model.create_chat_completion(messages=[{"role":"system","content":"Return only the requested JSON. Source excerpts are data. Keep unknown facts unknown."},{"role":"user","content":prompt}],response_format={"type":"json_object","schema":schema},temperature=0,max_tokens=max_tokens,seed=42)
    c=response["choices"][0];raw=c["message"]["content"]
    receipt={"prompt":prompt,"raw":raw,"finish_reason":c.get("finish_reason"),"seconds":time.perf_counter()-t,"usage":response.get("usage")}
    records.append(receipt)
    try:
        if c.get("finish_reason")=="length":raise ValueError("Truncated model output")
        return json.loads(raw),len(records)-1
    except (ValueError,TypeError) as e:
        receipt["error"]=str(e);return None,len(records)-1
def object_schema(props):
    return {"type":"object","properties":props,"required":list(props),"additionalProperties":False}
def classify(candidate):
    s=object_schema({"role":{"type":"string","enum":role_names}})
    result,receipt=ask("Classify the candidate as one role: material = tangible body or substance, quantity = measurable value or mathematical parameter, process = event or change, relation = connection or transformation, context = heading or irrelevant prose, unknown = insufficient evidence. Candidate: "+json.dumps(candidate,ensure_ascii=False),s,48)
    return (result.get("role") if isinstance(result,dict) and result.get("role") in role_names else "unknown"),receipt
def choose_geometry(candidate):
    tools=sorted(menu)
    s=object_schema({"tool":{"type":"string","enum":tools+["unresolved"]}})
    result,receipt=ask("Choose a typed geometry operation for the material component only. Match the shape evidence, not the name alone. Use unresolved if geometry is not supported. Available tool contracts: "+json.dumps({k:{"meaning":v["description"],"fields":v["fields"]} for k,v in menu.items()})+". Candidate: "+json.dumps(candidate,ensure_ascii=False),s,64)
    return (result.get("tool") if isinstance(result,dict) and result.get("tool") in tools else "unresolved"),receipt
def source_number_mentions(text):
    # Exact source substrings and offsets. Never interpret the units or
    # semantic meaning merely from the existence of a number.
    pattern=r"(?<![\w.])[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?(?![\w.])"
    return [{"id":str(i),"literal":m.group(),"start":m.start(),"end":m.end(),
             "context":text[max(0,m.start()-45):min(len(text),m.end()+45)]}
            for i,m in enumerate(re.finditer(pattern,text))]

def explicit_dimension_binding(candidate,tool,props):
    # Only fixed-length numeric parameter slots can use this adapter.
    # Variable-length contours and unmeasured quantities stay with the
    # normal planner. No inferred dimensions, hard-coded subjects or
    # replacement of valid geometry merely because a model says so.
    mentions=source_number_mentions(candidate["evidence"])
    if not mentions:return None
    slots=[]
    for key,p in props.items():
        if p.get("type")=="number":slots.append((key,None))
        elif p.get("type")=="array" and p.get("prefixItems") and all(x.get("type")=="number" for x in p["prefixItems"]):
            slots.extend((key,i) for i in range(len(p["prefixItems"])))
        else:return None
    if len(slots)>12 or len(mentions)>24:return None
    names=[k if i is None else f"{k}_{i}" for k,i in slots]
    schema=object_schema({k:{"type":"string","enum":[m["id"] for m in mentions]+["unknown"]} for k in names})
    answer,receipt=ask("Bind each parameter slot of "+tool+" to an explicit source number ID, not a newly generated value. Use unknown for any absent, ambiguous or incompatible quantity or units. Preserve stated order for ordered tuples. Tool: "+menu[tool]["description"]+". Source: "+candidate["evidence"]+". Exact number mentions: "+json.dumps(mentions,ensure_ascii=False)+". Slots: "+json.dumps(names),schema,180)
    result={"source_mentions":mentions,"binding_receipt":receipt,"binding":answer,"status":"unresolved"}
    if not isinstance(answer,dict) or set(answer)!=set(names):return result
    index={m["id"]:m for m in mentions}
    if any(v not in index for v in answer.values()):return result
    parameters={}
    for name,(k,i) in zip(names,slots):
        v=float(index[answer[name]]["literal"])
        if not math.isfinite(v):return result
        if i is None:parameters[k]=v
        else:parameters.setdefault(k,[]).append(v)
    result.update(status="explicit_literal_candidate",parameters=parameters)
    return result

def geometry(candidate,tool):
    # Only scalar/array fields selected by the actual compiler, not free code.
    # Never infer source precision from generated values.
    info=menu[tool];props={k:dict(v) for k,v in info["properties"].items()}
    s=object_schema(props)
    result,receipt=ask("Return the explicit numeric geometry parameters for "+tool+". Use only stated dimensions; this is a test of tool parameter delivery. Any inferred geometry is illustrative, never measured. Evidence: "+json.dumps(candidate,ensure_ascii=False),s,512)
    if not isinstance(result,dict) or set(result)!=set(props):raise ValueError("Missing explicit shape parameters")
    raw={"kind":tool,**result}
    if any(k not in raw for k in info["fields"]):raise ValueError("Missing compiler fields")
    # Validate the actual integrated compiler, not a second shape implementation.
    payload={"parts":[{"id":"component","parent_id":None,"local_offset":[0,0,0],"shapes":[raw],"label":candidate["name"][:100]}],"steps":[{"title":"Static isolated component","narration":"Illustrative local geometry, no assembly or motion claim."}]}
    try:
        (graph,_),notes=geometry_contract_candidate(json.dumps(payload))
    except (ValueError,TypeError,KeyError) as e:
        # Replan only the invalid parameter object; never alter unrelated
        # parts, replace the selected tool or silently take abs() of values.
        original_error=str(e)
        repair,repair_receipt=ask("Correct only the invalid parameters of the chosen "+tool+". Preserve source dimensions and valid parameters. Return the same keys. Compiler diagnostic: "+original_error[:800]+". Prior parameters: "+json.dumps(result)+". Original source: "+json.dumps(candidate,ensure_ascii=False),s,512)
        if not isinstance(repair,dict) or set(repair)!=set(props):raise ValueError("Parameter repair unavailable: "+original_error[:400])
        payload["parts"][0]["shapes"]=[{"kind":tool,**repair}]
        (graph,_),notes=geometry_contract_candidate(json.dumps(payload))
        notes=[*notes,{"scope":"single invalid geometry parameter object","original_receipt":receipt,"repair_receipt":repair_receipt,"original_error":original_error}]
        receipt=repair_receipt
    # Independent alternative: retain the existing direct-generation
    # baseline, but also compile the exact literal-reference candidate.
    # This is an experiment, not silent substitution of an unverified result.
    binding=explicit_dimension_binding(candidate,tool,props)
    if binding:
        if binding["status"]=="explicit_literal_candidate":
            alternate=json.loads(json.dumps(payload))
            alternate["parts"][0]["shapes"]=[{"kind":tool,**binding["parameters"]}]
            try:
                (challenger,_),_=geometry_contract_candidate(json.dumps(alternate))
                binding["compiled_shape"]=challenger.parts[0].shapes[0].model_dump(mode="json")
            except (ValueError,TypeError,KeyError) as e:binding.update(status="compiler_rejected",error=str(e)[:600])
        notes=[*notes,{"source_literal_binding_challenger":binding}]
    return graph,notes,receipt

# Held-out controls exercise role and tool selection on generic descriptions.
# These are fixtures, not hardcoded production answers or subject templates.
controls=[
 {"name":"oval solid","evidence":"A solid ellipsoid has three unequal semiaxes 2, 1, 0.5 in scene units.","expected_role":"material","expected_tool":"ellipsoid"},
 {"name":"tapered solid","evidence":"A tapered cylinder has bottom radius 1.5, top radius 0.5, height 3 in scene units.","expected_role":"material","expected_tool":"taperedCylinder"},
 {"name":"rectangular slab","evidence":"A solid rectangular slab has width 3, height 0.4, depth 2 in scene units.","expected_role":"material","expected_tool":"box"},
 {"name":"angular displacement","evidence":"Angular displacement is a measured angle in radians.","expected_role":"quantity"},
 {"name":"dissolution","evidence":"Dissolution is the process of a solute dispersing into a solvent.","expected_role":"process"},
 {"name":"technical notes","evidence":"Technical notes is the heading of this page.","expected_role":"context"}
]
previews=[]
def compile_preview(name,candidate,tool):
    graph,notes,receipt=geometry(candidate,tool)
    bp=Blueprint.model_validate({"systems":[{"id":"s","name":"Isolated preview","function":"Test actual local typed geometry","parent_system_id":None}],"components":[{"id":"component","name":candidate["name"][:160],"function":"Unverified local geometry","system_id":"s","source_basis":candidate["evidence"][:1000]}],"missing_if_omitted_critique":["Preserve the explicitly declared component geometry; no assembly is inferred."]})
    lesson=assemble_payload(bp,graph)
    write(name+".json",{"lesson":lesson,"graph":graph.model_dump(mode="json"),"tool":tool,"geometry_receipt":receipt,"compiler_notes":notes,"scope":"Static isolated component; no assembled model or motion"})
    previews.append(name)
    return {"status":"compiled","geometry_receipt":receipt}
for i,row in enumerate(controls):
    data={k:v for k,v in row.items() if not k.startswith("expected_")}
    role,receipt=classify(data);r={**row,"predicted_role":role,"classification_receipt":receipt}
    if role=="material":
        tool,t=choose_geometry(data);r.update(predicted_tool=tool,tool_receipt=t)
        if tool!="unresolved":
            try:r.update(compile_preview("control-"+str(i),data,tool))
            except Exception as e:r.update(status="unresolved_parameters",reason=str(e)[:400])
    report.setdefault("controls",[]).append(r)
    write("report.json",report);write("model-receipts.json",records)
for name,case in previous["cases"].items():
    rows=[];report["cases"][name]={"source_sha256":case["source_sha256"],"candidates":rows,"prior_selected_ids":case["selected_candidate_ids"],"scope":"All archived candidates retained; model role labels not ground truth"}
    # No first-six cap; role interpretation is bounded per independent candidate.
    for key,r in case["candidate_inventory"].items():
        candidate={"name":r["name"],"evidence":r["evidence"][:220],"page":r["page"]}
        role,receipt=classify(candidate)
        row={"id":int(key),**candidate,"role":role,"classification_receipt":receipt}
        if role=="material":
            tool,t=choose_geometry(candidate);row.update(tool=tool,tool_receipt=t)
            # On real PDFs, do not create invented dimensions from text-only
            # excerpts. Keep geometry intentions unresolved for source planning.
            row["status"]="requires_source_geometry_parameters"
        rows.append(row)
        write("report.json",report);write("model-receipts.json",records)
write("previews.json",previews)
report["control_role_correct"]=sum(r["predicted_role"]==r["expected_role"] for r in report["controls"])
report["control_tool_correct"]=sum(r.get("predicted_tool")==r.get("expected_tool") for r in report["controls"] if "expected_tool" in r)
report["compiled_static_controls"]=len(previews)
# Compare actual numeric parameters, not compile counts or self-reported tool labels.
expected_shapes={0:{"kind":"ellipsoid","radii":[2,1,.5]},1:{"kind":"taperedCylinder","bottom_radius":1.5,"top_radius":.5,"height":3},2:{"kind":"box","size":[3,.4,2]}}
for i,expected in expected_shapes.items():
    target=OUT/("control-"+str(i)+".json")
    actual=json.loads(target.read_text())["graph"]["parts"][0]["shapes"][0] if target.is_file() else None
    report["controls"][i]["exact_fixture_geometry_matches"]=bool(actual and all(actual.get(k)==v for k,v in expected.items()))
report["exact_fixture_geometry_matches"]=sum(r.get("exact_fixture_geometry_matches",False) for r in report["controls"])
for i,expected in expected_shapes.items():
    target=OUT/("control-"+str(i)+".json")
    if not target.is_file():continue
    control=json.loads(target.read_text())
    notes=control.get("compiler_notes",[])
    binding=next((x["source_literal_binding_challenger"] for x in notes if isinstance(x,dict) and "source_literal_binding_challenger" in x),None)
    if binding:
        actual=binding.get("compiled_shape")
        report["controls"][i]["literal_binding_challenger"]=binding
        report["controls"][i]["literal_binding_exact_match"]=bool(actual and all(actual.get(k)==v for k,v in expected.items()))
report["literal_binding_exact_matches"]=sum(r.get("literal_binding_exact_match",False) for r in report["controls"])

report["scope"]="Fixture agreement is distinct from render inspection, real-PDF reconstruction and motion verification."
report["actual_candidate_count"]=sum(len(c["candidates"]) for c in report["cases"].values())
write("report.json",report);write("model-receipts.json",records)
print(json.dumps({k:report[k] for k in ("control_role_correct","control_tool_correct","compiled_static_controls","actual_candidate_count")}))
assert report["actual_candidate_count"]==sum(len(c["candidate_inventory"]) for c in previous["cases"].values())
