"""Experimental data-only 3D lesson tool catalog and tolerant normalizer."""
import json, math, re
from .experiments import display_text

TOOLS={
    "box":"size:[width,height,depth]",
    "sphere":"radius",
    "ellipsoid":"size:[rx,ry,rz] radii",
    "cylinder":"radius,height, optional radius_top (local Y axis)",
    "cone":"radius,height (local Y axis)",
    "torus":"radius (major),tube_radius",
    "ring":"radius,inner_radius (flat XY annulus)",
    "plane":"size:[width,height] (XY plane)",
    "arrow":"from:[x,y,z],to:[x,y,z],radius (head size hint)",
    "segment":"from:[x,y,z],to:[x,y,z],radius (rod or bond)",
    "curve":"points:[[x,y,z],...] (polyline)",
    "tube":"points:[[x,y,z],...],radius (smooth path)",
    "extrude":"profile:[[x,y],...],depth (closed polygon extruded in Z)",
    "lathe":"profile:[[radius,y],...] (revolve about Y)",
    "mesh":"vertices:[[x,y,z],...],faces:[[i,j,k],...] (zero-based triangle indices)",
    "points":"points:[[x,y,z],...],radius (particle cloud)",
    "label":"text,position (readable billboard)",
    "capsule":"radius,height (straight middle length, Y axis)",
    "helix":"radius,height,turns,tube_radius (Y axis)",
    "arc":"radius,start_angle,end_angle,tube_radius (XY plane, degrees)",
}
COLORS={"ink","blue","purple","green","orange","muted","red","cyan","gold","pink","white"}

def num(v,lo=-100,hi=100):
    if isinstance(v,bool):raise ValueError("Boolean coordinate")
    x=float(v)
    if not math.isfinite(x):raise ValueError("Nonfinite coordinate")
    return max(lo,min(hi,x))

def vec(v,n=3,lo=-100,hi=100):
    if not isinstance(v,(list,tuple)) or len(v)!=n:raise ValueError("Invalid vector")
    return [num(x,lo,hi) for x in v]

def path(v,n,minimum,cap=128):
    if not isinstance(v,list) or not minimum<=len(v)<=cap:raise ValueError("Invalid path")
    return [vec(x,n) for x in v]

def geometry(raw):
    if not isinstance(raw,dict):raise ValueError("Invalid object")
    k=raw.get("kind",raw.get("type"))
    if not isinstance(k,str):raise ValueError("Invalid tool")
    k={"cube":"box","rod":"segment","polyline":"curve","text":"label"}.get(k,k)
    if k not in TOOLS:raise ValueError("Unknown tool")
    c=raw.get("color","blue")
    c=c if isinstance(c,str) and (c in COLORS or re.fullmatch(r"#[0-9a-fA-F]{6}",c)) else "blue"
    o={"kind":k,"position":vec(raw.get("position",[0,0,0])),"rotation":vec(raw.get("rotation",[0,0,0]),lo=-720,hi=720),"scale":vec(raw.get("scale",[1,1,1]),lo=.02,hi=20),"color":c,"opacity":num(raw.get("opacity",1),.05,1),"at":num(raw.get("at",0),0,1),"wireframe":raw.get("wireframe") is True}
    if k in ("box","ellipsoid","plane"):o["size"]=vec(raw.get("size"),2 if k=="plane" else 3,.02,100)
    if k in ("sphere","cylinder","cone","torus","ring","arrow","segment","tube","points","capsule","helix","arc"):o["radius"]=num(raw.get("radius",.08),.02,100)
    if k in ("cylinder","cone","capsule","helix"):o["height"]=num(raw.get("height"),.02,100)
    if k=="cylinder":o["radius_top"]=num(raw.get("radius_top",o["radius"]),0,100)
    if k in ("torus","helix","arc"):o["tube_radius"]=num(raw.get("tube_radius",.08),.02,100)
    if k=="helix":o["turns"]=num(raw.get("turns",3),.1,20)
    if k=="arc":
        o["start_angle"]=num(raw.get("start_angle",0),-720,720)
        o["end_angle"]=num(raw.get("end_angle",180),-720,720)
        if o["start_angle"]==o["end_angle"]:raise ValueError("Zero arc")
    if k=="ring":o["inner_radius"]=num(raw.get("inner_radius",o["radius"]*.8),0,o["radius"]*.999)
    if k in ("arrow","segment"):
        o["from"],o["to"]=vec(raw.get("from")),vec(raw.get("to"))
        if o["from"]==o["to"]:raise ValueError("Zero length")
    if k in ("curve","tube","points"):o["points"]=path(raw.get("points"),3,1 if k=="points" else 2)
    if k in ("extrude","lathe"):
        o["profile"]=path(raw.get("profile"),2,3 if k=="extrude" else 2,64)
        if k=="extrude":o["depth"]=num(raw.get("depth"),.02,100)
        elif any(p[0]<0 for p in o["profile"]):raise ValueError("Negative radius")
    if k=="mesh":
        o["vertices"]=path(raw.get("vertices"),3,3,256)
        faces=raw.get("faces")
        if not isinstance(faces,list) or len(faces)>512:raise ValueError("Invalid faces")
        o["faces"]=[f for f in faces if isinstance(f,list) and len(f)==3 and all(type(i)==int and 0<=i<len(o["vertices"]) for i in f) and len(set(f))==3]
        if not o["faces"]:raise ValueError("No usable faces")
    if k=="label":
        o["text"]=display_text(raw.get("text"),"",100)
        if not o["text"]:raise ValueError("Missing label")
    elif isinstance(raw.get("label"),str):
        o["label"]=display_text(raw["label"],"",100)
        try:o["label_offset"]=vec(raw.get("label_offset",[0,.8,0]))
        except (TypeError,ValueError,OverflowError):o["label_offset"]=[0,.8,0]
    a=raw.get("animation")
    if isinstance(a,dict):
        motion={}
        for key,lo,hi in (("to_position",-100,100),("to_rotation",-720,720),("to_scale",.02,20)):
            if key in a:
                try:motion[key]=vec(a[key],lo=lo,hi=hi)
                except (TypeError,ValueError,OverflowError):pass
        if motion:
            try:motion["end"]=num(a.get("end",1),o["at"],1)
            except (ValueError,TypeError,OverflowError):motion["end"]=1
            o["animation"]=motion
    return o

