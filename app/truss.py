"""Educational 2D pin-jointed truss: small strains, monotonic bilinear material.
SI units: metres, kN, GPa and MPa. No buckling, unloading or design certification."""
from math import hypot,isfinite
from pydantic import BaseModel,Field,model_validator
from .advanced_beam import linear_solve
class Node(BaseModel):
    x:float=Field(ge=-100,le=100)
    y:float=Field(ge=-100,le=100)
    fix_x:bool=False
    fix_y:bool=False
    fx:float=Field(default=0,ge=-100000,le=100000)
    fy:float=Field(default=0,ge=-100000,le=100000)
class Member(BaseModel):
    a:int=Field(ge=0)
    b:int=Field(ge=0)
    area:float=Field(gt=0,le=10)
    young_gpa:float=Field(gt=0,le=1000)
    yield_mpa:float|None=Field(default=None,gt=0,le=10000)
    hardening_ratio:float=Field(default=.02,gt=0,le=1)
class TrussCase(BaseModel):
    nodes:list[Node]=Field(min_length=2,max_length=25)
    members:list[Member]=Field(min_length=1,max_length=60)
    load_steps:int=Field(default=10,ge=1,le=30)
    @model_validator(mode="after")
    def geometry(self):
        seen=set()
        for m in self.members:
            if m.a==m.b or max(m.a,m.b)>=len(self.nodes):raise ValueError("Invalid member endpoints")
            pair=tuple(sorted((m.a,m.b)))
            if pair in seen:raise ValueError("Duplicate member")
            seen.add(pair)
            a,b=self.nodes[m.a],self.nodes[m.b]
            if hypot(b.x-a.x,b.y-a.y)<1e-6:raise ValueError("Zero-length member")
        return self

def material(strain,m):
    e=m.young_gpa*1000 # MPa
    if m.yield_mpa is None or abs(strain)<=m.yield_mpa/e:return e*strain,e,False
    sign=1 if strain>=0 else -1
    return sign*(m.yield_mpa+e*m.hardening_ratio*(abs(strain)-m.yield_mpa/e)),e*m.hardening_ratio,True

def solve(case):
    n=2*len(case.nodes);u=[0.]*n;loads=[v for p in case.nodes for v in (p.fx,p.fy)]
    fixed={2*i+j for i,p in enumerate(case.nodes) for j,f in enumerate((p.fix_x,p.fix_y)) if f}
    free=[i for i in range(n) if i not in fixed]
    elements=[]
    for m in case.members:
        a,b=case.nodes[m.a],case.nodes[m.b]
        l=hypot(b.x-a.x,b.y-a.y);c=(b.x-a.x)/l;s=(b.y-a.y)/l
        elements.append((m,l,[-c,-s,c,s],[2*m.a,2*m.a+1,2*m.b,2*m.b+1]))
    def assemble():
        k=[[0.]*n for _ in range(n)];internal=[0.]*n;results=[]
        for m,l,B,ix in elements:
            strain=sum(b*u[i] for b,i in zip(B,ix))/l
            stress,tangent,yielded=material(strain,m);force=1000*stress*m.area
            results.append({"a":m.a,"b":m.b,"strain":strain,"stress_mpa":stress,"axial_kn":force,"yielded":yielded})
            for i,bi in zip(ix,B):
                internal[i]+=bi*force
                for j,bj in zip(ix,B):k[i][j]+=1000*tangent*m.area/l*bi*bj
        return k,internal,results
    history=[]
    for step in range(1,case.load_steps+1):
        factor=step/case.load_steps
        target=[factor*v for v in loads]
        for iteration in range(40):
            k,internal,members=assemble()
            residual=[target[i]-internal[i] for i in free]
            error=max(map(abs,residual),default=0)
            if error<1e-7*max(1,max(map(abs,target))):
                # Verify stiffness even at zero residual to reject mechanisms.
                if free:linear_solve([[k[i][j] for j in free] for i in free],[0.]*len(free))
                break
            du=linear_solve([[k[i][j] for j in free] for i in free],residual)
            for i,d in zip(free,du):u[i]+=d
            if any(not isfinite(v) or abs(v)>100 for v in u):raise ValueError("Displacement outside educational range")
        else:raise ValueError("Nonlinear solution did not converge")
        history.append({"factor":factor,"max_displacement_mm":1000*max(hypot(u[i],u[i+1]) for i in range(0,n,2)),"yielded_members":sum(m["yielded"] for m in members)})
    return {"nodes":[{"x":p.x,"y":p.y,"ux_mm":1000*u[2*i],"uy_mm":1000*u[2*i+1],"rx_kn":internal[2*i]-loads[2*i] if p.fix_x else 0,"ry_kn":internal[2*i+1]-loads[2*i+1] if p.fix_y else 0} for i,p in enumerate(case.nodes)],"members":members,"history":history,"residual_kn":error,"notice":"Small-displacement pin-jointed truss; monotonic symmetric bilinear material, not cyclic plasticity or buckling. Educational only; not structural design."}
