"""Data-only scientific scene IR. AI may supply JSON; no AI executable code.
Reuse the existing typed renderer and canonical anchors. Geometry and motion
are deterministic. Qualitative phase curves are not numerical physics proof.
"""
from typing import Literal,Annotated
from pydantic import BaseModel,ConfigDict,Field
import json,math
from .structural_scene3d import Blueprint,Graph,Shape
from .physical_behavior import PhysicalBehaviorModel,PhaseHingeParams,PhaseTranslationParams,PhaseScaleParams,PhaseTransportParams,BridgeParams,SpatialExpressionParams
from .library_structural import compile_lesson

class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
Vec=tuple[float,float,float]
Id=Annotated[str,Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,47}$")]
class PathShape(Strict):
    points:list[Vec]=Field(min_length=2,max_length=32)
    radius:float=Field(gt=0,le=10)
    color:str=Field(pattern=r"^#[0-9a-fA-F]{6}$")
class RevolvedProfile(Strict):
    kind:Literal["revolve"]
    points:list[tuple[float,float]]=Field(min_length=2,max_length=64)
    color:str=Field(pattern=r"^#[0-9a-fA-F]{6}$")
class ExtrudedProfile(Strict):
    kind:Literal["extrude"]
    points:list[tuple[float,float]]=Field(min_length=3,max_length=64)
    depth:float=Field(gt=0,le=20)
    holes:list[list[tuple[float,float]]]=Field(default_factory=list,max_length=4)
    color:str=Field(pattern=r"^#[0-9a-fA-F]{6}$")
Profile=Annotated[RevolvedProfile|ExtrudedProfile,Field(discriminator="kind")]
class Anchor(Strict):
    id:Id
    local_point:Vec
class Body(Strict):
    id:Id
    name:str=Field(min_length=1,max_length=100)
    function:str=Field(min_length=1,max_length=400)
    parent:Id|None
    offset:Vec
    rotation:Vec=(0,0,0)
    connects_to:list[Id]=Field(default_factory=list,max_length=24)
    page:int=Field(ge=1)
    evidence:str=Field(min_length=1,max_length=600)
    shapes:list[Shape]=Field(default_factory=list,max_length=8)
    paths:list[PathShape]=Field(default_factory=list,max_length=2)
    profiles:list[Profile]=Field(default_factory=list,max_length=4)
    anchors:list[Anchor]=Field(default_factory=list,max_length=12)
    expose:bool=False
    frame_only:bool=False
class Hinge(Strict):
    kind:Literal["hinge"]
    target:Id
    params:PhaseHingeParams
class Translate(Strict):
    kind:Literal["translate"]
    target:Id
    params:PhaseTranslationParams
class Scale(Strict):
    kind:Literal["scale"]
    target:Id
    params:PhaseScaleParams
class Transport(Strict):
    kind:Literal["transport"]
    target:Id
    params:PhaseTransportParams
class Bridge(Strict):
    kind:Literal["bridge"]
    target:Id
    params:BridgeParams
class Deformation(Strict):
    kind:Literal["deform"]
    target:Id
    params:SpatialExpressionParams
class MarkerTransport(Strict):
    kind:Literal["marker_transport"]
    target:Id
    params:PhaseTransportParams
    radius:float=Field(gt=0,le=2)
    color:str=Field(default="#d9a52c",pattern=r"^#[0-9a-fA-F]{6}$")
Action=Annotated[Hinge|Translate|Scale|Transport|MarkerTransport|Bridge|Deformation,Field(discriminator="kind")]
class SceneIntent(Strict):
    title:str=Field(min_length=1,max_length=150)
    explanation:str=Field(min_length=1,max_length=1000)
    assumptions:list[str]=Field(min_length=1,max_length=12)
    bodies:list[Body]=Field(min_length=1,max_length=20)
    actions:list[Action]=Field(min_length=1,max_length=20)

