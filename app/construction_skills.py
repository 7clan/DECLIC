"""General executable linear elastic coordinate skill.
The caller supplies the physical model and scene attachments. No subject types,
fixtures, guessed object geometry, or prescribed motion. Native MuJoCo computes q.
Visible slender members use cubic zero-end-slope transverse interpolation: an
illustration of small-displacement flexure, not a finite-element stress solver.
"""
import math,re,xml.etree.ElementTree as ET
import numpy as np
from app.native_presentation import presentation_policy,display_line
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
    p,presentation=presentation_policy(p)
    rows=p["coordinates"];n=len(rows)
    if not 1<=n<=12:raise ValueError("Coordinate count")
    ids=[name(r["id"]) for r in rows]
    if len(set(ids))!=n or "ground" in ids:raise ValueError("Duplicate or reserved coordinate")
    mass=vec([r["mass"] for r in rows],n);K=np.asarray(p["stiffness"],float);F=vec(p["force"],n)
    if np.any(mass<=0) or K.shape!=(n,n) or not np.isfinite(K).all() or not np.allclose(K,K.T,atol=1e-10):raise ValueError("Invalid physical matrices")
    eig,V=np.linalg.eigh(K)
    if eig.min()<-1e-9:raise ValueError("Negative elastic stiffness")
    root=ET.Element("mujoco",model="linear_elastic_coordinates");ET.SubElement(root,"compiler",angle="radian");ET.SubElement(root,"option",gravity="0 0 0",timestep=".001",integrator="RK4")
    visual=ET.SubElement(root,"visual");ET.SubElement(visual,"headlight",ambient=".45 .45 .45",diffuse=".8 .8 .8",specular=".15 .15 .15")
    world=ET.SubElement(root,"worldbody")
    ET.SubElement(world,"light",name="fill",pos="3 -4 6",dir="-3 4 -6",directional="true",diffuse=".55 .55 .55",ambient=".15 .15 .15",castshadow="false")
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
    names=set();labels=[];beams=[];proxies=[];arrows=[];fixed=[]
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
        if owner=="ground":b=world;local=center
        else:
            proxy=id+"_display";b=ET.SubElement(world,"body",name=proxy,mocap="true",pos=fmt(center));local=np.zeros(3);proxies.append((proxy,owner,center,size))
        ET.SubElement(b,"geom",name=id,type="box",pos=fmt(local),size=fmt(size),rgba=fmt(color),mass="0",contype="0",conaffinity="0");label(id,r)
        if owner!="ground" and p.get("undeformed_outline",False):
            # Static wire outline at the physical rest pose; no added mass or constraints.
            for axis in range(3):
                others=[i for i in range(3) if i!=axis]
                for j,(sign1,sign2) in enumerate(((-1,-1),(-1,1),(1,-1),(1,1))):
                    u=center.copy();v=center.copy();u[axis]-=size[axis];v[axis]+=size[axis]
                    for pt in (u,v):pt[others[0]]+=sign1*size[others[0]];pt[others[1]]+=sign2*size[others[1]]
                    ET.SubElement(world,"geom",name=id+"_rest_"+str(axis)+"_"+str(j),type="capsule",fromto=fmt(np.r_[u,v]),size=fmt([max(.001,min(size)*.045)]),rgba=".28 .32 .4 .28",mass="0",contype="0",conaffinity="0")
    def attachment(r):
        owner=r["owner"];point=vec(r["point"])
        if owner!="ground" and owner not in bodies:raise ValueError("Unknown attachment owner")
        return owner,point
    if len(p["members"])>12:raise ValueError("Member budget")
    for r in p["members"]:
        id=unique(r["id"]);a,pa=attachment(r["start"]);b,pb=attachment(r["end"]);radius=float(r["radius"]);color=vec(r["rgba"],4)
        length=float(np.linalg.norm(pb-pa));segments=int(r["segments"])
        kind=r.get("kind","beam");turns=int(r.get("turns",4));coil_radius=float(r.get("coil_radius",length*.08))
        if kind not in ("beam","spring","straight") or not 4<=segments<=(48 if kind=="spring" else 16) or not .001<=radius<=length/4 or length<.01 or not np.all((color>=0)&(color<=1)):raise ValueError(f"Member {id}: invalid geometry; kind={kind}, segments={segments}, radius={radius}, length={length}; allowed segments 4–16 (48 for springs), radius positive and <= length/4, length >= .01, rgba within [0,1]")
        if kind=="spring" and not (2<=turns<=8 and segments>=turns*6 and radius<coil_radius<length*.3):raise ValueError("Spring display needs 6+ segments per turn and valid coil radius")
        points=display_line(kind,pa,pb,np.zeros(3),np.zeros(3),segments,turns,coil_radius)
        for j in range(segments):
            u,v=points[j:j+2]
            body=ET.SubElement(world,"body",name=id+"_segment_"+str(j),mocap="true",pos=fmt((u+v)/2),quat=fmt(qalign(v-u)))
            g=id+"_g"+str(j)
            ET.SubElement(body,"geom",name=g,type="capsule",size=fmt([radius,float(np.linalg.norm(v-u))/2]),rgba=fmt(color),mass="0",contype="0",conaffinity="0")
            if j==segments//2:label(g,r)
        beams.append((id,a,pa,b,pb,segments,kind,turns,coil_radius))
        for owner,point in ((a,pa),(b,pb)):
            if owner=="ground" and not any(np.linalg.norm(point-q)<1e-8 for q in fixed):fixed.append(point)
    if len(names)>35 or len(labels)>15 or sum(b[5] for b in beams)>130:raise ValueError("Scene budget: at most 130 moving member segments")
    # Visual-only fixed-anchor markers and directional force glyphs, derived from actual input.
    extent=max(.05,float(np.linalg.norm(np.ptp(np.array([r["center"] for r in p["solids"]]+[r["origin"] for r in rows]),axis=0))))
    for j,point in enumerate(fixed):
        ET.SubElement(world,"geom",name="support_marker_"+str(j),type="sphere",pos=fmt(point),size=fmt([extent*.018]),rgba=".15 .38 .65 1",mass="0",contype="0",conaffinity="0")
    for i,id in enumerate(ids):
        if abs(F[i])<1e-12:continue
        u=axes[id]*np.sign(F[i]);c=origins[id];owned=[(center,size) for _,owner,center,size in proxies if owner==id]
        if owned:c=max(owned,key=lambda z:float(u@z[0]))[0];offset=max(float(abs(u)@sz) for _,sz in owned)
        else:offset=extent*.03
        start=c+u*(offset+extent*.035);end=start+u*extent*.25
        side=np.cross(u,np.array([0.,0.,1.]) if abs(u[2])<.9 else np.array([0.,1.,0.]));side/=np.linalg.norm(side)
        for j,(aa,bb) in enumerate(((start,end),(end,end-u*extent*.07+side*extent*.045),(end,end-u*extent*.07-side*extent*.045))):
            bname="force_"+str(i)+"_"+str(j);gname=bname+"_g"
            body=ET.SubElement(world,"body",name=bname,mocap="true",pos=fmt((aa+bb)/2),quat=fmt(qalign(bb-aa)))
            ET.SubElement(body,"geom",name=gname,type="capsule",size=fmt([extent*.009,np.linalg.norm(bb-aa)/2]),rgba=".9 .18 .12 1",mass="0",contype="0",conaffinity="0")
            arrows.append((bname,id,(aa+bb)/2))
            if j==0:labels.append({"geom":gname,"label":"Applied force","explanation":"Direction of the actual constant body load; arrow length is schematic.","source_evidence":"Declared load on "+id,"page":p["source_page"]})
    loads=[{"body":id,"force":(F[i]*axes[id]).tolist()} for i,id in enumerate(ids) if abs(F[i])>0]
    assumptions=p["assumptions"]
    if isinstance(assumptions,str):assumptions=[assumptions]
    if not isinstance(assumptions,list) or not all(isinstance(x,str) for x in assumptions):raise ValueError("assumptions must be text or a list of text")
    plan={"title":p["title"],"mjcf":ET.tostring(root,encoding="unicode"),"duration":p["duration"],"loads":loads,"controls":[],"assumptions":assumptions+["Presentation: "+str(presentation),"Native fixed tendons reproduce the supplied linear stiffness matrix. Visible beam, spring and straight-member paths are endpoint-driven illustrations, not independent flexible-body dynamics or stress solutions."],"source_page":p["source_page"],"camera":p["camera"]}
    def update(model,data):
        import mujoco
        q={id:float(data.qpos[model.jnt_qposadr[mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_JOINT,id+"_q")]]) for id in ids}
        def displacement(owner):return np.zeros(3) if owner=="ground" else q[owner]*axes[owner]*presentation["display_displacement_factor"]
        def mocap(name):return model.body_mocapid[mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_BODY,name)]
        for proxy,owner,center,_ in proxies:data.mocap_pos[mocap(proxy)]=center+displacement(owner)
        for proxy,owner,center in arrows:data.mocap_pos[mocap(proxy)]=center+displacement(owner)
        for id,a,pa,b,pb,segments,kind,turns,coil_radius in beams:
            da=displacement(a);db=displacement(b)
            points=display_line(kind,pa,pb,da,db,segments,turns,coil_radius)
            for j in range(segments):
                u=points[j];v=points[j+1]
                bi=mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_BODY,id+"_segment_"+str(j));mi=model.body_mocapid[bi]
                data.mocap_pos[mi]=(u+v)/2;data.mocap_quat[mi]=qalign(v-u)
                gi=mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_GEOM,id+"_g"+str(j));model.geom_size[gi,1]=float(np.linalg.norm(v-u))/2
    update.presentation=presentation
    update.effective_parameters=p
    return plan,update,labels
