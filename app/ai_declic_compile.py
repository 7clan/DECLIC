"""Strict local scene compiler. Only numeric/source-provided construction facts.

Controlled source format: one JSON object per line, embedded in a PDF text layer.
The neural selector chooses shape and motion operators from descriptions, with
the numeric contract checked before building. Unsupported/freeform source is
rejected rather than silently fabricated. This is an initial constrained task,
not a general PDF interpreter.
"""
import json,math,re
from .structural_scene3d import Blueprint,Graph
from .library_ai_motion import compile_ai_motion
from .ai_declic_controller import predict

def parse_source(text):
    lines=[line.strip() for line in text.splitlines() if line.strip().startswith("{")]
    if not lines:raise ValueError("No supported structured source records; arbitrary PDF understanding not implemented")
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:raise ValueError("duplicate source field")
            d[k]=v
        return d
    rows=[json.loads(line,object_pairs_hook=unique) for line in lines]
    if not 1<=len(rows)<=24:raise ValueError("Source component count outside budget")
    keys={"id","name","description","motion_description","parent","offset","dimensions","axis","amplitude","color"}
    if any(not isinstance(r,dict) or set(r)!=keys for r in rows):raise ValueError("Source record fields invalid")
    return rows

def number(value,lo,hi):
    if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:raise ValueError("Invalid or missing source dimension")
    return float(value)
def vec(v,lo=-100,hi=100):
    if not isinstance(v,list) or len(v)!=3:raise ValueError("Expected explicit source vector")
    return [number(x,lo,hi) for x in v]

def compile_source(text,models,confidence_floor=.35):
    rows=parse_source(text)
    components=[];parts=[];motion=[];decisions=[]
    ids={r["id"] for r in rows}
    if len(ids)!=len(rows):raise ValueError("duplicate component identifier")
    for r in rows:
        cid=r["id"];parent=r["parent"];name=r["name"]
        if not isinstance(cid,str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,47}",cid):raise ValueError("invalid source id")
        if parent is not None and (parent not in ids or parent==cid):raise ValueError("invalid source parent")
        if not all(isinstance(r[k],str) and 0<len(r[k])<=300 for k in ("name","description","motion_description")):raise ValueError("invalid source description")
        shape,sc=predict(models["shape"],r["description"]);move,mc=predict(models["motion"],r["motion_description"])
        if min(sc,mc)<confidence_floor:raise ValueError("low selector confidence")
        dims=r["dimensions"];offset=vec(r["offset"]);color=r["color"]
        if not isinstance(color,str) or not re.fullmatch(r"#[0-9a-fA-F]{6}",color):raise ValueError("invalid material")
        expected={"box":{"size"},"sphere":{"radius"},"cylinder":{"radius","height"},"hollowCylinder":{"radius","inner_radius","height"},"torus":{"radius","tube_radius"},"cone":{"radius","height"},"sweep":{"radius","points"}}[shape]
        if not isinstance(dims,dict) or set(dims)!=expected:raise ValueError("Learned operator and source dimension contract disagree: "+cid)
        spec={"kind":shape,"color":color};module=""
        if shape=="box":spec["size"]=vec(dims["size"],.001,100)
        elif shape=="sweep":
            points=dims["points"]
            if not isinstance(points,list) or not 2<=len(points)<=32:raise ValueError("invalid path")
            points=[vec(x) for x in points];rad=number(dims["radius"],.001,100)
            if any(a==b for a,b in zip(points,points[1:])):raise ValueError("degenerate path")
            module="group.add(api.sweep("+json.dumps(points)+".map(v=>new THREE.Vector3(...v)),"+str(rad)+","+json.dumps(color)+"));"
        else:
            for k,v in dims.items():spec[k]=number(v,.001,100)
        axis=r["axis"];amplitude=number(r["amplitude"],-100,100)
        if axis not in ("x","y","z"):raise ValueError("unknown axis")
        if move=="fixed" and amplitude!=0:raise ValueError("fixed source has nonzero amplitude")
        # Movement is prescribed normalized phase; do not claim real dynamics.
        target="parts["+json.dumps(cid)+"]"
        if move=="spin":motion.append(target+".rotation."+axis+"="+str(amplitude)+"*p;")
        elif move=="oscillate":motion.append(target+".rotation."+axis+"="+str(amplitude)+"*Math.sin(2*Math.PI*p);")
        elif move=="slide":motion.append(target+".position."+axis+"="+str(offset["xyz".index(axis)])+"+"+str(amplitude)+"*Math.sin(2*Math.PI*p);")
        parts.append({"id":cid,"parent_id":parent,"local_offset":offset,"shapes":[] if module else [spec],"module_code":module,"label":name})
        components.append({"id":cid,"name":name,"function":r["motion_description"],"system_id":"assembly","connects_to":[parent] if parent else [],"source_basis":r["description"],"silhouette_profile":r["description"],"geometry_intent":"curved_profile" if shape=="sweep" else "simple_primitive"})
        decisions.append({"id":cid,"shape":shape,"motion":move,"shape_confidence":sc,"motion_confidence":mc})
    if not motion:raise ValueError("no moving components in source")
    plan=Blueprint.model_validate({"systems":[{"id":"assembly","name":"Source assembly","function":"Prescribed schematic motion","parent_system_id":None}],"components":components,"missing_if_omitted_critique":["Each declared component is required"],"assumptions":["Normalized illustrative phase; not measured dynamics"]})
    graph=Graph.model_validate({"parts":parts,"steps":[{"title":"Source assembly","narration":"The components follow the explicitly specified schematic motion. Timing is normalized, not measured."}]})
    lesson,audit=compile_ai_motion(plan,graph,{"motion_code":"".join(motion)})
    return {"lesson":lesson,"decisions":decisions,"blueprint":plan.model_dump(mode="json"),"graph":graph.model_dump(mode="json"),"motion_audit":audit,"scientific_certification":False}