def compile_intent(raw,allowed_pages):
    intent=SceneIntent.model_validate(raw)
    ids={b.id for b in intent.bodies}
    if len(ids)!=len(intent.bodies):raise ValueError("duplicate body")
    parts=[];components=[];anchor_owners={}
    for b in intent.bodies:
        if b.page not in allowed_pages:raise ValueError("body cites unsupplied page")
        if b.frame_only and (b.shapes or b.paths or b.profiles or b.expose):raise ValueError("Coordinate frame cannot contain physical geometry")
        if not b.frame_only and not (b.shapes or b.paths or b.profiles):raise ValueError("physical body needs geometry")
        if any(abs(x)>100 for x in (*b.offset,*b.rotation)):raise ValueError("body transform exceeds bounds")
        modules=[]
        for p in b.paths:
            if any(abs(x)>100 for point in p.points for x in point) or any(math.dist(a,c)<1e-8 for a,c in zip(p.points,p.points[1:])):raise ValueError("invalid path")
            modules.append("group.add(api.sweep("+json.dumps(p.points)+".map(v=>new THREE.Vector3(...v)),"+json.dumps(p.radius)+","+json.dumps(p.color)+"));")
        for profile in b.profiles:
            if any(abs(x)>100 for point in profile.points for x in point):raise ValueError("Profile coordinate exceeds bounds")
            if isinstance(profile,RevolvedProfile):
                if any(r<0 for r,_ in profile.points) or not any(r>0 for r,_ in profile.points) or len(set(profile.points))<2:raise ValueError("Invalid radial profile")
                modules.append("group.add(api.revolve("+json.dumps(profile.points)+","+json.dumps(profile.color)+"));")
            else:
                rings=[profile.points,*profile.holes]
                for ring in rings:
                    if not 3<=len(ring)<=64 or any(abs(x)>100 for point in ring for x in point):raise ValueError("Invalid polygon ring")
                    area=abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(ring,ring[1:]+ring[:1])))/2
                    if area<1e-8:raise ValueError("Degenerate polygon profile")
                modules.append("group.add(api.extrude("+json.dumps(profile.points)+","+json.dumps(profile.depth)+","+json.dumps(profile.color)+","+json.dumps({"holes":profile.holes})+"));")
        anchors=[]
        for a in b.anchors:
            if a.id in anchor_owners:raise ValueError("duplicate anchor")
            anchor_owners[a.id]=b.id
            anchors.append({"id":a.id,"local_point":a.local_point,"functional_role":"declared waypoint or interface","justification":b.evidence})
        if not b.frame_only:components.append({"id":b.id,"name":b.name,"function":b.function,"system_id":"assembly","connects_to":b.connects_to,"source_basis":"Page "+str(b.page)+": "+b.evidence,"geometry_intent":"curved_profile" if b.paths or b.profiles else "multi_part" if len(b.shapes)>1 else "simple_primitive"})
        parts.append({"id":b.id,"helper":b.frame_only,"parent_id":b.parent,"local_offset":b.offset,"rotation":b.rotation,"shapes":[s.model_dump(mode="json") for s in b.shapes],"module_code":"".join(modules),"label":"" if b.frame_only else b.name,"named_anchors":anchors,"expose":b.expose})
    constraints=[];writers=set();identifier_receipts=[]
    # Reserve every declared body and requested action ID before allocating
    # synthetic marker identifiers. A marker action creates its own entity;
    # it must never move, overwrite or rename existing geometry.
    reserved=ids|{a.target for a in intent.actions}
    for i,a in enumerate(intent.actions):
        if isinstance(a,MarkerTransport):
            requested=a.target
            if requested in ids:
                suffix=1
                while True:
                    candidate=f"material_tracer_{suffix}"
                    if candidate not in reserved:break
                    suffix+=1
                reserved.add(candidate)
                a=a.model_copy(update={"target":candidate})
                identifier_receipts.append({"requested":requested,"allocated":candidate,"action_index":i,"reason":"compiler_created_marker_collision"})
            ids.add(a.target)
            components.append({"id":a.target,"name":"Illustrative material tracer","function":"Schematic material transport, not measured flow","system_id":"assembly","connects_to":[],"source_basis":"Illustrative annotation along source-declared waypoints","geometry_intent":"simple_primitive"})
            parts.append({"id":a.target,"parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"sphere","radius":a.radius,"color":a.color}],"label":"Illustrative tracer"})
        elif a.target not in ids:raise ValueError("unknown motion target")
        if getattr(a.params,"state_var_id",None) is not None:raise ValueError("use shared normalized phase, not unbound state IDs")
        # Single writer for each body: conservative first version. Hinge and
        # scale both may write position, so don't independently combine them.
        if a.target in writers:raise ValueError("multiple actions own same body")
        writers.add(a.target)
        if isinstance(a,(Transport,MarkerTransport)):
            for k in a.params.waypoint_anchor_ids:
                if k not in anchor_owners or anchor_owners[k]==a.target:raise ValueError("missing or self-owned transport waypoint")
        if isinstance(a,Bridge):
            if a.params.stretch_mode!="rigid":raise ValueError("Elastic bridge requires a separate axial-deformation contract")
            for k in (a.params.anchor_a_id,a.params.anchor_b_id):
                if k not in anchor_owners or anchor_owners[k]==a.target:raise ValueError("Bridge requires external canonical anchors")
        elif isinstance(a,Deformation):
            if a.params.inputs!=["lesson_phase"]:raise ValueError("Deformation requires lesson_phase")
        else:
            keys=a.params.keyframes
            if all(k.value==keys[0].value for k in keys):raise ValueError("constant action")
        constraints.append({"id":"action"+str(i),"type":{"hinge":"phase_hinge","translate":"phase_translation","scale":"phase_scale","transport":"phase_transport","marker_transport":"phase_transport","bridge":"two_anchor_connection","deform":"spatial_expression"}[a.kind],"target_component_id":a.target,"params":a.params.model_dump(mode="json")})
    plan=Blueprint.model_validate({"systems":[{"id":"assembly","name":intent.title,"function":intent.explanation,"parent_system_id":None}],"components":components,"missing_if_omitted_critique":["All source-declared bodies are represented"],"assumptions":intent.assumptions})
    graph=Graph.model_validate({"parts":parts,"motion_code":"","steps":[{"title":intent.title,"narration":intent.explanation}]})
    behavior=PhysicalBehaviorModel.model_validate({"state_variables":[{"id":"lesson_phase","unit":"1","domain":[0,1],"rate_per_second":1,"cyclic":False}],"constraints":constraints,"events":[],"telemetry_targets":[]})
    lesson,audit=compile_lesson(plan,graph,behavior,{"tracks":{},"receipts":[]},[])
    assert not graph.motion_code
    data=json.loads(lesson["world_code"][len("return api.assembleGraph("):-2])
    assert not data["motion_code"] and data["behavior"] is not None
    return {"intent":intent.model_dump(mode="json"),"lesson":lesson,"blueprint":plan.model_dump(mode="json"),"graph":graph.model_dump(mode="json"),"behavior":behavior.model_dump(mode="json"),"binding_audit":audit,"identifier_receipts":identifier_receipts,"ai_executable_code":False,"scientific_certification":False}


# The advertised tools must match the executable discriminated union. This is
# tested so a newly implemented operation cannot remain invisible to the planner.
MOTION_GUIDANCE={
    "hinge":"Rotate a rigid body about a source-supported local joint pivot and axis; radians.",
    "translate":"Parent-local translation offsets from the rest pose; use for rigid sliding, not bending.",
    "scale":"Positive scale factors about an explicit local pivot; use only for source-supported illustrative scaling, not arbitrary bending.",
    "marker_transport":"Create a new illustrative marker along canonical named anchors on existing physical parts. Never move a physical passage as material.",
    "bridge":"Keep a rigid link between two externally owned canonical anchors; supply local endpoints. Valid only when their separation remains compatible with the rigid length. Not a general loop solver.",
    "deform":"Continuous vertex displacement in mesh-local coordinates via a safe mathematical expression using lesson_phase and x,y,z, a displacement axis, and explicit maximum displacement. Use when the source requires changing shape; not a structural solver or automatically verified physics.",
    "transport":"Move only an independently declared material marker along named anchors; prefer marker_transport.",
}
def motion_capability_menu():
    mapping=SceneIntent.model_json_schema()["properties"]["actions"]["items"]["discriminator"]["mapping"]
    if set(mapping)!=set(MOTION_GUIDANCE):raise ValueError("Motion capability guidance and compiler schema disagree")
    return "\n".join(kind+": "+MOTION_GUIDANCE[kind] for kind in sorted(mapping))
