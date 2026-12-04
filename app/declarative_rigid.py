"""Experimental simultaneous rigid-body relationships in a common scene frame.

Inputs are data, not generated code. No subject knowledge or motion templates.
A satisfied solve means the supplied equations agree, not that they are correct.
"""
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

def vector(value,n):
    a=np.asarray(value,dtype=float)
    if a.shape!=(n,) or not np.isfinite(a).all() or np.max(np.abs(a))>1e4:raise ValueError("Invalid finite vector")
    return a

def pose(row):
    p=vector(row["position"],3);q=vector(row["quaternion"],4)
    if abs(np.linalg.norm(q)-1)>1e-6:raise ValueError("Unit quaternion required")
    return p,Rotation.from_quat(q)

def solve_rigid(bodies,relations,initial=None,tolerance=1e-8):
    if not isinstance(bodies,dict) or not 1<=len(bodies)<=32 or not isinstance(relations,list) or not 1<=len(relations)<=128:raise ValueError("Bounded rigid inventory required")
    ids=sorted(bodies);rest={k:pose(bodies[k]) for k in ids}
    if initial is not None and set(initial)!=set(ids):raise ValueError("Seed inventory mismatch")
    seed={k:pose(initial[k]) if initial is not None else rest[k] for k in ids}
    fixed={};compiled=[];seen=set()
    def check(k):
        if k not in rest:raise ValueError("Unknown body: "+str(k))
        return k
    def unit(a):
        v=vector(a,3);n=np.linalg.norm(v)
        if n<1e-12:raise ValueError("Nonzero axis required")
        return v/n
    for r in relations:
        if not isinstance(r,dict) or not isinstance(r.get("id"),str) or r["id"] in seen:raise ValueError("Unique relationship ID required")
        seen.add(r["id"]);kind=r.get("kind")
        keys={"fixed":{"id","kind","body","pose"},"coincident":{"id","kind","a","b","local_a","local_b"},"axis_alignment":{"id","kind","a","b","axis_a","axis_b"},"relative_rotation":{"id","kind","a","b","quaternion"},"distance":{"id","kind","a","b","local_a","local_b","length"}}
        if kind not in keys or set(r)!=keys[kind]:raise ValueError("Malformed rigid relationship")
        if kind=="fixed":
            k=check(r["body"])
            if k in fixed:raise ValueError("Duplicate fixed pose")
            fixed[k]=pose(r["pose"]);continue
        a,b=check(r["a"]),check(r["b"])
        if a==b:raise ValueError("Distinct bodies required")
        if kind=="relative_rotation":
            q=pose({"position":[0,0,0],"quaternion":r["quaternion"]})[1]
            compiled.append((r["id"],kind,a,b,q,None,None))
        elif kind=="axis_alignment":compiled.append((r["id"],kind,a,b,unit(r["axis_a"]),unit(r["axis_b"]),None))
        else:
            length=float(r["length"]) if kind=="distance" else None
            if length is not None and (not np.isfinite(length) or not 0<length<=1e4):raise ValueError("Invalid length")
            compiled.append((r["id"],kind,a,b,vector(r["local_a"],3),vector(r["local_b"],3),length))
    if not fixed:raise ValueError("At least one grounded body required")
    free=[k for k in ids if k not in fixed]
    # Translation is scaled to the actual scene; rotations remain radians.
    scale=max([1.]+[np.linalg.norm(p-fixed[next(iter(fixed))][0]) for p,_ in rest.values()]+[np.linalg.norm(v) for _,kind,_,_,u,v,_ in compiled if kind in ("coincident","distance")]+[np.linalg.norm(u) for _,kind,_,_,u,v,_ in compiled if kind in ("coincident","distance")])
    def unpack(x):
        out=dict(fixed)
        for k,row in zip(free,np.asarray(x).reshape(-1,6)):
            p,q=seed[k];out[k]=(p+scale*row[:3],Rotation.from_rotvec(row[3:])*q)
        return out
    def blocks(state):
        out={}
        for rid,kind,a,b,u,v,length in compiled:
            pa,qa=state[a];pb,qb=state[b]
            if kind=="relative_rotation":e=(u.inv()*qa.inv()*qb).as_rotvec()
            elif kind=="axis_alignment":e=qa.apply(u)-qb.apply(v)
            else:
                delta=pa+qa.apply(u)-pb-qb.apply(v)
                e=delta/scale if kind=="coincident" else np.array([(np.linalg.norm(delta)-length)/scale])
            out[rid]=e
        return out
    def residual(x):
        b=blocks(unpack(x))
        return np.concatenate(list(b.values())) if b else np.zeros(1)
    if free and compiled:
        fit=least_squares(residual,np.zeros(6*len(free)),max_nfev=350,ftol=1e-12,xtol=1e-12,gtol=1e-12)
        solved=unpack(fit.x);rank=int(np.linalg.matrix_rank(fit.jac,tol=1e-8));evaluations=int(fit.nfev)
    else:solved=unpack(np.zeros(6*len(free)));rank=evaluations=0
    errors={k:float(np.linalg.norm(v)) for k,v in blocks(solved).items()}
    maximum=max(errors.values(),default=0.)
    return {"poses":{k:{"position":solved[k][0].tolist(),"quaternion":solved[k][1].as_quat().tolist()} for k in ids},"residuals_normalized":errors,"maximum_normalized_residual":maximum,"scene_scale":float(scale),"satisfied":maximum<=tolerance,"jacobian_rank":rank,"free_dofs":6*len(free),"locally_underdetermined":rank<6*len(free),"evaluations":evaluations,"scientific_certification":False}