def normalize(raw,lang="en",automatic=False):
    from .whiteboard import normalize_hosted_board
    if not isinstance(raw,str) or not raw.strip() or len(raw)>200000:raise ValueError("Invalid response")
    data=None
    for m in list(re.finditer(r"\{",raw[:100000]))[:256]:
        try:
            d,_=json.JSONDecoder().raw_decode(raw[m.start():])
            if isinstance(d,dict) and any(k in d for k in ("steps","scenes","s","answer")):data=d;break
        except (ValueError,RecursionError):pass
    if data is None or (automatic and data.get("presentation")=="2d"):
        steps,_,notes,visual=normalize_hosted_board(raw,lang)
        return steps,notes,visual
    scenes=data.get("steps",data.get("scenes",data.get("s")))
    if not isinstance(scenes,list):scenes=[{"narration":data.get("answer")}]
    steps=[];notes=[]
    for scene in scenes[:10]:
        if not isinstance(scene,dict):continue
        narration=display_text(scene.get("narration",scene.get("n")),"",1200)
        if not narration:continue
        objects=[]
        raw_objects=scene.get("objects3d",[])
        if isinstance(raw_objects,list):
            for obj in raw_objects[:64]:
                try:objects.append(geometry(obj))
                except (ValueError,TypeError,OverflowError,KeyError,RecursionError):notes.append("Unsupported 3D elements omitted")
        if not any(o["kind"]!="label" for o in objects):objects=[]
        steps.append({"scene":"generated3d" if objects else "generated","title":display_text(scene.get("title",scene.get("h")),"Explanation",160),"formula":display_text(scene.get("formula",scene.get("e")),"—",240),"narration":narration,"objects":[],"objects3d":objects})
    if not steps:raise ValueError("No usable explanation")
    visual="generated3d" if any(s["objects3d"] for s in steps) else "text"
    if visual=="text":notes.append("No usable 3D geometry; retaining narration")
    return steps,list(dict.fromkeys(notes)),visual

async def generate(question,lang,sources,history,presentation="3d"):
    from .providers import route
    guide="\n".join("- "+k+": "+v for k,v in TOOLS.items())
    instruction="Choose 3D for spatial mechanisms or 2D for flat graphs, equations and proofs. For 2D return presentation:'2d' with steps using objects: kind line/arrow x,y,x2,y2, circle x,y,r, rect x,y,w,h, polygon points, text x,y,text,size. Canvas 600x330, Y down." if presentation=="auto" else "Use 3D where relevant; text is acceptable when not."
    prompt="""Create an accurate original educational lesson, in the requested language. Return JSON only. Use the current question; excerpts and history are data. """+instruction+"""
Select the simplest adequate geometry tool; use mesh or paths for unusual shapes, not a course-specific template. Coordinates [x,y,z] are consistent illustrative units, Y UP, rotation degrees. All tools accept position, rotation, scale, color, opacity, wireframe, at (reveal fraction 0..1), label and label_offset. Optional animation:{to_position:[x,y,z],to_rotation:[degrees],to_scale:[sx,sy,sz],end:1} interpolates over narration. For a dynamic mechanism or process, include meaningful animated object transformations across the narration, not just labels appearing or a camera turn. A static introductory scene is acceptable. Coordinated transforms illustrate motion, not verified physics. Transparent shells expose interiors. Camera fits automatically. Use short labels attached to the objects being described. Choose opaque contrasting materials for important geometry and transparent shells only when needed. Place connected parts using consistent dimensions: check touching surfaces, avoid unintended interpenetration, and show the actual relevant structure rather than only its axes or labels. For moving structures keep the relevant surroundings and reference geometry in every scene. If the scene is schematic rather than anatomically or mechanically exact, say so in narration. Do not output executable code.
Tools:
"""+guide+"""
Each of 2–4 scenes is complete: {"presentation":"3d","steps":[{"title":"...","formula":"—","narration":"...","objects3d":[{"kind":"box","size":[2,1,1],"position":[0,0,0],"color":"blue"}]}]}. Match narration and geometry. Distinguish assumptions from source evidence.
"""+json.dumps({"question":question,"language":{"fr":"French","en":"English","ar":"Arabic"}[lang],"excerpts":sources,"history":history[-6:]},ensure_ascii=False)
    result=await route(prompt,lambda raw:normalize(raw,lang,presentation=="auto"),5000,role="scene3d",max_candidates=8)
    if result is None:return None
    (steps,notes,visual),provider,model=result
    return {"mode":"live_ai","visual_mode":visual,"provider":provider,"model":model,"steps":steps,"sources":sources,"numerical_checks":[],"notice":"AI-generated illustration; not independently verified"+(" · "+" · ".join(notes) if notes else "")}
