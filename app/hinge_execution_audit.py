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
            if "local_pivot" in a["params"]:
                points=[pivot_parent_position(frame,a["target"],parents[a["target"]],a["params"]["local_pivot"]) for frame in frames]
                row["max_parent_local_pivot_drift"]=max(math.dist(points[0],p) for p in points)
                row["pivot_verdict"]="stationary_in_parent_frame" if row["max_parent_local_pivot_drift"]<1e-6 else "pivot_drift"
            else:row["pivot_verdict"]="unverified_no_pivot"
            row.update(status="matches_declared_relative_rotation" if max(errors)<1e-5 else "rotation_mismatch",observations=len(errors),max_error_rad=max(errors),command_range_rad=max(angles)-min(angles))
        except (ValueError,KeyError,TypeError,ZeroDivisionError) as ex:row["reason"]=str(ex)
        rows.append(row)
    return {"hinges":rows,"phase_count":81,"scientific_certification":False,"note":"Measured orientation relative to parent, compared to phase-zero-relative commanded rotation. Pivots, source angles and other motion types remain separate."}


def rotate_vector(q,v):
    return mul(mul(normalized(q),tuple(v)+(0.,)),inv(normalized(q)))[:3]

def pivot_parent_position(frame,target,parent,pivot):
    r=frame[target];scale=r["scale"]
    if len(scale)!=3 or min(scale)<=0:raise ValueError("Invalid target scale")
    v=rotate_vector(r["quaternion"],[a*b for a,b in zip(scale,pivot)])
    world=[a+b for a,b in zip(r["position"],v)]
    if not parent:return world
    p=frame[parent];s=p["scale"]
    if min(s)<=0 or max(s)-min(s)>1e-6*max(s):raise ValueError("Nonuniform parent scale")
    local=rotate_vector(inv(normalized(p["quaternion"])),[a-b for a,b in zip(world,p["position"])])
    return [v/k for v,k in zip(local,s)]


def audit_scales(parts,actions,samples):
    """Verify authored vector scale schedules independently. Uniform parent
    scale is required; nonuniform parent transforms can introduce shear."""
    parents={p["id"]:p.get("parent_id") for p in parts};rows=[]
    if len(samples)!=81 or any(abs(s["progress"]-i/80)>1e-8 for i,s in enumerate(samples)):raise ValueError("Incomplete sampled phases")
    frames=[{t["id"]:t for t in s["graph"].get("transforms",[])} for s in samples]
    def local(frame,target):
        scale=frame[target]["scale"];parent=parents[target]
        if len(scale)!=3 or any(not math.isfinite(v) or v<=0 for v in scale):raise ValueError("Invalid target scale")
        if not parent:return scale
        p=frame[parent]["scale"]
        if min(p)<=0 or max(p)-min(p)>1e-6*max(p):raise ValueError("Nonuniform parent scale")
        return [v/q for v,q in zip(scale,p)]
    for i,a in enumerate(actions):
        if a["kind"]!="scale":continue
        row={"action_index":i,"target":a["target"],"status":"unverified","observations":0}
        try:
            params=a["params"]
            expected=[[expected_angle({**params,"keyframes":[{"at":k["at"],"value":k["value"][j]} for k in params["keyframes"]]},s["progress"]) for j in range(3)] for s in samples]
            if any(v<=0 for x in expected for v in x):raise ValueError("Invalid authored scale")
            base=local(frames[0],a["target"])
            errors=[];commands=[];volumes=[]
            for frame,s,wanted in zip(frames,samples,expected):
                m=s["graph"]["behavior"]["measurements"]["motion"+str(i)]
                commanded=m["scale_factors"];actual=local(frame,a["target"])
                if len(commanded)!=3 or any(not math.isfinite(v) for v in commanded):raise ValueError("Invalid scale measurement")
                commands.append(max(abs(x-y) for x,y in zip(commanded,wanted)))
                errors.append(max(abs(v/b-w/q) for v,b,w,q in zip(actual,base,wanted,expected[0])))
                volumes.append(abs(m["relative_volume_factor"]-math.prod(wanted)))
            row.update(status="matches_authored_scale" if max(errors+commands+volumes)<1e-6 else "scale_mismatch",observations=len(errors),max_relative_scale_error=max(errors),max_command_error=max(commands),max_volume_factor_error=max(volumes))
        except (ValueError,KeyError,TypeError,ZeroDivisionError) as e:row["reason"]=str(e)
        rows.append(row)
    return rows


