"""Experimental data-only simultaneous point relationship solver.

No PDF interpreter, subject templates, generated code or renderer modifications.
All coordinates use one declared scene frame. A solution is only a numerical
configuration, not proof of unique or scientifically correct interpretation.
"""
import numpy as np
from scipy.optimize import least_squares

def solve_relationships(points, relationships, initial=None, tolerance=1e-7):
    if not isinstance(points,dict) or not 1<=len(points)<=64 or not isinstance(relationships,list) or not 1<=len(relationships)<=128:
        raise ValueError("Bounded point and relationship inventory required")
    ids=sorted(points)
    if any(not isinstance(k,str) for k in ids):raise ValueError("Point IDs must be strings")
    rest=np.asarray([points[k] for k in ids],dtype=float)
    if rest.shape!=(len(ids),3) or not np.isfinite(rest).all() or np.max(np.abs(rest))>1e4:raise ValueError("Finite 3D scene coordinates required")
    lookup={k:i for i,k in enumerate(ids)}
    fixed={};rows=[];seen=set()
    def point(k):
        if k not in lookup:raise ValueError("Unknown point: "+str(k))
        return lookup[k]
    def vector(v):
        a=np.asarray(v,dtype=float)
        if a.shape!=(3,) or not np.isfinite(a).all() or np.max(np.abs(a))>1e4:raise ValueError("Invalid vector")
        return a
    for r in relationships:
        if not isinstance(r,dict) or not isinstance(r.get("id"),str) or r["id"] in seen:raise ValueError("Unique relationship ID required")
        seen.add(r["id"]);kind=r.get("kind")
        fields={"fixed":{"id","kind","point","value"},"coincident":{"id","kind","a","b"},"distance":{"id","kind","a","b","length"},"on_axis":{"id","kind","point","origin","axis"}}
        if kind not in fields or set(r)!=fields[kind]:raise ValueError("Unknown or malformed relationship")
        if kind=="fixed":
            i=point(r["point"]);v=vector(r["value"])
            if i in fixed and not np.array_equal(fixed[i],v):raise ValueError("Conflicting fixed coordinates")
            fixed[i]=v
        elif kind=="on_axis":
            i=point(r["point"]);o=point(r["origin"]);a=vector(r["axis"]);n=np.linalg.norm(a)
            if n<1e-12 or i==o:raise ValueError("Nonzero axis and distinct origin required")
            rows.append((r["id"],kind,i,o,a/n))
        else:
            a,b=point(r["a"]),point(r["b"])
            if a==b:raise ValueError("Distinct point identities required")
            v=None
            if kind=="distance":
                v=float(r["length"])
                if not np.isfinite(v) or not 0<v<=1e4:raise ValueError("Positive finite distance required")
            rows.append((r["id"],kind,a,b,v))
    free=[i for i in range(len(ids)) if i not in fixed]
    seed=rest.copy()
    if initial is not None:
        if set(initial)!=set(ids):raise ValueError("Initial point inventory differs")
        seed=np.asarray([vector(initial[k]) for k in ids])
    for i,v in fixed.items():seed[i]=v
    def unpack(x):
        y=seed.copy()
        if free:y[free]=np.asarray(x).reshape(-1,3)
        return y
    def blocks(y):
        result=[]
        for rid,kind,a,b,v in rows:
            d=y[a]-y[b]
            e=d if kind=="coincident" else d-v*np.dot(d,v) if kind=="on_axis" else np.array([np.linalg.norm(d)-v])
            result.append((rid,np.asarray(e)))
        return result
    def residual(x):
        b=blocks(unpack(x))
        return np.concatenate([v for _,v in b]) if b else np.array([0.])
    if free and rows:
        fit=least_squares(residual,seed[free].ravel(),max_nfev=300,ftol=1e-12,xtol=1e-12,gtol=1e-12)
        y=unpack(fit.x);rank=int(np.linalg.matrix_rank(fit.jac,tol=1e-8));evaluations=int(fit.nfev)
    else:y=seed;rank=0;evaluations=0
    errors={rid:float(np.linalg.norm(v)) for rid,v in blocks(y)}
    maximum=max(errors.values(),default=0.)
    return {"points":{k:y[i].tolist() for i,k in enumerate(ids)},"residuals":errors,"max_residual":maximum,"satisfied":maximum<=tolerance,"free_coordinates":3*len(free),"jacobian_rank":rank,"locally_underdetermined":rank<3*len(free),"evaluations":evaluations,"scientific_certification":False}

def solve_sequence(points, frames):
    if not isinstance(frames,list) or not 1<=len(frames)<=81:raise ValueError("Expected 1–81 frames")
    # Continuation selects a nearby branch, not a proof of global uniqueness.
    output=[];seed=None
    for relationships in frames:
        row=solve_relationships(points,relationships,seed)
        output.append(row)
        if row["satisfied"]:seed=row["points"]
    return output
