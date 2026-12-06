"""Controlled and real-PDF entry points; retain raw inference and failure evidence."""
import asyncio,base64,hashlib,json,os,sys,time
from pathlib import Path
from app.deterministic_scientific_engine import SceneIntent,compile_intent
OUT=Path("deterministic-proof");OUT.mkdir(exist_ok=True)
def body(id,name,parent,offset,shapes=(),paths=(),anchors=(),expose=False):
    return dict(id=id,name=name,parent=parent,offset=offset,shapes=list(shapes),paths=list(paths),anchors=list(anchors),expose=expose,function="Controlled geometric assembly",page=1,evidence="Explicit synthetic contract",connects_to=[parent] if parent else [])
def shape(kind,**kw):return {"kind":kind,**kw}
def keys(values):return [{"at":i/(len(values)-1),"value":v} for i,v in enumerate(values)]
def scene(title,bodies,actions):return dict(title=title,explanation="Illustrative prescribed phase, not measured dynamics.",assumptions=["Synthetic test geometry and normalized time"],bodies=bodies,actions=actions)
def write(name,raw,pages):
    t=time.perf_counter();result=compile_intent(raw,pages)
    result["compile_seconds"]=time.perf_counter()-t
    (OUT/(name+".json")).write_text(json.dumps(result,indent=2))
    return result
def controlled():
    chain=scene("Connected hinge chain",[
        body("base","Base",None,[0,0,0],[shape("box",size=[1,.3,1],color="#687786")]),
        body("member","Member","base",[0,.15,0],[shape("box",size=[.15,1.4,.25],offset=[0,.7,0],color="#aeb9c3")]),
        body("second","Second member","member",[0,1.4,0],[shape("box",size=[.15,1,.25],offset=[0,.5,0],color="#8293a4")]),
        body("tip","Tip","second",[0,1,0],[shape("sphere",radius=.12,color="#c69b32")])],
        [{"kind":"hinge","target":"member","params":{"local_axis":[0,0,1],"keyframes":keys([0,1.1,0]),"easing":"linear"}},{"kind":"hinge","target":"second","params":{"local_axis":[0,0,1],"keyframes":keys([0,-.8,0]),"easing":"linear"}}])
    path=[[0,0,0],[.6,.1,0],[1.1,.65,0],[1.7,.8,0]]
    transport=scene("Material transport along fixed passage",[
        body("passage","Fixed passage",None,[0,0,0],paths=[{"points":path,"radius":.12,"color":"#a7bccd"}],anchors=[{"id":"w"+str(i),"local_point":p} for i,p in enumerate(path)]),
        body("marker","Material marker",None,[0,0,0],[shape("sphere",radius=.18,color="#db9532")])],
        [{"kind":"transport","target":"marker","params":{"waypoint_anchor_ids":["w0","w1","w2","w3"],"keyframes":keys([0,1]),"easing":"linear"}}])
    scale=scene("Fixed-interface deformation",[
        body("mount","Mount",None,[0,0,0],[shape("box",size=[1,.2,1],color="#7b8793")]),
        body("elastic","Elastic member","mount",[0,.1,0],[shape("cylinder",radius=.3,height=1.5,offset=[0,.75,0],color="#bf8298")])],
        [{"kind":"scale","target":"elastic","params":{"local_pivot":[0,0,0],"keyframes":keys([[1,1,1],[1.2,.6,1.2],[1,1,1]]),"easing":"linear"}}])
    # Coordinate-only parent is a legitimate assembly reference, not an organ.
    import copy
    framed=copy.deepcopy(chain)
    framed["bodies"].insert(0,dict(id="reference",name="Reference frame",function="Coordinate-only reference",parent=None,offset=[0,0,0],page=1,evidence="Controlled reference frame",frame_only=True))
    framed["bodies"][1]["parent"]="reference"
    framed["bodies"][1]["connects_to"]=[]
    test=compile_intent(framed,{1})
    assert test["graph"]["parts"][0]["helper"] and len(test["blueprint"]["components"])==4
    profile=scene("Explicit irregular profiles",[
        body("mount","Mount",None,[0,0,0],[shape("box",size=[1,.2,1],color="#7b8793")]),
        dict(body("axial","Axial profile","mount",[0,.1,0]),profiles=[{"kind":"revolve","points":[[0,0],[.3,0],[.4,.3],[.25,.7],[.1,1.1],[0,1.1]],"color":"#809cb0"},{"kind":"extrude","points":[[0,.3],[.75,.4],[.58,.7],[0,.6]],"depth":.12,"holes":[],"color":"#d09e4a"}])],
        [{"kind":"hinge","target":"axial","params":{"local_axis":[0,1,0],"keyframes":keys([0,6.283185307179586]),"easing":"linear"}}])
    generated_marker=copy.deepcopy(transport)
    generated_marker["bodies"]=generated_marker["bodies"][:1]
    generated_marker["actions"][0].update(kind="marker_transport",radius=.18,color="#db9532")
    result=compile_intent(generated_marker,{1})
    assert len(result["graph"]["parts"])==2 and result["behavior"]["constraints"][0]["target_component_id"]=="marker"
    collision=copy.deepcopy(generated_marker)
    collision["actions"][0]["target"]="passage"
    result=compile_intent(collision,{1})
    allocated=result["identifier_receipts"][0]["allocated"]
    assert allocated!="passage" and result["behavior"]["constraints"][0]["target_component_id"]==allocated
    assert next(p for p in result["graph"]["parts"] if p["id"]=="passage")==next(p for p in compile_intent(generated_marker,{1})["graph"]["parts"] if p["id"]=="passage")
    rows={"hinge_chain":chain,"transport":transport,"deformation":scale,"profile_rotor":profile,"generated_marker":generated_marker}
    for name,raw in rows.items():write(name,raw,{1})
    # Contract failures are tested on copies; never execute arbitrary strings.
    import copy
    for change in ("code","cycle","multiple","unknown_waypoint"):
        x=copy.deepcopy(transport if change=="unknown_waypoint" else chain)
        if change=="code":x["bodies"][0]["module_code"]="untrusted code"
        elif change=="cycle":x["bodies"][0]["parent"]="tip"
        elif change=="multiple":x["actions"].append(x["actions"][0])
        else:x["actions"][0]["params"]["waypoint_anchor_ids"][0]="unknown"
        try:compile_intent(x,{1})
        except (ValueError,TypeError):continue
        raise AssertionError("invalid contract accepted: "+change)
    (OUT/"expected-contracts.json").write_text(json.dumps({k:[] for k in rows}))
    print("Three controlled IR assemblies compiled; four malformed contracts rejected.")