def audit_translations(parts,actions,samples):
    """Check authored translations in the parent frame, not world displacement."""
    if len(samples)!=81 or any(abs(s["progress"]-i/80)>1e-8 for i,s in enumerate(samples)):raise ValueError("Incomplete sampled phases")
    parents={p["id"]:p.get("parent_id") for p in parts}
    frames=[{r["id"]:r for r in s["graph"].get("transforms",[])} for s in samples]
    rows=[]
    for i,a in enumerate(actions):
        if a["kind"]!="translate":continue
        row={"action_index":i,"target":a["target"],"status":"unverified","observations":0}
        try:
            params=a["params"]
            expected=[[expected_angle({**params,"keyframes":[{"at":k["at"],"value":k["value"][j]} for k in params["keyframes"]]},sample["progress"]) for j in range(3)] for sample in samples]
            local=[pivot_parent_position(frame,a["target"],parents[a["target"]],[0,0,0]) for frame in frames]
            if any(not math.isfinite(v) for point in expected+local for v in point):raise ValueError("Nonfinite translation")
            errors=[];commands=[]
            for point,sample,wanted in zip(local,samples,expected):
                cmd=sample["graph"]["behavior"]["measurements"]["motion"+str(i)]["parent_local_offset"]
                if len(cmd)!=3 or any(not math.isfinite(v) for v in cmd):raise ValueError("Invalid translation measurement")
                commands.append(math.dist(cmd,wanted))
                errors.append(math.dist([x-y for x,y in zip(point,local[0])],[x-y for x,y in zip(wanted,expected[0])]))
            row.update(status="matches_authored_translation" if max(errors+commands)<1e-6 else "translation_mismatch",observations=len(errors),max_parent_relative_error=max(errors),max_command_error=max(commands))
        except (ValueError,KeyError,TypeError,ZeroDivisionError) as e:row["reason"]=str(e)
        rows.append(row)
    return rows


