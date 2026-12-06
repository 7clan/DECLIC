"""Shared-node Hermite centerline interpolation. Prescribed nodal states,
not an equilibrium/FE solver. Every incident element reads the same node state.
Coordinates and tangent vectors must be supplied explicitly; no invented forces.
"""
import math
def compile_assembly(raw):
    if set(raw)!={"nodes","members"}:raise ValueError("Shared-node contract")
    ns=raw["nodes"];ms=raw["members"]
    if not 2<=len(ns)<=96 or not 1<=len(ms)<=128:raise ValueError("Assembly budget")
    def vec(v):
        if not isinstance(v,list) or len(v)!=3 or any(type(x) not in (float,int) or not math.isfinite(x) or abs(x)>1e4 for x in v):raise ValueError("Finite 3D vector")
        return tuple(v)
    nodes={}
    for n in ns:
        if set(n)!={"id","rest","displacement","fixed"} or not isinstance(n["id"],str) or n["id"] in nodes or type(n["fixed"]) is not bool:raise ValueError("Invalid node")
        rest=vec(n["rest"]);delta=vec(n["displacement"])
        if n["fixed"] and any(delta):raise ValueError("Fixed node cannot move")
        nodes[n["id"]]=(rest,delta,n["fixed"])
    members={}
    for m in ms:
        if set(m)!={"id","a","b","tangent_a","tangent_b","delta_tangent_a","delta_tangent_b"} or m["id"] in members or m["a"]==m["b"] or any(k not in nodes for k in (m["a"],m["b"])):raise ValueError("Invalid member identity")
        if math.dist(nodes[m["a"]][0],nodes[m["b"]][0])<1e-8:raise ValueError("Coincident rest endpoints")
        members[m["id"]]=(m["a"],m["b"],*[vec(m[k]) for k in ("tangent_a","tangent_b","delta_tangent_a","delta_tangent_b")])
    def evaluate(p,sections=16):
        if not math.isfinite(p) or not 0<=p<=1 or not 2<=sections<=64:raise ValueError("Phase or section budget")
        world={k:tuple(x+p*d for x,d in zip(rest,delta)) for k,(rest,delta,_) in nodes.items()}
        result={}
        for key,(a,b,ta,tb,da,db) in members.items():
            a0,b0=world[a],world[b];ta=tuple(x+p*d for x,d in zip(ta,da));tb=tuple(x+p*d for x,d in zip(tb,db))
            pts=[a0]
            for i in range(1,sections):
                s=i/sections;h00=2*s**3-3*s*s+1;h10=s**3-2*s*s+s;h01=-2*s**3+3*s*s;h11=s**3-s*s
                pts.append(tuple(h00*a0[j]+h10*ta[j]+h01*b0[j]+h11*tb[j] for j in range(3)))
            pts.append(b0)
            result[key]={"a":a,"b":b,"points":pts}
        return {"phase":p,"nodes":world,"members":result}
    return evaluate
