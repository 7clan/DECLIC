"""Data-only motion for locked AI-authored geometry.

Reuse the tested phase operators and renderer. Geometry modules remain AI
authored, but this stage cannot alter them or supply executable motion code.
Normalized phase describes a qualitative illustration, not measured dynamics.
"""
import hashlib,json
from typing import Annotated,Literal
from pydantic import BaseModel,ConfigDict,Field
from .physical_behavior import PhysicalBehaviorModel,PhaseHingeParams,PhaseTranslationParams,PhaseScaleParams,PhaseTransportParams
from .structural_scene3d import assemble_payload,Blueprint,Graph
from .library_structural import compile_lesson
class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
class Hinge(Strict):
    kind:Literal["hinge"]
    target:str
    params:PhaseHingeParams
class Translate(Strict):
    kind:Literal["translate"]
    target:str
    params:PhaseTranslationParams
class Scale(Strict):
    kind:Literal["scale"]
    target:str
    params:PhaseScaleParams
class Transport(Strict):
    kind:Literal["transport"]
    target:str
    params:PhaseTransportParams
class MarkerTransport(Strict):
    kind:Literal["marker_transport"]
    target:str=Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,39}$")
    params:PhaseTransportParams
    radius:float=Field(gt=0,le=2)
    color:str=Field(default="#d9a52c",pattern=r"^#[0-9a-fA-F]{6}$")
Action=Annotated[Hinge|Translate|Scale|MarkerTransport,Field(discriminator="kind")]
class MotionIntent(Strict):
    actions:list[Action]=Field(min_length=1,max_length=20)
    assumptions:list[str]=Field(default_factory=list,max_length=12)

def compile_code_motion(plan,graph,raw):
    intent=MotionIntent.model_validate(raw)
    parts={p.id:p for p in graph.parts}
    anchors={a.id:p.id for p in graph.parts for a in p.named_anchors}
    constraints=[];writers=set();markers=[]
    original_plan=plan;original_graph=graph
    plan_data=plan.model_dump(mode='json');graph_data=graph.model_dump(mode='json')
    for i,a in enumerate(intent.actions):
        if isinstance(a,MarkerTransport):
            if a.target in parts or a.target in writers:raise ValueError("Tracer ID must be new and unique")
            for k in a.params.waypoint_anchor_ids:
                if k not in anchors:raise ValueError("Unknown existing waypoint "+k)
            owners=list(dict.fromkeys(anchors[k] for k in a.params.waypoint_anchor_ids))
            plan_data["components"].append({"id":a.target,"name":"Illustrative material tracer","function":"Schematic marker along declared waypoint path, not a physical structure or quantitative flow simulation","system_id":plan_data["systems"][0]["id"],"connects_to":[],"source_basis":"Illustrative motion annotation, using source-derived named waypoints","geometry_intent":"simple_primitive"})
            graph_data["parts"].append({"id":a.target,"parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"sphere","radius":a.radius,"color":a.color}],"label":"Illustrative tracer"})
            markers.append({"id":a.target,"waypoint_owners":owners})
        elif a.target not in parts:raise ValueError("Unknown existing motion target "+a.target)
        if a.target in writers:raise ValueError("One action per body; combine phase keys instead of competing transform writers")
        writers.add(a.target)
        if a.params.state_var_id is not None:raise ValueError("Use shared normalized phase, not unbound state variables")
        if isinstance(a,MarkerTransport):
            for k in a.params.waypoint_anchor_ids:
                if k not in anchors or anchors[k]==a.target:raise ValueError("Transport requires existing named anchors on other bodies: "+k)
        if all(k.value==a.params.keyframes[0].value for k in a.params.keyframes):raise ValueError("Constant action; leave fixed components without an action")
        constraints.append({"id":"motion"+str(i),"type":{"hinge":"phase_hinge","translate":"phase_translation","scale":"phase_scale","marker_transport":"phase_transport"}[a.kind],"target_component_id":a.target,"params":a.params.model_dump(mode="json")})
    model=PhysicalBehaviorModel.model_validate({"state_variables":[{"id":"lesson_phase","unit":"1","domain":[0,1],"rate_per_second":1,"cyclic":False}],"constraints":constraints,"events":[],"telemetry_targets":[]})
    original=assemble_payload(original_plan,original_graph)
    plan=Blueprint.model_validate(plan_data);graph=Graph.model_validate(graph_data)
    lesson,binding=compile_lesson(plan,graph,model,{"tracks":{},"receipts":[]},[])
    prefix="return api.assembleGraph("
    before=json.loads(original["world_code"][len(prefix):-2]);after=json.loads(lesson["world_code"][len(prefix):-2])
    if before["parts"]!=[p for p in after["parts"] if p["id"] not in {m["id"] for m in markers}] or original["steps"]!=lesson["steps"] or after["motion_code"] or not after.get("behavior"):
        raise ValueError("Locked geometry or deterministic behavior invariant violated")
    audit={"geometry_sha256":hashlib.sha256(original_graph.model_dump_json().encode()).hexdigest(),"added_illustrative_tracers":markers,"geometry_definitions_preserved":True,"ai_executable_motion_code":False,"motion_mode":"typed_phase_operators","library_motion_enabled":True,"intent":intent.model_dump(mode="json"),"scientific_certification":False}
    return lesson,audit,model,binding,plan,graph
