"""Run #71 structural assembly with explicit sampled workspace motion.
Geometry stays AI-authored, motion uses declared scalar/endpoint bindings.
No generated motion JavaScript; no scientific certification inferred from schema.
"""
import json,re,math
from .structural_scene3d import Blueprint,Graph,assemble_payload
from .scientific_workspace import scalar
HYBRID_CONTRACT="""
Return only a JSON object with blueprint, graph, bindings. No world_code or motion_code.
blueprint: {"systems":[{"id":"system","name":"...","function":"...","parent_system_id":null}],"components":[{"id":"part","name":"...","function":"...","system_id":"system","connects_to":[],"source_basis":"...","kind":"physical"}],"missing_if_omitted_critique":["..."],"assumptions":[]}
graph: {"parts":[{"id":"part","parent_id":null,"local_offset":[0,0,0],"rotation":[0,0,0],"shapes":[{"kind":"box","size":[1,1,1],"color":"#718ca0","opacity":1,"metalness":0.5,"roughness":0.35,"offset":[0,0,0],"rotation":[0,0,0]}],"label":"Part","expose":false}],"steps":[{"title":"...","narration":"...","formula":"—"}]}
Allowed shape kinds: box, sphere, cylinder, hollowCylinder, torus, cone. Cylinder local Y axis. radius,height,inner_radius,tube_radius as appropriate. Shape offsets relative to the component. Each functional component must have recognizable geometry, not just a label. Multiple shapes per part permitted. Optional attachment {"target_id":"other","face":"anchor","child_anchor":[0,0,0],"target_anchor":[0,0,0],"gap":0}; avoid parent/attachment cycles. Shells should be transparent where appropriate. Use distinct colors, emissive and emissive_intensity for actual energy indicators. Use no module_code or motion_code. The assembler creates labels and automatically frames physical geometry through the cycle.
bindings: [{"component_id":"part","property":"position.y","value":{"track":"actual_track_id","scale":1,"offset":0},"provenance":"computed_track"}].
Properties: position.x/y/z, rotation.x/y/z (radians), scale.x/y/z, visible (threshold 0.5). Values can be a finite number, {"track":id,"scale":number,"offset":number}, or {"frames":[[0,value],[0.5,value],[1,value]]} for explicitly schematic motion. For a connecting link use {"component_id":"rod","property":"align_y","start":[scalar,scalar,scalar],"end":[scalar,scalar,scalar],"reference_length":number,"provenance":"computed_track"}; local Y axis, endpoints expressed in SAME parent frame; rod rest geometry centered at local origin. Scalars may each be a track reference or constant. All motion uses global p 0..1; never multiply or re-cycle phase independently. Do not combine align_y with position/rotation of same component. Use separate child nodes for local spin if needed.
Use actual computed tracks for relevant transforms whenever available; use shared endpoint values across connected parts. Never claim source-verified physics from illustrative tracks. Missing tracks may use schematic keyframes, with explicit schematic narration; do not invent a numerical solution. Distinguish source-required events and missing dependencies. Include all functional components and interfaces, not just one cylinder. For abstract subjects use graph-based spatial representations or an explicitly requested abstract procedural fallback.
"""
PROPS={f"{kind}.{axis}" for kind in ("position","rotation","scale") for axis in "xyz"}|{"visible","align_y"}
def extract(raw):
    if not isinstance(raw,str) or len(raw)>180000:raise ValueError("Hybrid response size")
    for match in list(re.finditer(r"\{",raw))[:128]:
        try:d,_=json.JSONDecoder().raw_decode(raw[match.start():])
        except (ValueError,RecursionError):continue
        if isinstance(d,dict) and "blueprint" in d and "graph" in d:return d
    raise ValueError("Missing structural blueprint and graph")