async def live(pdf,name,question,digest):
    import fitz,httpx
    from app.providers import complete
    from app.library_structural import ImagePrompt
    from scripts.gemini_quota_fallback import GeminiFallback
    assert hashlib.sha256(Path(pdf).read_bytes()).hexdigest()==digest
    # Select by source-question lexical overlap; keep actual images. No subject templates.
    import re
    q=set(re.findall(r"[a-z]{3,}",question.lower()))
    with fitz.open(pdf) as doc:
        texts=[p.get_text() for p in doc]
        ranked=sorted(range(len(doc)),key=lambda i:(-len(q&set(re.findall(r"[a-z]{3,}",texts[i].lower()))),i))[:3]
        images=[];sources=[]
        for i in ranked:
            p=doc[i];scale=min(1.6,1200/max(p.rect.width,p.rect.height));raw=p.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).tobytes("png")
            images.append({"page":i+1,"data":base64.b64encode(raw).decode(),"sha256":hashlib.sha256(raw).hexdigest()})
            sources.append({"page":i+1,"text":texts[i][:7000]})
    prompt=("Interpret the supplied scientific PDF, then provide data only using the JSON schema. No JavaScript, Python, executable expressions or guessed scientific measurements. "
    "Use an illustrative shared scene scale and normalized phase; distinguish all assumptions. Inventory every necessary distinct body. Parent offsets are local. Use explicit shape offsets relative to body origin. "
    "A coordinate-only pivot or shared reference frame must set frame_only=true, have no shapes or paths, and not be referenced as a physical connection. Physical parts require actual shapes. Use sphere radius, not size; use each shape schema exactly. Use paths for curved continuous structures; geometry library code builds the paths. Use profiles for nonuniform axial contours (revolve uses [radius,local_y] points) and planar outlines of constant thickness (extrude uses [x,y] points, positive depth along local Z, optional holes). Choose only source-supported geometry and avoid treating non-axisymmetric anatomy as a surface of revolution. Hinge values are radians about local pivot/axis, translate values are relative parent-local offsets, scale values are positive factors, marker_transport creates a NEW illustrative tracer with radius and color and fractions along named anchors on existing physical bodies. Prefer marker_transport for flow; do not move a physical conduit, valve or chamber to depict material flow. Legacy transport is only for a separately declared material marker. One action per moving body; descendants inherit rigid movement. "
    "Each keyframe series spans 0 to 1. Use only supplied page numbers and meaningful figure/text evidence. Keep passages fixed if material moves through them. The code, not you, generates all animation frames. Return a compact JSON instance. "
    "QUESTION "+question+"\nSCHEMA "+json.dumps(SceneIntent.model_json_schema())+"\nSOURCE "+json.dumps(sources))
    (OUT/"prompt.txt").write_text(prompt)
    events=[];n=0
    def validate(raw):
        nonlocal n
        n+=1;(OUT/("raw-response-"+str(n)+".json")).write_text(raw)
        try:return write(name,json.loads(raw),{p["page"] for p in sources})
        except (ValueError,TypeError,KeyError) as exc:
            (OUT/("validation-error-"+str(n)+".txt")).write_text(str(exc));raise ValueError(str(exc)) from exc
    key=os.getenv("GEMINI_API_KEY")
    if not key:raise RuntimeError("missing configured Gemini key")
    # Fixed provider/model for comparable trials; never try another model.
    pinned_model=os.getenv("DECLIC_DETERMINISTIC_MODEL","gemini-3.5-flash-lite")
    router=GeminiFallback(models=(pinned_model,))
    repair_attempted=False
    async with httpx.AsyncClient(timeout=httpx.Timeout(180,connect=10),trust_env=False) as client:
        async def call(model):return await complete(client,"gemini",model,key,ImagePrompt(prompt,images),10000)
        result=await router.route(call,validate,events.append)
        # A validation failure means a candidate was returned. Repair only its
        # concrete schema/binding errors, using the same evidence and model.
        # Provider/network failures are not scientific failures or repair input.
        if result is None and events and events[-1].get("outcome")=="validation_failed" and n:
            rejected=(OUT/("raw-response-"+str(n)+".json")).read_text()
            errors=(OUT/("validation-error-"+str(n)+".txt")).read_text()
            repair_prompt=prompt+"\nCOMPILER DIAGNOSTICS (exact):\n"+errors+"\nREJECTED CANDIDATE:\n"+rejected+"\nReturn the complete corrected JSON. Repair only the diagnosed fields/references. Preserve all valid bodies, geometry, equations and source evidence. Do not invent missing physical values."
            (OUT/"repair-prompt.txt").write_text(repair_prompt)
            repair_attempted=True
            async def repair_call(model):return await complete(client,"gemini",model,key,ImagePrompt(repair_prompt,images),10000)
            result=await router.route(repair_call,validate,events.append)
    (OUT/"live-receipt.json").write_text(json.dumps({"subject":name,"source_sha256":digest,"selected_pages":[p["page"] for p in sources],"events":events,"pinned_model":pinned_model,"model_fallback":False,"repair_attempted":repair_attempted,"accepted_model":result[2] if result else None,"ai_executable_code":False},indent=2))
    if not result:raise SystemExit("No valid live scene intent")
    (OUT/"expected-contracts.json").write_text(json.dumps({name:[]}))
if __name__=="__main__":
    if sys.argv[1]=="controlled":controlled()
    else:asyncio.run(live(*sys.argv[2:6]))
