"""Data-only, domain-independent illustrative motion, not a physiological solver.
Existing affine compiler handles rotation/scale/translation and coordination.
Bounded travelling radial waves deform original vertices in a common source frame.
Schematic activity signals bind to existing component IDs, not inferred fluid paths.
"""
import copy, math
import numpy as np
from app.illustrative_motion import compile_motion as affine_compile, shared_groups, vector

MAX_WAVE_VERTICES=180000

def number(value,lo,hi,name):
    if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:
        raise ValueError("Invalid "+name)
    return float(value)

def bound_ids(ids,base,minimum=1):
    if not isinstance(ids,list) or not minimum<=len(ids)<=12 or any(not isinstance(x,str) or x not in base for x in ids) or len(set(ids))!=len(ids):
        raise ValueError("Choose distinct exact loaded component IDs")
    return ids

def wave_displacement(points,origin,axis,center,width,strength):
    """Smooth radial displacement around an author-chosen straight axis.
    Coordinates are normalized and qualitative, never measured strain."""
    rel=np.asarray(points,dtype=float)-np.asarray(origin)
    direction=np.asarray(axis)
    axial=rel@direction
    radial=rel-axial[:,None]*direction
    weight=np.exp(-.5*((axial-center)/width)**2)
    return radial*(strength*weight[:,None])

def compile_motion(track,plan,evidence):
    if not isinstance(plan,dict):raise ValueError("Expected one authored object")
    waves=plan.get("waves",[]);signals=plan.get("signals",[])
    if not isinstance(waves,list) or len(waves)>4 or not isinstance(signals,list) or len(signals)>4:
        raise ValueError("At most four wave fields and four signal sequences")
    groups=plan.get("groups",[])
    if not waves and not signals:
        return affine_compile(track,plan,evidence)
    if plan.get("decision")!="animate":raise ValueError("Static decision cannot include effects")
    if len(track["phases"])!=1:raise ValueError("Expected immutable source pose")
    duration=number(plan.get("duration"),2,12,"duration")
    base=track["phases"][0]["world_transforms"]
    if groups:
        out,report=affine_compile(track,plan,evidence)
    else:
        # Reuse the established evidence and limitation validation, not a
        # fabricated affine movement merely to satisfy that compiler.
        out,report=affine_compile(track,dict(plan,decision="static",groups=[]),evidence)
        out["phases"]=[{"progress":i/80,"time":i/80*duration,"world_transforms":copy.deepcopy(base)} for i in range(81)]
        report.update(decision="animate",phase_count=81,duration_illustrative_seconds=duration,max_transform_change=0.)
    fields=[];membership={};vertices=0
    for raw in waves:
        if not isinstance(raw,dict):raise ValueError("Wave must be an object")
        ids=bound_ids(raw.get("components"),base)
        if any(x in membership for x in ids):raise ValueError("Overlapping wave fields")
        for gid in ids:
            membership[gid]=len(fields)
            count=track["meshes"][gid].get("vertices")
            if type(count) is not int or count<=0:raise ValueError("Missing source vertex count")
            vertices+=count
        origin=vector(raw.get("origin"),-1,1)
        axis=vector(raw.get("axis"),-1,1)
        norm=float(np.linalg.norm(axis))
        if norm<1e-8:raise ValueError("Wave axis cannot be zero")
        axis=axis/norm
        start=number(raw.get("start"),-1,1,"wave start")
        end=number(raw.get("end"),-1,1,"wave end")
        if abs(end-start)<.04:raise ValueError("Travelling wave needs distinct positions")
        width=number(raw.get("width"),.025,.35,"wave width")
        strength=number(raw.get("strength"),-.25,.25,"wave strength")
        if abs(strength)<.02:raise ValueError("Wave strength too small")
        # All owners of a repeated source surface must receive one identical
        # deformation evaluated in source coordinates, even across mesh origins.
        fields.append(dict(components=ids,origin=origin.tolist(),axis=axis.tolist(),start=start,end=end,width=width,strength=strength))
    if vertices>MAX_WAVE_VERTICES:raise ValueError("Wave exceeds interactive vertex budget; select a smaller shared-compatible group or another primitive")
    for group in shared_groups(track):
        if len({membership.get(x) for x in group})>1:raise ValueError("Shared surfaces must receive the same wave field")
    # Keep wave and affine transforms separate for source-frame consistency.
    if set(membership)&{gid for g in groups for gid in g["components"]}:
        raise ValueError("Do not combine affine and vertex wave on the same component")
    sequences=[]
    for raw in signals:
        if not isinstance(raw,dict):raise ValueError("Signal must be an object")
        ids=bound_ids(raw.get("components"),base,2)
        label=raw.get("label")
        if not isinstance(label,str) or not 3<=len(label)<=80:raise ValueError("Provide a short schematic signal label")
        # Discrete highlights indicate order only, never claim an intraluminal
        # route or a particle transport trajectory.
        sequences.append({"components":ids,"label":label})
    for i,phase in enumerate(out["phases"]):
        t=i/80
        phase["wave_fields"]=[dict(f,center=f["start"]+(f["end"]-f["start"])*t,strength=0. if i in (0,80) else f["strength"]*math.sin(math.pi*t)**2) for f in fields]
        phase["signals"]=[{"component":s["components"][min(len(s["components"])-1,int(t*len(s["components"])))],"label":s["label"],"active":i not in (0,80)} for s in sequences]
    out["illustrative_motion"]=True
    out["biological_effects"]=True
    out["scope"]="Qualitative AI-authored transformations and optional schematic activity indicators; no physical or physiological solver or verified flow path."
    report.update(wave_count=len(fields),signal_count=len(sequences),wave_vertices=vertices,shared_groups=shared_groups(track),solver_executed=False)
    return out,report