def audit_transport(parts,actions,samples):
    """Reconstruct the actual declared polyline from canonical anchors and
    compare marker world position at every phase. Does not verify that the
    chosen path lies inside the physical passage."""
    if len(samples)!=81 or any(abs(s["progress"]-i/80)>1e-8 for i,s in enumerate(samples)):raise ValueError("Incomplete sampled phases")
    pairs=[(a["id"],(p["id"],a["local_point"])) for p in parts for a in p.get("named_anchors",[])]
    anchors=dict(pairs)
    if len(anchors)!=len(pairs):raise ValueError("Ambiguous waypoint identity")
    rows=[]
    for i,a in enumerate(actions):
        if a["kind"]!="marker_transport":continue
        row={"target":a["target"],"action_index":i,"status":"unverified","observations":0}
        try:
            errors=[];commands=[];length_errors=[]
            for sample in samples:
                frame={r["id"]:r for r in sample["graph"]["transforms"]}
                points=[]
                for k in a["params"]["waypoint_anchor_ids"]:
                    owner,local=anchors[k];v=frame[owner]
                    if min(v["scale"])<=0 or max(v["scale"])-min(v["scale"])>1e-6*max(v["scale"]):raise ValueError("Nonuniform waypoint owner scale")
                    offset=rotate_vector(v["quaternion"],[x*y for x,y in zip(local,v["scale"])])
                    points.append([x+y for x,y in zip(v["position"],offset)])
                lengths=[math.dist(x,y) for x,y in zip(points,points[1:])]
                total=sum(lengths)
                if total<=1e-10:raise ValueError("Degenerate path")
                fraction=max(0,min(1,expected_angle(a["params"],sample["progress"])))
                distance=fraction*total;wanted=points[-1]
                for j,length in enumerate(lengths):
                    if length>1e-10 and distance<=length:
                        wanted=[x+(y-x)*distance/length for x,y in zip(points[j],points[j+1])];break
                    distance-=length
                measurement=sample["graph"]["behavior"]["measurements"]["motion"+str(i)]
                errors.append(math.dist(wanted,frame[a["target"]]["position"]))
                commands.append(abs(measurement["path_fraction"]-fraction))
                length_errors.append(abs(measurement["path_length"]-total))
            if not all(math.isfinite(v) for v in errors+commands+length_errors):raise ValueError("Nonfinite path evidence")
            row.update(status="matches_declared_polyline" if max(errors+commands+length_errors)<1e-6 else "transport_mismatch",observations=len(errors),max_position_error=max(errors),max_fraction_error=max(commands),max_length_error=max(length_errors),inside_physical_passage="unverified")
        except (ValueError,KeyError,TypeError,ZeroDivisionError) as e:row["reason"]=str(e)
        rows.append(row)
    return rows


def audit_marker_envelope(parts,actions,samples):
    """Conservative broad-phase evidence: if a marker is outside every
    measured physical-owner AABB, it cannot be inside a passage within them.
    AABB inclusion NEVER proves lumen inclusion. Exclude all tracer owners."""
    if len(samples)!=81 or any(abs(s["progress"]-i/80)>1e-8 for i,s in enumerate(samples)):raise ValueError("Incomplete sampled phases")
    markers={a["target"] for a in actions if a["kind"]=="marker_transport"}
    owners={p["id"] for p in parts if not p.get("helper") and (p.get("shapes") or p.get("module_code"))}-markers
    rows=[]
    for a in actions:
        if a["kind"]!="marker_transport":continue
        target=a["target"];radius=a.get("radius")
        gaps=[];outside=[];fully_outside=[];unknown=[]
        for i,s in enumerate(samples):
            g=s["graph"];ts={r["id"]:r for r in g["transforms"]};boxes={r["id"]:r for r in g["parts"]}
            try:
                p=ts[target]["position"]
                if len(p)!=3 or not owners or not all(math.isfinite(x) for x in p):raise ValueError("missing position or owners")
                d=[]
                for owner in owners:
                    b=boxes[owner];lo,hi=b["min"],b["max"]
                    if len(lo)!=3 or len(hi)!=3 or not all(math.isfinite(x) for x in lo+hi) or any(x>y for x,y in zip(lo,hi)):raise ValueError("invalid bounds")
                    d.append(math.hypot(*(max(0,x-v,v-y) for x,y,v in zip(lo,hi,p))))
                gap=min(d);gaps.append(gap)
                if gap>1e-6:outside.append(i)
                # Radius alone may not reflect an actual scaled rendered marker.
                scale=ts[target].get("scale")
                if type(radius) in (int,float) and radius>0 and isinstance(scale,list) and len(scale)==3 and all(math.isfinite(x) and x>0 for x in scale) and gap>radius*max(scale)+1e-6:fully_outside.append(i)
            except (ValueError,TypeError,KeyError):unknown.append(i)
        rows.append({"target":target,"physical_owners":sorted(owners),"outside_every_owner_aabb_phases":outside,"outside_every_owner_aabb_by_declared_scaled_radius_phases":fully_outside,"unmeasured_phases":unknown,"max_minimum_gap":max(gaps,default=None),"inside_physical_passage":"unverified","scope":"measured owner envelope, not a mesh or lumen test"})
    return rows