def solve_rigid_sequence(bodies,frames):
    if not isinstance(frames,list) or not 1<=len(frames)<=81:raise ValueError("Expected 1–81 frames")
    rows=[];seed=None
    for relations in frames:
        r=solve_rigid(bodies,relations,seed)
        first_error=r["maximum_normalized_residual"]
        r["continuation_recovery"]={"attempted":False,"used":False,"initial_residual":first_error}
        if not r["satisfied"] and seed is not None:
            candidate=solve_rigid(bodies,relations)
            recovery={"attempted":True,"used":bool(candidate["satisfied"]),"initial_residual":first_error,"rest_seed_residual":candidate["maximum_normalized_residual"]}
            if candidate["satisfied"]:
                r=candidate
            r["continuation_recovery"]=recovery
        if seed is not None and r["satisfied"]:
            jumps=[(float(np.linalg.norm(pose(r["poses"][k])[0]-pose(seed[k])[0])),float((pose(seed[k])[1].inv()*pose(r["poses"][k])[1]).magnitude())) for k in seed]
            r["continuation_pose_delta"]={"max_translation":max(v[0] for v in jumps),"max_rotation_radians":max(v[1] for v in jumps),"continuous_branch_certified":False}
        rows.append(r)
        if not r["satisfied"]:break
        seed=r["poses"]
    return rows

def local_pose_tracks(parts,frames,rest):
    """Convert solved world poses to existing parent-local tracks; no scaling.
    Unsolved descendants keep original local transforms, not fabricated poses."""
    if len(frames)!=81 or not all(r["satisfied"] for r in frames):raise ValueError("All 81 solved phases required")
    ids={p["id"]:p for p in parts};tracks={}
    for k in frames[0]["poses"]:
        if k not in ids:raise ValueError("Unknown solved body")
        parent=ids[k].get("parent_id");rows=[]
        for frame in frames:
            p,q=pose(frame["poses"][k])
            if parent:
                if parent not in frame["poses"]:raise ValueError("Solved body's parent must be solved")
                a,b=pose(frame["poses"][parent]);p=b.inv().apply(p-a);q=b.inv()*q
            rows.append(np.r_[p,q.as_quat()].tolist())
        # Quaternion signs are continuous for interpolation.
        for i in range(1,len(rows)):
            if np.dot(rows[i-1][3:],rows[i][3:])<0:rows[i][3:]=[-x for x in rows[i][3:]]
        p0,q0=pose(rest[k]);parent0=rest.get(parent)
        if parent0:
            a,b=pose(parent0);p0=b.inv().apply(p0-a);q0=b.inv()*q0
        same=all(np.linalg.norm(np.asarray(v[:3])-p0)<1e-9 and abs(np.dot(v[3:],q0.as_quat()))>1-1e-12 for v in rows)
        if not same:tracks[k]=[[round(float(x),10) for x in row] for row in rows]
    return tracks
