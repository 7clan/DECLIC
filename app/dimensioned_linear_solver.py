"""Bounded linear solver with explicit dimensional signatures and evidence.
A dimensionally valid model is not necessarily a correct physical model.
No guessed coefficients, no least-squares substitution for unresolved systems.
"""
import math
def solve_linear(raw):
    import numpy as np
    if set(raw)!={"variables","equations"}:raise ValueError("Linear system contract")
    variables=raw["variables"];equations=raw["equations"]
    if not 1<=len(variables)<=64 or not 1<=len(equations)<=128:raise ValueError("System budget")
    def dims(v):
        if not isinstance(v,list) or len(v)!=7 or any(type(i) is not int or abs(i)>12 for i in v):raise ValueError("Seven SI base dimensions required")
        return tuple(v)
    def number(v):
        if type(v) not in (int,float) or not math.isfinite(v):raise ValueError("Finite SI value required")
        return float(v)
    ids=[v["id"] for v in variables]
    if len(set(ids))!=len(ids):raise ValueError("Duplicate variable")
    dimensions={v["id"]:dims(v["dimension"]) for v in variables}
    matrix=[];rhs=[];receipts=[]
    for row in equations:
        dim=dims(row["dimension"])
        if not isinstance(row.get("evidence"),str) or not row["evidence"].strip():raise ValueError("Equation evidence required")
        coeffs=row["terms"];seen=set();a=[0.]*len(ids)
        for c in coeffs:
            k=c["variable"]
            if k not in dimensions or k in seen:raise ValueError("Unknown/duplicate coefficient variable")
            cd=dims(c["dimension"])
            if tuple(x+y for x,y in zip(cd,dimensions[k]))!=dim:raise ValueError("Dimensionally incompatible term")
            a[ids.index(k)]=number(c["coefficient_si"]);seen.add(k)
        b=number(row["rhs_si"])
        if not any(a):raise ValueError("Empty coefficient row")
        matrix.append(a);rhs.append(b);receipts.append({"id":row["id"],"evidence":row["evidence"],"dimension":dim})
    A=np.array(matrix,float);b=np.array(rhs,float)
    scale=np.linalg.norm(A,axis=1)
    if not np.isfinite(scale).all() or np.any(scale==0):raise ValueError("Invalid row scale")
    Ar=A/scale[:,None];br=b/scale
    col=np.linalg.norm(Ar,axis=0)
    if np.any(col==0):raise ValueError("Unconstrained variable")
    An=Ar/col[None,:]
    x,resid,rank,sv=np.linalg.lstsq(An,br,rcond=None)
    if rank!=len(ids):raise ValueError("Underdetermined or singular system")
    x=x/col
    if not np.isfinite(x).all():raise ValueError("Nonfinite solution")
    err=A@x-b
    tol=1e-9*(np.abs(A)@np.abs(x)+np.abs(b))+1e-12
    if np.any(np.abs(err)>tol):raise ValueError("Inconsistent linear system")
    condition=float(sv[0]/sv[-1])
    if not math.isfinite(condition) or condition>1e10:raise ValueError("Ill-conditioned normalized system")
    return {"values_si":dict(zip(ids,x.tolist())),"rank":int(rank),"condition_estimate":condition,"equation_receipts":[{**r,"residual_si":float(e)} for r,e in zip(receipts,err)],"scientific_certification":False}
