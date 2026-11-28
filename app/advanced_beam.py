"""Educational linear Euler-Bernoulli beam FEM, SI: m, kN, kPa.
Straight, prismatic beam; small deformation; no safety/design use."""
from math import isfinite
from pydantic import BaseModel, Field, model_validator
from typing import Literal

class Support(BaseModel):
    x: float
    kind: Literal["pin","roller","fixed"]
class Load(BaseModel):
    x: float
    vertical: float=0
    horizontal: float=0
    couple: float=0
class BeamCase(BaseModel):
    length: float=Field(gt=0,le=100)
    young_gpa: float=Field(gt=0,le=1000)
    area: float=Field(gt=0,le=100)
    inertia: float=Field(gt=0,le=100)
    depth: float=Field(gt=0,le=10)
    density: float=Field(default=0,ge=0,le=30000)
    udl: float=Field(default=0,ge=-10000,le=10000)
    supports: list[Support]=Field(min_length=1,max_length=8)
    loads: list[Load]=Field(default_factory=list,max_length=12)
    @model_validator(mode="after")
    def check(self):
        if any(not isfinite(v) for v in (self.length,self.young_gpa,self.area,self.inertia,self.depth,self.density,self.udl)):raise ValueError("Nonfinite input")
        if len({s.x for s in self.supports})!=len(self.supports):raise ValueError("Duplicate supports")
        for s in self.supports:
            if not 0<=s.x<=self.length:raise ValueError("Support outside beam")
        for p in self.loads:
            if not 0<=p.x<=self.length or any(not isfinite(v) or abs(v)>1e5 for v in (p.vertical,p.horizontal,p.couple)):raise ValueError("Invalid load")
        return self

def linear_solve(a,b):
    n=len(b)
    # Diagonal scaling avoids mixing translation and rotation magnitudes in pivot tests.
    scale=[abs(a[i][i])**.5 for i in range(n)]
    if any(x<=0 for x in scale):raise ValueError("Unrestrained mechanism")
    a=[[a[i][j]/scale[i]/scale[j] for j in range(n)]+[b[i]/scale[i]] for i in range(n)]
    for k in range(n):
        pivot=max(range(k,n),key=lambda i:abs(a[i][k]))
        if abs(a[pivot][k])<1e-11:raise ValueError("Unstable or ill-conditioned structure")
        a[k],a[pivot]=a[pivot],a[k]
        for i in range(k+1,n):
            c=a[i][k]/a[k][k]
            if c:
                for j in range(k+1,n+1):a[i][j]-=c*a[k][j]
                a[i][k]=0
    z=[0.]*n
    for i in reversed(range(n)):z[i]=(a[i][-1]-sum(a[i][j]*z[j] for j in range(i+1,n)))/a[i][i]
    return [z[i]/scale[i] for i in range(n)]

def analyze(case):
    L=case.length; E=case.young_gpa*1e6; EI=E*case.inertia; EA=E*case.area
    # Positive vertical input is downward; solver's displacement is upward.
    q=-(case.udl+case.density*case.area*9.80665/1000)
    xs=sorted(set([0.,L]+[s.x for s in case.supports]+[p.x for p in case.loads]+[L*i/16 for i in range(1,16)]))
    if min(b-a for a,b in zip(xs,xs[1:]))<L*1e-8:raise ValueError("Nodes too close")
    n=3*len(xs); K=[[0.]*n for _ in range(n)]; F=[0.]*n; elements=[]
    for i,(a,b) in enumerate(zip(xs,xs[1:])):
        l=b-a; k=[[0.]*6 for _ in range(6)]
        k[0][0]=k[3][3]=EA/l;k[0][3]=k[3][0]=-EA/l
        ids=[1,2,4,5]; t=EI/l**3
        m=[[12,6*l,-12,6*l],[6*l,4*l*l,-6*l,2*l*l],[-12,-6*l,12,-6*l],[6*l,2*l*l,-6*l,4*l*l]]
        for j in range(4):
            for h in range(4):k[ids[j]][ids[h]]=t*m[j][h]
        f=[0,q*l/2,q*l*l/12,0,q*l/2,-q*l*l/12]
        ix=list(range(3*i,3*i+6));elements.append((a,b,k,f,ix))
        for j,u in enumerate(ix):
            F[u]+=f[j]
            for h,v in enumerate(ix):K[u][v]+=k[j][h]
    for p in case.loads:
        i=3*xs.index(p.x);F[i]+=p.horizontal;F[i+1]-=p.vertical;F[i+2]+=p.couple
    fixed=set()
    for s in case.supports:
        i=3*xs.index(s.x);fixed.add(i+1)
        if s.kind in ("pin","fixed"):fixed.add(i)
        if s.kind=="fixed":fixed.add(i+2)
    # Free axial translation under purely vertical loads is an arbitrary reference, not a bending instability.
    if not any(i%3==0 for i in fixed):
        if any(p.horizontal for p in case.loads):raise ValueError("Horizontal load without horizontal restraint")
        fixed.add(0)
    free=[i for i in range(n) if i not in fixed];u=[0.]*n
    for i,v in zip(free,linear_solve([[K[i][j] for j in free] for i in free],[F[i] for i in free])):u[i]=v
    R=[sum(k*v for k,v in zip(row,u))-f for row,f in zip(K,F)]
    reactions=[]
    for s in case.supports:
        i=3*xs.index(s.x);reactions.append({"x":s.x,"kind":s.kind,"horizontal_kn":R[i] if s.kind!="roller" else 0,"vertical_kn":R[i+1],"moment_knm":R[i+2] if s.kind=="fixed" else 0})
    samples=[]
    for a,b,k,f,ix in elements:
        l=b-a;ue=[u[i] for i in ix];end=[sum(v*w for v,w in zip(row,ue))-force for row,force in zip(k,f)]
        for j in range(9):
            z=l*j/8;r=z/l
            # Exact distributed-load particular solution added to Hermite interpolation.
            v=(1-3*r*r+2*r**3)*ue[1]+l*(r-2*r*r+r**3)*ue[2]+(3*r*r-2*r**3)*ue[4]+l*(-r*r+r**3)*ue[5]+q*z*z*(l-z)**2/(24*EI)
            moment=-end[2]+end[1]*z+q*z*z/2
            shear=end[1]+q*z
            axial=-end[0];stress=abs(axial/case.area)+abs(moment)*case.depth/(2*case.inertia)
            samples.append({"x":a+z,"deflection_mm":1000*v,"shear_kn":shear,"moment_knm":moment,"axial_kn":axial,"extreme_normal_stress_mpa":stress/1000,"extreme_normal_strain":stress/E})
    residual=max((abs(R[i]) for i in free),default=0)
    if residual>1e-5*max(1.,max(abs(v) for v in F)):raise ValueError("Equilibrium residual too large")
    return {"reactions":reactions,"samples":samples,"self_weight_kn_m":case.density*case.area*9.80665/1000,"residual":residual,"assumptions":"Linear elastic prismatic Euler–Bernoulli beam, small deflections; educational only. No material yielding, buckling, shear deformation or design certification."}