def normalize_hybrid(raw,workspace):
    d=extract(raw)
    plan=Blueprint.model_validate(d["blueprint"])
    graph=Graph.model_validate(d["graph"])
    # Use the original structural component coverage and dependency checks.
    if graph.motion_code.strip() or any(p.module_code.strip() for p in graph.parts):raise ValueError("Hybrid graph requires declarative geometry and motion")
    body=assemble_payload(plan,graph)
    code=body["world_code"];payload=json.loads(code[len("return api.assembleGraph("):-2])
    ids={x["id"] for x in payload["parts"]}
    tracks=workspace["tracks"];used=set();bindings=[];unresolved=[];owned=set()
    def norm(v,refs):
        if isinstance(v,dict):
            if "track" in v:
                k=v["track"]
                if not isinstance(k,str) or k not in tracks:raise ValueError("Unknown track "+str(k)[:80])
                refs.add(k)
                return {"track":k,"scale":scalar(v.get("scale",1)),"offset":scalar(v.get("offset",0))}
            if "frames" in v:
                a=v["frames"]
                if not isinstance(a,list) or not 1<=len(a)<=81:raise ValueError("Keyframe count")
                out=[]
                for frame in a:
                    if not isinstance(frame,list) or len(frame)!=2:raise ValueError("Keyframe format")
                    t,n=map(scalar,frame)
                    if not 0<=t<=1 or out and t<=out[-1][0]:raise ValueError("Keyframe time order")
                    out.append([t,n])
                return {"frames":out}
            raise ValueError("Unknown scalar binding")
        return scalar(v)
    for b in (d.get("bindings") if isinstance(d.get("bindings"),list) else [])[:96]:
        try:
            c,prop=b["component_id"],b["property"]
            if c not in ids or prop not in PROPS:raise ValueError("Unknown component/property")
            keys={(c,prop)}
            if prop=="align_y":keys|={(c,f"{k}.{a}") for k in ("position","rotation","scale") for a in "xyz"}
            if keys&owned:raise ValueError("Duplicate transform ownership")
            refs=set();item={"component_id":c,"property":prop}
            if prop=="align_y":
                for k in ("start","end"):
                    v=b[k]
                    if not isinstance(v,list) or len(v)!=3:raise ValueError("Expected endpoint vector")
                    item[k]=[norm(x,refs) for x in v]
                if "reference_length" in b:
                    n=scalar(b["reference_length"])
                    if n<=0:raise ValueError("Positive reference length required")
                    item["reference_length"]=n
            else:item["value"]=norm(b["value"],refs)
            item["provenance"]="computed_track" if refs else "schematic"
            item["track_ids"]=sorted(refs)
            bindings.append(item);used.update(refs);owned.update(keys)
        except (KeyError,TypeError,ValueError,OverflowError) as error:
            unresolved.append({"binding":str(b)[:300],"reason":str(error)[:200]})
    if tracks and not used:raise ValueError("No computed workspace track is bound to a component transform")
    payload["workspace_motion"]={"tracks":{k:tracks[k] for k in sorted(used)},"bindings":bindings}
    code="return api.assembleGraph("+json.dumps(payload,ensure_ascii=False,separators=(",",":"),allow_nan=False)+");"
    if len(code)>180000:raise ValueError("Hybrid graph payload too large")
    steps=[]
    for i,s in enumerate(body["steps"]):
        steps.append({"scene":"custom3d","title":s["title"],"formula":s["formula"],"narration":s["narration"],"objects":[],"code3d":code,"workspace_body":code,"shared_world3d":True,"phase3d":[i/len(body["steps"]),(i+1)/len(body["steps"])],"hybrid_provenance":{"computed_track_ids":sorted(tracks),"referenced_track_ids":sorted(used),"unreferenced_tracks":sorted(set(tracks)-used),"bindings":bindings,"unresolved_bindings":unresolved,"components":[c.id for c in plan.components],"scientific_certification":False}})
    steps[0]["visual_plan3d"]=body["visual_plan"]
    return steps,["Structural geometry + declared track bindings; not independently validated"],"custom3d"
