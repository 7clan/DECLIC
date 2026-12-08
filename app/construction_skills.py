"""General executable linear elastic coordinate skill.
The caller supplies the physical model and scene attachments. No subject types,
fixtures, guessed object geometry, or prescribed motion. Native MuJoCo computes q.
Visible slender members use cubic zero-end-slope transverse interpolation: an
illustration of small-displacement flexure, not a finite-element stress solver.
"""
import math,re,xml.etree.ElementTree as ET
import numpy as np
def vec(v,n=3):
    a=np.asarray(v,dtype=float)
    if a.shape!=(n,) or not np.isfinite(a).all() or np.max(np.abs(a))>1000:raise ValueError("Invalid vector")
    return a
def fmt(v):return " ".join(format(float(z),".14g") for z in v)
def name(v):
    if not isinstance(v,str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,55}",v):raise ValueError("Invalid identifier")
    return v
def qalign(v):
    u=v/np.linalg.norm(v);z=np.array([0.,0.,1.]);dot=float(z@u)
    if dot < -0.999999:return np.array([0.,1.,0.,0.])
    q=np.r_[1+dot,np.cross(z,u)];return q/np.linalg.norm(q)
def compile_skill(p):
    rows=p["coordinates"];n=len(rows)
    if not 1<=n<=12:raise ValueError("Coordinate count")
    ids=[name(r["id"]) for r in rows]
    if len(set(ids))!=n or "ground" in ids:raise ValueError("Duplicate or reserved coordinate")
    mass=vec([r["mass"] for r in rows],n);K=np.asarray(p["stiffness"],float);F=vec(p["force"],n)
    if np.any(mass<=0) or K.shape!=(n,n) or not np.isfinite(K).all() or not np.allclose(K,K.T,atol=1e-10):raise ValueError("Invalid physical matrices")
    eig,V=np.linalg.eigh(K)
    if eig.min()<-1e-9:raise ValueError("Negative elastic stiffness")
    root=ET.Element("mujoco",model="linear_elastic_coordinates");ET.SubElement(root,"compiler",angle="radian");ET.SubElement(root,"option",gravity="0 0 0",timestep=".001",integrator="RK4")
    world=ET.SubElement(root,"worldbody")
    bodies={};origins={};axes={}
    for i,r in enumerate(rows):
        id=ids[i];origin=vec(r["origin"]);axis=vec(r["axis"]);norm=np.linalg.norm(axis)
        if norm<1e-9:raise ValueError("Zero slide axis")
        axis/=norm;origins[id]=origin;axes[id]=axis
        b=ET.SubElement(world,"body",name=id,pos=fmt(origin));bodies[id]=b
        ET.SubElement(b,"joint",name=id+"_q",type="slide",axis=fmt(axis),damping="0",armature="0")
        ET.SubElement(b,"inertial",pos="0 0 0",mass=str(mass[i]),diaginertia="0.01 0.01 0.01")
    # Each fixed tendon is a linear projection of generalized displacements.
    # Sum k_i c_i c_i^T = K, including any coupling to fixed ground.
    tendons=ET.SubElement(root,"tendon")
    for i,k in enumerate(eig):
        if k<=1e-10:continue
        t=ET.SubElement(tendons,"fixed",name="elastic_"+str(i),stiffness=format(k,".15g"),springlength="0",damping="0")
        for j,id in enumerate(ids):
            if abs(V[j,i])>1e-12:ET.SubElement(t,"joint",joint=id+"_q",coef=format(V[j,i],".15g"))
    names=set();labels=[];beams=[]
    def unique(s):
        s=name(s)
        if s in names:raise ValueError("Duplicate visible identity")
        names.add(s);return s
    def label(g,r):
        if r.get("label"):labels.append({"geom":g,"label":str(r["label"])[:44],"explanation":str(r["explanation"])[:240],"source_evidence":str(r["evidence"])[:200],"page":p["source_page"]})
    for r in p["solids"]:
        id=unique(r["id"]);owner=r["owner"];center=vec(r["center"]);size=vec(r["half_size"]);color=vec(r["rgba"],4)
        if owner!="ground" and owner not in bodies:raise ValueError("Unknown solid owner")
        if np.min(size)<=0 or np.min(color)<0 or np.max(color)>1:raise ValueError("Invalid solid")
        # center is in undeformed world coordinates; convert to owning body local.
        b=world if owner=="ground" else bodies[owner]
        local=center-origins[owner] if owner!="ground" else center
        ET.SubElement(b,"geom",name=id,type="box",pos=fmt(local),size=fmt(size),rgba=fmt(color),mass="0",contype="0",conaffinity="0");label(id,r)
    def attachment(r):
        owner=r["owner"];point=vec(r["point"])
        if owner!="ground" and owner not in bodies:raise ValueError("Unknown attachment owner")
        return owner,point
    if len(p["members"])>12:raise ValueError("Member budget")
    for r in p["members"]:
        id=unique(r["id"]);a,pa=attachment(r["start"]);b,pb=attachment(r["end"]);radius=float(r["radius"]);color=vec(r["rgba"],4)
        length=float(np.linalg.norm(pb-pa));segments=int(r["segments"])
        if not 4<=segments<=16 or not .001<=radius<=length/4 or length<.01 or not np.all((color>=0)&(color<=1)):raise ValueError("Invalid member geometry")
        for j in range(segments):
            s0=j/segments;s1=(j+1)/segments;u=pa+(pb-pa)*s0;v=pa+(pb-pa)*s1
            body=ET.SubElement(world,"body",name=id+"_segment_"+str(j),mocap="true",pos=fmt((u+v)/2),quat=fmt(qalign(v-u)))
            g=id+"_g"+str(j)
            ET.SubElement(body,"geom",name=g,type="capsule",size=fmt([radius,length/(2*segments)]),rgba=fmt(color),mass="0",contype="0",conaffinity="0")
            if j==segments//2:label(g,r)
        beams.append((id,a,pa,b,pb,segments))
    if len(names)>35 or len(labels)>15:raise ValueError("Scene budget")
    loads=[{"body":id,"force":(F[i]*axes[id]).tolist()} for i,id in enumerate(ids) if abs(F[i])>0]
    assumptions=p["assumptions"]
    if isinstance(assumptions,str):assumptions=[assumptions]
    if not isinstance(assumptions,list) or not all(isinstance(x,str) for x in assumptions):raise ValueError("assumptions must be text or a list of text")
    plan={"title":p["title"],"mjcf":ET.tostring(root,encoding="unicode"),"duration":p["duration"],"loads":loads,"controls":[],"assumptions":assumptions+["Native fixed tendons reproduce the supplied linear stiffness matrix. Visual member bending uses cubic zero-end-slope transverse displacement interpolation, not finite-element stress or independent flexible-body dynamics."],"source_page":p["source_page"],"camera":p["camera"]}
    def update(model,data):
        import mujoco
        q={id:float(data.qpos[model.jnt_qposadr[mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_JOINT,id+"_q")]]) for id in ids}
        def displacement(owner):return np.zeros(3) if owner=="ground" else q[owner]*axes[owner]
        for id,a,pa,b,pb,segments in beams:
            da=displacement(a);db=displacement(b)
            unit=(pb-pa)/np.linalg.norm(pb-pa)
            delta=db-da;long=unit*float(unit@delta);trans=delta-long
            def point(s):return pa+s*(pb-pa)+da+s*long+(3*s*s-2*s*s*s)*trans
            for j in range(segments):
                u=point(j/segments);v=point((j+1)/segments)
                bi=mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_BODY,id+"_segment_"+str(j));mi=model.body_mocapid[bi]
                data.mocap_pos[mi]=(u+v)/2;data.mocap_quat[mi]=qalign(v-u)
    return plan,update,labels
