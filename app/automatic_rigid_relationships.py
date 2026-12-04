"""Source/geometry-grounded relationship extraction; no subject-specific routing.

This initial experiment supports bounded rigid kinematics. AI supplies typed
relationships and illustrative driver keyframes, not executable motion.
Numeric satisfaction is not evidence that source semantics were extracted
correctly. No automatic resizing, dropping components or invented constraints.
"""
import hashlib,json,math
from typing import Literal,Annotated
import numpy as np
from scipy.spatial.transform import Rotation
from pydantic import BaseModel,ConfigDict,Field,model_validator
from .declarative_rigid import solve_rigid_sequence,local_pose_tracks,pose
from .rigid_assembly_validation import connection_errors,validate_spans
from .structural_scene3d import assemble_payload

class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
Vec=tuple[float,float,float]
class Evidence(Strict):
    page:int=Field(ge=1)
    basis:str=Field(min_length=3,max_length=500)
class Named(Strict):
    kind:Literal["named_anchor"]
    body:str
    anchor_id:str
class SpanEnd(Strict):
    kind:Literal["measured_span_end"]
    body:str
    span_index:int=Field(ge=0,le=127)
    end:Literal["a","b"]
Endpoint=Annotated[Named|SpanEnd,Field(discriminator="kind")]
class Key(Strict):
    p:float=Field(ge=0,le=1)
    radians:float=Field(ge=-30,le=30)
class Joint(Strict):
    id:str=Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,47}$")
    kind:Literal["hinge","weld"]
    a:Endpoint
    b:Endpoint
    axis_a:Vec|None=None
    axis_b:Vec|None=None
    driver:list[Key]=Field(default_factory=list,max_length=24)
    evidence:Evidence
    @model_validator(mode="after")
    def validate_joint(self):
        if self.a.body==self.b.body:raise ValueError("Joint requires distinct bodies")
        if self.kind=="hinge":
            if self.axis_a is None or self.axis_b is None:raise ValueError("Hinge axes required in each body-local frame")
        elif self.axis_a is not None or self.axis_b is not None or self.driver:raise ValueError("Weld does not accept hinge axes or drivers")
        if self.driver and (self.driver[0].p!=0 or self.driver[-1].p!=1 or any(a.p>=b.p for a,b in zip(self.driver,self.driver[1:]))):raise ValueError("Driver keys must strictly increase from 0 to 1")
        return self
class Span(Strict):
    a:SpanEnd
    b:SpanEnd
    source_length:float=Field(gt=0,le=1e5)
    source_unit:str=Field(min_length=1,max_length=20)
    scene_units_per_source_unit:float=Field(gt=0,le=1e5)
    evidence:Evidence
class Plan(Strict):
    mode:Literal["rigid_kinematics","unsupported"]
    reason:str=Field(min_length=3,max_length=800)
    fixed_bodies:list[str]=Field(default_factory=list,max_length=16)
    joints:list[Joint]=Field(default_factory=list,max_length=40)
    source_spans:list[Span]=Field(default_factory=list,max_length=24)
    limitations:list[str]=Field(default_factory=list,max_length=12)
    @model_validator(mode="after")
    def validate_plan(self):
        if self.mode=="unsupported":
            if self.fixed_bodies or self.joints or self.source_spans:raise ValueError("Unsupported plan must not fabricate rigid constraints")
        elif not self.fixed_bodies or not self.joints or not any(j.driver for j in self.joints):raise ValueError("Grounded bodies, joints and changing driver required")
        if len(set(self.fixed_bodies))!=len(self.fixed_bodies) or len({j.id for j in self.joints})!=len(self.joints):raise ValueError("Duplicate IDs")
        if self.mode=="rigid_kinematics" and not any(max(k.radians for k in j.driver)-min(k.radians for k in j.driver)>1e-5 for j in self.joints if j.driver):raise ValueError("No changing input")
        return self

def unit(v):
    a=np.asarray(v,float);n=np.linalg.norm(a)
    if a.shape!=(3,) or not np.isfinite(a).all() or n<1e-10:raise ValueError("Invalid axis")
    return a/n
