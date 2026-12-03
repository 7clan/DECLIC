"""MuJoCo FK + SciPy closure prototype, with explicit typed site constraints.

No raw MJCF, external assets, invented geometry, or generated scripts accepted.
This is a kinematic solver (not forward dynamics), currently scalar hinge/slide.
"""
from dataclasses import dataclass
import math
import xml.etree.ElementTree as ET
import numpy as np
from scipy.optimize import least_squares
import mujoco

@dataclass(frozen=True)
class Body:
    id: str
    parent: str|None
    pos: tuple[float,float,float]
    joint: str|None
    axis: tuple[float,float,float]=(0.,0.,1.)

@dataclass(frozen=True)
class Site:
    id: str
    body: str
    local: tuple[float,float,float]

def vec(v):
    if len(v)!=3 or not all(math.isfinite(x) for x in v):
        raise ValueError("Invalid vector")
    return " ".join(str(float(x)) for x in v)

class KinematicModel:
    def __init__(self,bodies,sites,connections):
        if not 1<=len(bodies)<=64 or not 1<=len(sites)<=128 or not 1<=len(connections)<=128:
            raise ValueError("Invalid topology size")
        self.connections=tuple(connections)
        root=ET.Element("mujoco",model="scientific_kinematics")
        ET.SubElement(root,"compiler",angle="radian")
        ET.SubElement(root,"option",gravity="0 0 0")
        world=ET.SubElement(root,"worldbody")
        nodes={None:world}
        self.joints=[]
        for body in bodies:
            if body.id in nodes or body.parent not in nodes or body.joint not in (None,"hinge","slide"):
                raise ValueError("Body order, identity or joint invalid")
            node=ET.SubElement(nodes[body.parent],"body",name=body.id,pos=vec(body.pos))
            nodes[body.id]=node
            if body.joint:
                # Required inertial placeholder for kinematics only. No dynamics
                # or force predictions are permitted from this model.
                ET.SubElement(node,"inertial",pos="0 0 0",mass="1",diaginertia="1 1 1")
                ET.SubElement(node,"joint",name=body.id,type=body.joint,axis=vec(body.axis))
                self.joints.append(body.id)
        site_ids=set()
        for site in sites:
            if site.id in site_ids or site.body not in nodes or site.body is None:
                raise ValueError("Invalid site")
            site_ids.add(site.id)
            ET.SubElement(nodes[site.body],"site",name=site.id,pos=vec(site.local),size="0.001")
        eq=ET.SubElement(root,"equality")
        for a,b in connections:
            if a==b or a not in site_ids or b not in site_ids:
                raise ValueError("Explicit distinct site pair required")
            ET.SubElement(eq,"connect",site1=a,site2=b)
        self.model=mujoco.MjModel.from_xml_string(ET.tostring(root,encoding="unicode"))
        self.data=mujoco.MjData(self.model)

    def pose(self,q):
        self.data.qpos[:]=q
        mujoco.mj_kinematics(self.model,self.data)
        return np.concatenate([self.data.site(a).xpos-self.data.site(b).xpos
                               for a,b in self.connections])

    def solve(self,driven,initial=None,tolerance=1e-8):
        if not 0<tolerance<1 or not set(driven)<=set(self.joints):
            raise ValueError("Invalid driven joints or tolerance")
        q=np.array(self.model.qpos0 if initial is None else initial,dtype=float,copy=True)
        if q.shape!=(self.model.nq,) or not np.all(np.isfinite(q)):
            raise ValueError("Invalid initial configuration")
        indices={j:int(self.model.joint(j).qposadr[0]) for j in self.joints}
        for j,v in driven.items():
            if not math.isfinite(v):
                raise ValueError("Invalid driven coordinate")
            q[indices[j]]=v
        free=[i for j,i in indices.items() if j not in driven]
        def residual(x):
            q[free]=x
            return self.pose(q)
        if free:
            r=least_squares(residual,q[free],max_nfev=400,gtol=1e-12,ftol=1e-12,xtol=1e-12)
            residual(r.x)
            converged=bool(r.success)
            rank=int(np.linalg.matrix_rank(r.jac))
        else:
            converged=True;rank=0
        gaps=np.linalg.norm(self.pose(q).reshape(-1,3),axis=1)
        maximum=float(max(gaps))
        return {"backend":"mujoco+scipy","qpos":q.tolist(),
                "site_gaps_m":[float(g) for g in gaps],"max_gap_m":maximum,
                "tolerance_m":tolerance,"converged":converged,
                "locally_identified":rank==len(free),
                "accepted":converged and maximum<=tolerance and rank==len(free),
                "body_poses":{j:{"position_m":self.data.body(j).xpos.tolist(),
                                 "quaternion_wxyz":self.data.body(j).xquat.tolist()}
                              for j in self.joints},
                "scientific_verification":"not_performed"}
