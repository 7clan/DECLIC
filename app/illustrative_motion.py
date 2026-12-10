"""Compile AI-selected illustrative transforms on immutable external meshes.
Normalized source frame; no physiological solver, no subject presets."""
import copy,math
import numpy as np

def vector(v,lo,hi):
    if not isinstance(v,list) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or not lo<=x<=hi for x in v):
        raise ValueError("Expected three finite bounded numbers")
    return np.array(v,dtype=float)

def shared_groups(track):
    owners={}
    for gid,ranges in track["surface_ranges"].items():
        for key,start,count in ranges:owners.setdefault(key,set()).add(gid)
    return sorted({tuple(sorted(x)) for x in owners.values() if len(x)>1})

def compile_motion(track,plan,evidence):
    if len(track["phases"])!=1:raise ValueError("Expected immutable static source")
    base=track["phases"][0]["world_transforms"]
    if set(base)!=set(track["meshes"]) or set(base)!=set(track["surface_ranges"]):raise ValueError("Incomplete source inventory")
    if not isinstance(plan,dict) or plan.get("decision") not in ("animate","static"):raise ValueError("Choose animate or static")
    reason=plan.get("reason");limits=plan.get("limitations");ids=plan.get("evidence_ids")
    if not isinstance(reason,str) or not 12<=len(reason)<=2000 or not isinstance(limits,list) or not limits or any(not isinstance(x,str) or not x.strip() for x in limits):raise ValueError("Explain scope and limitations")
    if not isinstance(ids,list) or not 1<=len(ids)<=6 or len(set(ids))!=len(ids) or any(x not in evidence for x in ids):raise ValueError("Select exact source evidence IDs")
    groups=plan.get("groups",[])
    if plan["decision"]=="static":
        if groups:raise ValueError("Static decision must have no motion")
        return copy.deepcopy(track),{"decision":"static","reason":reason,"limitations":limits,"evidence":[evidence[x] for x in ids],"solver_executed":False}
    duration=plan.get("duration")
    if type(duration) not in (float,int) or not math.isfinite(duration) or not 2<=duration<=12:raise ValueError("Duration must be 2–12 illustrative seconds")
    if not isinstance(groups,list) or not 1<=len(groups)<=12:raise ValueError("Choose bounded motion groups")
    definitions=[];membership={}
    for i,g in enumerate(groups):
        if not isinstance(g,dict):raise ValueError("Motion group must be object")
        components=g.get("components")
        if not isinstance(components,list) or not components or any(not isinstance(x,str) or x not in base or x in membership for x in components) or len(set(components))!=len(components):
            raise ValueError("Use distinct actual component IDs; no conflicting motion groups")
        for x in components:membership[x]=i
        pivot=vector(g.get("pivot"),-1,1)
        axis=vector(g.get("rotation_axis",[0,0,1]),-1,1)
        norm=float(np.linalg.norm(axis))
        if norm<1e-8:raise ValueError("Rotation axis must be nonzero")
        axis=axis/norm
        keyframes=g.get("keyframes")
        if not isinstance(keyframes,list) or not 3<=len(keyframes)<=9:raise ValueError("Require 3–9 keyframes")
        keys=[]
        for k in keyframes:
            t=k.get("phase")
            if type(t) not in (int,float) or not math.isfinite(t) or not 0<=t<=1 or (keys and t<=keys[-1][0]):raise ValueError("Keyframe phases must increase")
            scale=vector(k.get("scale"),.75,1.25)
            shift=vector(k.get("shift"),-.12,.12)
            angle=k.get("angle_deg",0)
            if type(angle) not in (int,float) or not math.isfinite(angle) or abs(angle)>90:raise ValueError("Rotation angle must be bounded to ±90 degrees")
            keys.append((t,scale,shift,angle))
        if keys[0][0]!=0 or keys[-1][0]!=1 or any(not np.array_equal(k[1],np.ones(3)) or not np.array_equal(k[2],np.zeros(3)) or k[3]!=0 for k in (keys[0],keys[-1])):
            raise ValueError("Animation must start and end at exact source pose")
        definitions.append((components,pivot,axis,keys))
    # Overlapping atlas surfaces must move together, including a selected
    # component that shares a surface with an otherwise stationary component.
    for group in shared_groups(track):
        if len({membership.get(x) for x in group})>1:raise ValueError("Shared source surfaces must stay in one motion group: "+str(group))
    out=copy.deepcopy(track);out["phases"]=[];maximum=0.
    for i in range(81):
        t=i/80;poses=copy.deepcopy(base)
        for components,pivot,axis,keys in definitions:
            j=next(j for j in range(len(keys)-1) if t<=keys[j+1][0])
            a,b=keys[j],keys[j+1];u=(t-a[0])/(b[0]-a[0]);u=u*u*(3-2*u)
            scale=a[1]+u*(b[1]-a[1]);shift=a[2]+u*(b[2]-a[2])
            angle=math.radians(a[3]+u*(b[3]-a[3]));x,y,z=axis
            cross=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
            rot=np.eye(3)+math.sin(angle)*cross+(1-math.cos(angle))*(cross@cross)
            m=np.eye(4);m[:3,:3]=rot@np.diag(scale);m[:3,3]=pivot-m[:3,:3]@pivot+shift
            for gid in components:
                pose=m@np.asarray(base[gid],dtype=float);poses[gid]=pose.tolist()
                maximum=max(maximum,float(np.max(np.abs(pose-np.asarray(base[gid])))))
        out["phases"].append({"progress":t,"time":t*duration,"world_transforms":poses})
    if maximum<1e-5:raise ValueError("No actual geometric movement")
    if out["phases"][0]["world_transforms"]!=base or out["phases"][-1]["world_transforms"]!=base:raise ValueError("Source pose not restored")
    out["illustrative_motion"]=True
    out["scope"]="Illustrative AI-authored affine transformations of source geometry; no physiological or physical solver."
    return out,{"decision":"animate","reason":reason,"limitations":limits,"evidence":[evidence[x] for x in ids],"solver_executed":False,"phase_count":81,"max_transform_change":maximum,"duration_illustrative_seconds":duration,"shared_groups":shared_groups(track)}
