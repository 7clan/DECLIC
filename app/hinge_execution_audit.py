"""Independent hinge execution audit using measured world orientations.
Tests implementation of declared commands, NOT correctness of source physics.
Nonuniform parent scale may make quaternion decomposition ambiguous.
"""
import math
def mul(a,b):
    x,y,z,w=a;X,Y,Z,W=b
    return (w*X+x*W+y*Z-z*Y,w*Y-x*Z+y*W+z*X,w*Z+x*Y-y*X+z*W,w*W-x*X-y*Y-z*Z)
def inv(q):
    return (-q[0],-q[1],-q[2],q[3])
def normalized(q):
    n=math.hypot(*q)
    if n<1e-12 or not math.isfinite(n):raise ValueError("Invalid rotation")
    return tuple(x/n for x in q)
def axisangle(axis,angle):
    n=math.hypot(*axis)
    if n<1e-12 or not math.isfinite(n):raise ValueError("Invalid axis")
    return tuple(x/n*math.sin(angle/2) for x in axis)+(math.cos(angle/2),)
def angle_error(a,b):
    a,b=normalized(a),normalized(b);d=abs(sum(x*y for x,y in zip(a,b)))
    return 2*math.acos(min(1,d))
def expected_angle(params,p):
    keys=params["keyframes"]
    if len(keys)<2 or keys[0]["at"]!=0 or keys[-1]["at"]!=1:raise ValueError("Incomplete angle keyframes")
    if any(b["at"]<=a["at"] for a,b in zip(keys,keys[1:])):raise ValueError("Invalid keyframe order")
    for a,b in zip(keys,keys[1:]):
        if p<=b["at"]:
            t=(p-a["at"])/(b["at"]-a["at"])
            mode=params.get("easing","linear")
            if mode=="smoothstep":t=t*t*(3-2*t)
            elif mode!="linear":raise ValueError("Unsupported independent interpolation")
            return a["value"]+(b["value"]-a["value"])*t
    return keys[-1]["value"]

def audit_hinges(parts,actions,samples):
    if len(samples)!=81 or any(abs(s["progress"]-i/80)>1e-8 for i,s in enumerate(samples)):raise ValueError("Incomplete sampled phases")
    parents={p["id"]:p.get("parent_id") for p in parts}
    frames=[{t["id"]:t for t in s["graph"].get("transforms",[])} for s in samples]
    def local(frame,target):
        q=normalized(frame[target]["quaternion"]);parent=parents[target]
        if parent:
            p=frame[parent];scale=p["scale"]
            if min(scale)<=0 or max(scale)-min(scale)>1e-6*max(scale):raise ValueError("Nonuniform parent scale; world quaternion decomposition ambiguous")
            q=mul(inv(normalized(p["quaternion"])),q)
        return normalized(q)
    rows=[]
    for i,a in enumerate(actions):
        if a["kind"]!="hinge":continue
        row={"action_index":i,"target":a["target"],"status":"unverified","observations":0}
        try:
            angles=[s["graph"]["behavior"]["measurements"]["motion"+str(i)]["commanded_angle_rad"] for s in samples]
            if not all(type(x) in (float,int) and math.isfinite(x) for x in angles):raise ValueError("Missing finite angle")
            if "keyframes" in a["params"]:
                expected=[expected_angle(a["params"],s["progress"]) for s in samples]
                row["max_command_error_rad"]=max(abs(x-y) for x,y in zip(expected,angles))
                row["command_verdict"]="matches_authored_keyframes" if row["max_command_error_rad"]<1e-8 else "command_mismatch"
            else:row["command_verdict"]="unverified_no_keyframes"
            q0=local(frames[0],a["target"]);errors=[]
            for frame,angle in zip(frames,angles):
                q=local(frame,a["target"]);expected=mul(q0,axisangle(a["params"]["local_axis"],angle-angles[0]))
                errors.append(angle_error(q,expected))
            row.update(status="matches_declared_relative_rotation" if max(errors)<1e-5 else "rotation_mismatch",observations=len(errors),max_error_rad=max(errors),command_range_rad=max(angles)-min(angles))
        except (ValueError,KeyError,TypeError,ZeroDivisionError) as ex:row["reason"]=str(ex)
        rows.append(row)
    return {"hinges":rows,"phase_count":81,"scientific_certification":False,"note":"Measured orientation relative to parent, compared to phase-zero-relative commanded rotation. Pivots, source angles and other motion types remain separate."}