def compile_relationships(blueprint,graph,measured,plan,sources):
    if plan.mode!="rigid_kinematics":raise ValueError("Unsupported model cannot be solved")
    if measured.get("status")!="measured":raise ValueError("Trusted geometry measurements required")
    original=assemble_payload(blueprint,graph)
    prefix="return api.assembleGraph("
    data=json.loads(original["world_code"][len(prefix):-2])
    parts={p["id"]:p for p in data["parts"]}
    if len(parts)>16:raise ValueError("Experimental rigid body limit: 16")
    rest={}
    for row in measured["rest_frames"]:
        m=np.asarray(row["matrix_world"]).reshape(4,4,order="F")
        if not np.isfinite(m).all() or np.max(abs(m[:3,:3].T@m[:3,:3]-np.eye(3)))>1e-7:raise ValueError("Non-rigid rest transform")
        rest[row["id"]]={"position":m[:3,3].tolist(),"quaternion":Rotation.from_matrix(m[:3,:3]).as_quat().tolist()}
    if set(rest)!=set(parts):raise ValueError("Rest inventory mismatch")
    anchors={a["id"]:a for a in measured["anchors"]}
    receipts=measured.get("measured_spans") or []
    pages={s["page"]+1 for s in sources if type(s.get("page")) is int}
    endpoint_audit=[]
    def evidence(e):
        if e.page not in pages:raise ValueError("Evidence page outside retrieved source")
    def end(e):
        if e.body not in parts:raise ValueError("Unknown endpoint owner "+e.body)
        if isinstance(e,SpanEnd):
            if e.span_index>=len(receipts) or receipts[e.span_index]["id"]!=e.body:raise ValueError("Measured span index/owner mismatch")
            p=receipts[e.span_index][e.end]
            status="measured_mesh_endpoint"
        else:
            a=anchors.get(e.anchor_id)
            if not a or a["component_id"]!=e.body:raise ValueError("Named anchor ownership mismatch")
            if a.get("within_local_aabb") is not True:raise ValueError("Named anchor outside measured bounds or unmeasured")
            p=a["local_point"];status="declared_anchor_inside_bounds_not_surface_verified"
        endpoint_audit.append({"reference":e.model_dump(mode="json"),"local_point":p,"status":status})
        return p
    fixed=set(plan.fixed_bodies)
    if not fixed<=set(parts):raise ValueError("Unknown fixed body")
    # Do not silently ignore helpers, bodies, or disconnected subassemblies.
    edges={k:set() for k in parts}
    common=[{"id":"ground:"+k,"kind":"fixed","body":k,"pose":rest[k]} for k in sorted(fixed)]
    drivers=[];joints=[]
    for j in plan.joints:
        evidence(j.evidence)
        a,b=j.a.body,j.b.body
        pa,pb=end(j.a),end(j.b)
        edges[a].add(b);edges[b].add(a)
        joint={"id":j.id+":position","kind":"coincident","a":a,"b":b,"local_a":pa,"local_b":pb}
        joints.append(joint);common.append(joint)
        _,qa=pose(rest[a]);_,qb=pose(rest[b]);relative=qa.inv()*qb
        if j.kind=="weld":
            common.append({"id":j.id+":orientation","kind":"relative_rotation","a":a,"b":b,"quaternion":relative.as_quat().tolist()})
        else:
            ua,ub=unit(j.axis_a),unit(j.axis_b)
            common.append({"id":j.id+":axis","kind":"axis_alignment","a":a,"b":b,"axis_a":ua.tolist(),"axis_b":ub.tolist()})
            if j.driver:
                # Preserve rest-relative twist; align the two declared local axes
                # by minimal rotation, then apply explicit relative angular keys.
                correction,_=Rotation.align_vectors(ua.reshape(1,3),relative.apply(ub).reshape(1,3))
                drivers.append((j,ua,correction*relative))
    reachable=set(fixed)
    while True:
        next_set=reachable|{b for a in reachable for b in edges[a]}
        if next_set==reachable:break
        reachable=next_set
    if reachable!=set(parts):raise ValueError("Disconnected bodies: "+str(sorted(set(parts)-reachable)))
    span_audit=[]
    scales={}
    for i,s in enumerate(plan.source_spans):
        evidence(s.evidence)
        if s.a.body!=s.b.body or s.a.span_index!=s.b.span_index or s.a.end==s.b.end:raise ValueError("Source span must refer to two ends of one measured mesh")
        if s.source_unit in scales and not math.isclose(scales[s.source_unit],s.scene_units_per_source_unit,rel_tol=1e-8):raise ValueError("Inconsistent same-unit scene scale")
        scales[s.source_unit]=s.scene_units_per_source_unit
        k=s.a.body+":"+str(s.a.span_index)
        audit=validate_spans({k:[end(s.a),end(s.b)]},{k:s.source_length*s.scene_units_per_source_unit})
        span_audit.extend(audit["spans"])
    if any(not x["matches"] for x in span_audit):raise ValueError("Source dimension mismatch: "+json.dumps(span_audit))
    frames=[]
    for i in range(81):
        r=list(common)
        for j,axis,zero in drivers:
            angle=float(np.interp(i/80,[k.p for k in j.driver],[k.radians for k in j.driver]))
            q=Rotation.from_rotvec(axis*angle)*zero
            r.append({"id":j.id+":driver","kind":"relative_rotation","a":j.a.body,"b":j.b.body,"quaternion":q.as_quat().tolist()})
        frames.append(r)
    solved=solve_rigid_sequence(rest,frames)
    if len(solved)!=81 or not all(r["satisfied"] for r in solved):raise ValueError("Infeasible rigid relationships at phase "+str(len(solved)-1))
    if any(r["locally_underdetermined"] for r in solved):raise ValueError("Underdetermined rigid pose; missing orientation/driver relations")
    tracks=local_pose_tracks(data["parts"],solved,rest)
    if not tracks:raise ValueError("No changed transforms")
    data["motion_code"]="";data["motion_mode"]="declarative_rigid_pose_tracks"
    data["declarative_pose_tracks"]={k:[[round(v,8) for v in row] for row in track] for k,track in tracks.items()}
    code=prefix+json.dumps(data,separators=(",",":"),ensure_ascii=False,allow_nan=False)+");"
    if len(code)>24000:raise ValueError("Solved tracks exceed existing scene limit")
    original["world_code"]=code
    audit={"plan":plan.model_dump(mode="json"),"geometry_preserved":True,"phase_count":81,"joint_max_separations":{j["id"]:max(connection_errors(r["poses"],[j])[j["id"]] for r in solved) for j in joints},"connections":joints,"endpoint_audit":endpoint_audit,"source_span_validation":span_audit,"source_span_validation_complete":False,"source_evidence_semantics_verified":False,"max_normalized_solver_residual":max(r["maximum_normalized_residual"] for r in solved),"all_poses_determined":True,"track_ids":list(tracks),"solved_poses":[r["poses"] for r in solved],"scientific_certification":False,"continuous_interpolation_certified":False}
    return original,audit
