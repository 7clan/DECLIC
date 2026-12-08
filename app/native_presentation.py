"""Reusable presentation helpers: coordinate frames, linear response envelopes,
and connected display geometry. Physics and presentation remain separate."""
import copy,re
import numpy as np

def enum_value(value,allowed,field):
    """Accept exact values or an exact token with a parenthesized explanation; no semantic guessing."""
    if not isinstance(value,str):raise ValueError(f"{field}: expected one of {allowed}")
    m=re.fullmatch(r"\s*([A-Za-z_]+)\s*(?:\([^()]*\))?\s*",value)
    if m:
        choices=[v for v in allowed if v.casefold()==m.group(1).casefold()]
        if len(choices)==1:return choices[0]
    raise ValueError(f"{field}: expected one of {allowed}; got {value[:100]!r}")

def canonical_scene(p):
    p=copy.deepcopy(p)
    up=enum_value(p.get("up_axis","Z"),("X","Y","Z"),"up_axis")
    transforms={"Z":np.eye(3),"Y":np.array([[1,0,0],[0,0,-1],[0,1,0]]),"X":np.array([[0,0,-1],[0,1,0],[1,0,0]])}
    if up not in transforms:raise ValueError("up_axis must be X, Y or Z")
    R=transforms[up]
    for r in p["coordinates"]:
        for k in ("origin","axis"):r[k]=(R@np.asarray(r[k],float)).tolist()
    for r in p["solids"]:
        r["center"]=(R@np.asarray(r["center"],float)).tolist()
        r["half_size"]=(abs(R)@np.asarray(r["half_size"],float)).tolist()
    for r in p["members"]:
        for k in ("start","end"):r[k]["point"]=(R@np.asarray(r[k]["point"],float)).tolist()
    p["up_axis"]="Z"
    for r in p["members"]:r["kind"]=enum_value(r.get("kind","beam"),("beam","spring","straight"),"member kind")
    return p,{"input_up":up,"native_up":"Z","rotation":R.tolist()}

def response_bound(p):
    """Conservative undamped step modal displacement bound, no time sampling.
    Each modal contribution is bounded separately, including zero modes."""
    rows=p["coordinates"];ids=[r["id"] for r in rows];m=np.asarray([r["mass"] for r in rows],float)
    K=np.asarray(p["stiffness"],float);F=np.asarray(p["force"],float)
    S=np.diag(1/np.sqrt(m));lam,V=np.linalg.eigh(S@K@S);g=V.T@S@F
    modal=np.array([2*abs(g[i])/v if v>1e-9 else abs(g[i])*float(p["duration"])**2/2 for i,v in enumerate(lam)])
    axes={}
    for r in rows:
        v=np.asarray(r["axis"],float);axes[r["id"]]=v/np.linalg.norm(v)
    worst=0.
    for member in p["members"]:
        a,b=member["start"],member["end"];length=np.linalg.norm(np.asarray(b["point"])-a["point"])
        D=np.zeros((3,len(ids)))
        for sign,r in ((-1,a),(1,b)):
            if r["owner"] in ids:D[:,ids.index(r["owner"])]+=sign*axes[r["owner"]]
        bound=float(np.sum(np.linalg.norm(D@S@V,axis=0)*modal))
        worst=max(worst,bound/max(length,1e-12))
    return worst

def presentation_policy(p):
    p,frame=canonical_scene(p)
    # The 5% cap is a conservative illustrative visual range, not a code or
    # universal physical-validity threshold. Never change source-specified loads.
    policy=enum_value(p.get("load_policy","source_exact"),("source_exact","illustrative_normalized"),"load_policy")
    p["load_policy"]=policy
    if policy not in ("source_exact","illustrative_normalized"):raise ValueError("Unknown load policy")
    original=np.asarray(p["force"],float);bound=response_bound(p)
    load_scale=min(1.,.05/max(bound,1e-12)) if policy=="illustrative_normalized" else 1.
    p["force"]=(original*load_scale).tolist()
    physical_bound=bound*load_scale
    display_scale=min(8.,.15/max(physical_bound,1e-12)) if physical_bound>1e-10 else 1.
    audit={"frame":frame,"load_policy":policy,"original_force":original.tolist(),"effective_force":p["force"],"illustrative_load_factor":load_scale,"physical_relative_member_displacement_bound":physical_bound,"display_displacement_factor":display_scale,"scope":"Conservative step-response bound; display-only factor may magnify or reduce visual displacement, never changes solver q. The 15% target and 8x cap are display heuristics, not physical validity thresholds. Linear validity is source-dependent, not certified."}
    return p,audit

def centerline(pa,pb,da,db,segments):
    pa,pb,da,db=map(lambda v:np.asarray(v,float),(pa,pb,da,db))
    unit=(pb-pa)/np.linalg.norm(pb-pa);delta=db-da
    long=unit*float(unit@delta);trans=delta-long
    return np.array([pa+s*(pb-pa)+da+s*long+(3*s*s-2*s*s*s)*trans for s in np.linspace(0,1,segments+1)])

def springline(pa,pb,da,db,segments,turns,coil_radius):
    """Endpoint-anchored helical display primitive. The solver owns displacement.
    Ends taper to exact attachment points, so no detached decorative spring."""
    a=np.asarray(pa,float)+np.asarray(da,float)
    b=np.asarray(pb,float)+np.asarray(db,float)
    d=b-a;length=np.linalg.norm(d)
    if length<=1e-9:raise ValueError("Coincident spring attachments")
    axis=d/length;seed=np.eye(3)[np.argmin(abs(axis))]
    u=np.cross(axis,seed);u/=np.linalg.norm(u);v=np.cross(axis,u)
    z=np.linspace(0,1,segments+1)
    taper=np.minimum(1.,np.minimum(z,1-z)*turns*2)
    theta=2*np.pi*turns*z
    points=a+z[:,None]*d+coil_radius*taper[:,None]*(np.cos(theta)[:,None]*u+np.sin(theta)[:,None]*v)
    points[0]=a;points[-1]=b
    return points

def display_line(kind,pa,pb,da,db,segments,turns=4,coil_radius=.05):
    if kind=="beam":return centerline(pa,pb,da,db,segments)
    if kind=="spring":return springline(pa,pb,da,db,segments,turns,coil_radius)
    if kind=="straight":
        a=np.asarray(pa)+np.asarray(da);b=np.asarray(pb)+np.asarray(db)
        return np.linspace(a,b,segments+1)
    raise ValueError("Unsupported member display kind")
