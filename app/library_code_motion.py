"""Data-only motion for locked AI-authored geometry.

Reuse the tested phase operators and renderer. Geometry modules remain AI
authored, but this stage cannot alter them or supply executable motion code.
Normalized phase describes a qualitative illustration, not measured dynamics.
"""
import hashlib,json
from typing import Annotated,Literal
from pydantic import BaseModel,ConfigDict,Field
from .physical_behavior import PhysicalBehaviorModel,PhaseHingeParams,PhaseTranslationParams,PhaseScaleParams,PhaseTransportParams
from .structural_scene3d import assemble_payload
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
Action=Annotated[Hinge|Translate|Scale|Transport,Field(discriminator="kind")]
class MotionIntent(Strict):
    actions:list[Action]=Field(min_length=1,max_length=20)
    assumptions:list[str]=Field(default_factory=list,max_length=12)

def compile_code_motion(plan,graph,raw):
    intent=MotionIntent.model_validate(raw)
    parts={p.id:p for p in graph.parts}
    anchors={a.id:p.id for p in graph.parts for a in p.named_anchors}
    constraints=[];writers=set()
    for i,a in enumerate(intent.actions):
        if a.target not in parts:raise ValueError("Unknown existing motion target "+a.target)
        if a.target in writers:raise ValueError("One action per body; combine phase keys instead of competing transform writers")
        writers.add(a.target)
        if a.params.state_var_id is not None:raise ValueError("Use shared normalized phase, not unbound state variables")
        if isinstance(a,Transport):
            for k in a.params.waypoint_anchor_ids:
                if k not in anchors or anchors[k]==a.target:raise ValueError("Transport requires existing named anchors on other bodies: "+k)
        if all(k.value==a.params.keyframes[0].value for k in a.params.keyframes):raise ValueError("Constant action; leave fixed components without an action")
        constraints.append({"id":"motion"+str(i),"type":{"hinge":"phase_hinge","translate":"phase_translation","scale":"phase_scale","transport":"phase_transport"}[a.kind],"target_component_id":a.target,"params":a.params.model_dump(mode="json")})
    model=PhysicalBehaviorModel.model_validate({"state_variables":[{"id":"lesson_phase","unit":"1","domain":[0,1],"rate_per_second":1,"cyclic":False}],"constraints":constraints,"events":[],"telemetry_targets":[]})
    original=assemble_payload(plan,graph)
    lesson,binding=compile_lesson(plan,graph,model,{"tracks":{},"receipts":[]},[])
    prefix="return api.assembleGraph("
    before=json.loads(original["world_code"][len(prefix):-2]);after=json.loads(lesson["world_code"][len(prefix):-2])
    if before["parts"]!=after["parts"] or original["steps"]!=lesson["steps"] or after["motion_code"] or not after.get("behavior"):
        raise ValueError("Locked geometry or deterministic behavior invariant violated")
    audit={"geometry_sha256":hashlib.sha256(graph.model_dump_json().encode()).hexdigest(),"geometry_definitions_preserved":True,"ai_executable_motion_code":False,"motion_mode":"typed_phase_operators","library_motion_enabled":True,"intent":intent.model_dump(mode="json"),"scientific_certification":False}
    return lesson,audit,model,binding
