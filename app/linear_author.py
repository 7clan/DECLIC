"""Generic undamped linear dynamics with source-defined visual attachments.
No named subject templates: rigid pieces and deformable connecting members are
declared by the model. Coordinates are SI or explicitly normalized."""
from typing import Literal
from pathlib import Path
import numpy as np
from pydantic import Field
from .solver_author import Strict,Vec,ID,matrix,color_mesh
class Solid(Strict):
    id:ID
    center:Vec
    dimensions:Vec
    weights:list[float]
    color:tuple[float,float,float,float]
class Member(Strict):
    id:ID
    start:Vec
    end:Vec
    start_weights:list[float]
    end_weights:list[float]
    width:float=Field(gt=0,le=10)
    depth:float=Field(gt=0,le=10)
    color:tuple[float,float,float,float]
    interpolation:Literal["linear","zero_end_slope"]
class Linear(Strict):
    solver:Literal["linear_dynamics"]
    title:str
    source_pages:list[int]=Field(min_length=1,max_length=8)
    assumptions:list[str]=Field(max_length=16)
    duration:float=Field(gt=.1,le=30)
    masses:list[float]=Field(min_length=1,max_length=12)
    stiffness:list[list[float]]
    initial_displacement:list[float]
    initial_velocity:list[float]
    step_force:list[float]
    direction:Vec
    up_axis:Literal['x','y','z']
    display_displacement_scale:float=Field(gt=0,le=1000)
    solids:list[Solid]=Field(min_length=1,max_length=40)
    members:list[Member]=Field(min_length=1,max_length=40)
def solve(p,out):
    import trimesh
    from scipy.integrate import solve_ivp
    n=len(p.masses);m=np.asarray(p.masses);K=np.asarray(p.stiffness);u0=np.asarray(p.initial_displacement);v0=np.asarray(p.initial_velocity);F=np.asarray(p.step_force);axis=np.asarray(p.direction)
    if K.shape!=(n,n) or any(a.shape!=(n,) for a in [u0,v0,F]) or (m<=0).any() or not np.allclose(K,K.T) or abs(np.linalg.norm(axis)-1)>1e-6:raise ValueError("Invalid linear system dimensions or symmetry")
    D=np.diag(1/np.sqrt(m));lam,V=np.linalg.eigh(D@K@D)
    if min(lam)<=0:raise ValueError("Stiffness must be positive definite")
    w=np.sqrt(lam);A=D@V;eq=np.linalg.solve(K,F)
    z0=V.T@np.diag(np.sqrt(m))@(u0-eq);zd=V.T@np.diag(np.sqrt(m))@v0
    t=np.linspace(0,p.duration,81)
    U=np.array([eq+A@(z0*np.cos(w*s)+zd*np.sin(w*s)/w) for s in t])
    ref=solve_ivp(lambda t,y:np.r_[y[n:],(F-K@y[:n])/m],(0,p.duration),np.r_[u0,v0],t_eval=t,rtol=1e-10,atol=1e-12,method="DOP853")
    assert ref.success
    error=float(np.max(np.abs(U-ref.y[:n].T)))
    if error>1e-6*max(1,float(np.max(np.abs(U)))):raise ValueError("Independent integration disagrees")
    if np.max(np.ptp(U,axis=0))<1e-8:raise ValueError("No computed displacement")
    scene=trimesh.Scene();meshes={};phases=[];records={}
    # A single proper basis change covers geometry, deformed endpoints and motion.
    Q={'z':np.eye(3),'y':np.array([[1,0,0],[0,0,-1],[0,1,0]]),'x':np.array([[0,0,-1],[0,1,0],[1,0,0]])}[p.up_axis]
    B=matrix([0,0,0],Q)
    def W(v):
        a=np.asarray(v)
        if a.shape!=(n,) or np.max(np.abs(a))>10:raise ValueError("Invalid displacement binding")
        return a
    def add(name,mesh,c):
        if name in meshes or any(not 0<=a<=1 for a in c):raise ValueError("Invalid visual component")
        scene.add_geometry(color_mesh(mesh,c),node_name=name,geom_name=name)
        meshes[name]={"triangles":len(mesh.faces)}
    for s in p.solids:
        if min(s.dimensions)<=0:raise ValueError("Invalid dimensions")
        W(s.weights);add(s.id,trimesh.creation.box(extents=s.dimensions),s.color)
    N=16
    for b in p.members:
        W(b.start_weights);W(b.end_weights)
        if np.linalg.norm(np.asarray(b.end)-b.start)<1e-8:raise ValueError("Zero rest length")
        for i in range(N):add(f"{b.id}_{i:02}",trimesh.creation.box(extents=[b.width,b.depth,1]),b.color)
    maxgap=0
    def points(b,u):
        a=np.array(b.start);c=np.array(b.end);d0=float(W(b.start_weights)@u);d1=float(W(b.end_weights)@u)
        return np.array([(1-s)*a+s*c+axis*p.display_displacement_scale*(d0+(d1-d0)*(s if b.interpolation=="linear" else s*s*(3-2*s))) for s in np.linspace(0,1,N+1)])
    for k,u in enumerate(U):
        M={}
        for s in p.solids:M[s.id]=matrix(np.array(s.center)+axis*p.display_displacement_scale*float(W(s.weights)@u),np.eye(3)).tolist()
        for b in p.members:
            pts=points(b,u);prev=None
            for i,(a,c) in enumerate(zip(pts[:-1],pts[1:])):
                diff=c-a;length=np.linalg.norm(diff)
                if length<1e-8:raise ValueError("Collapsed member segment")
                z=diff/length;x=np.cross([0,1,0],z)
                if np.linalg.norm(x)<1e-6:x=np.cross([1,0,0],z)
                x=x/np.linalg.norm(x);y=np.cross(z,x)
                mat=matrix((a+c)/2,np.column_stack([x,y,diff]))
                left=(mat@np.array([0,0,-.5,1]))[:3];right=(mat@np.array([0,0,.5,1]))[:3]
                if prev is not None:maxgap=max(maxgap,float(np.linalg.norm(prev-left)))
                prev=right;M[f"{b.id}_{i:02}"]=mat.tolist()
        phases.append({"progress":k/80,"time":float(t[k]),"world_transforms":{name:(B@np.asarray(v)).tolist() for name,v in M.items()},"coordinates":u.tolist()})
    for name,M in phases[0]["world_transforms"].items():scene.graph.update(frame_to=name,matrix=np.array(M),geometry=name)
    metrics={"solver":"mass-normalized modal superposition, independently integrated DOP853","natural_frequencies_rad_s":w.tolist(),"initial_error":float(np.max(np.abs(U[0]-u0))),"independent_integration_max_abs_error":error,"maximum_visual_centerline_segment_gap":maxgap,"max_displacement":np.max(np.abs(U),axis=0).tolist(),"display_displacement_scale":p.display_displacement_scale,"source_up_axis":p.up_axis,"scope":"Linear undamped DOFs, constant step load. Member curve is a display interpolation, not a nonlinear finite-element stress solution."}
    return scene,{"meshes":meshes,"phases":phases},metrics
