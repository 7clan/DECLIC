"""Experimental declarative physical behavior contract; no code execution.

Validation describes representation, not scientific truth. The diagnostics are
advisory. The renderer has not yet been connected to this contract.
"""
import ast
import math
from typing import Annotated, Literal
from pydantic import Field, model_validator
from .structural_scene3d import Strict, Vec, order

Id=Annotated[str,Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,47}$")]
Interval=tuple[float,float]
Property=Literal["position.x","position.y","position.z","rotation.x","rotation.y","rotation.z","scale.x","scale.y","scale.z","visible"]
Axis=Literal["x","y","z"]

def nonzero(v):
    if math.hypot(*v)<=1e-12:raise ValueError("Axis must be nonzero")
    return v

class StateVariable(Strict):
    id: Id
    unit: str=Field(min_length=1,max_length=32)
    domain: Interval
    rate_per_second: float
    cyclic: bool
    @model_validator(mode="after")
    def state_range(self):
        if self.domain[0]>=self.domain[1]:raise ValueError("State domain must increase")
        # Domain is the full lesson range; rate is nominal physical metadata.
        # It is not used to advance or wrap the lesson clock.
        return self

class Anchor(Strict):
    id: Id
    component_id: Id
    local_point: Vec

class RotationParams(Strict):
    state_var_id: Id
    axis: Vec
    ratio: float=1
    offset: float=0
    @model_validator(mode="after")
    def axis_valid(self):
        nonzero(self.axis);return self

class GuideParams(Strict):
    guide_origin: Id
    guide_axis: Vec
    guide_space: Literal["world","origin_local"]="origin_local"
    target_anchor_id: Id
    driver_anchor_id: Id|None=None
    link_length: float|None=Field(default=None,gt=0)
    branch: Literal[-1,1]=1
    state_var_id: Id|None=None
    amplitude: float|None=None
    offset: float=0
    @model_validator(mode="after")
    def guide_valid(self):
        nonzero(self.guide_axis)
        geometric=self.driver_anchor_id is not None and self.link_length is not None
        direct=self.state_var_id is not None and self.amplitude is not None
        if geometric==direct:raise ValueError("Choose exactly one guide driver")
        if geometric and (self.state_var_id is not None or self.amplitude is not None):raise ValueError("Mixed guide drivers")
        if direct and (self.driver_anchor_id is not None or self.link_length is not None):raise ValueError("Mixed guide drivers")
        return self

class BridgeParams(Strict):
    anchor_a_id: Id
    anchor_b_id: Id
    # Explicit local endpoints, not inferred from an AABB or guessed mesh length.
    local_endpoint_a: Vec
    local_endpoint_b: Vec
    stretch_mode: Literal["rigid","elastic"]="rigid"
    @model_validator(mode="after")
    def endpoints_valid(self):
        if self.anchor_a_id==self.anchor_b_id:raise ValueError("Bridge requires two anchors")
        nonzero(tuple(b-a for a,b in zip(self.local_endpoint_a,self.local_endpoint_b)))
        return self

class DistanceParams(Strict):
    anchor_a_id: Id
    anchor_b_id: Id
    distance: float=Field(gt=0)
    # Explicit distinction: a measurement does not magically solve a coupled system.
    mode: Literal["observe","move_target"]="observe"

class TransportParams(Strict):
    waypoint_anchor_ids: list[Id]=Field(min_length=2,max_length=48)
    gate_event_id: Id|None=None
    flow_rate: float=Field(ge=0)
    state_var_id: Id
    rate_unit: str=Field(min_length=1,max_length=32)

class ActivationParams(Strict):
    event_id: Id
    property: Property
    inactive_value: float|bool
    active_value: float|bool
    easing: Literal["step","linear","smoothstep"]="step"
    @model_validator(mode="after")
    def values_valid(self):
        if self.property=="visible":
            if not isinstance(self.active_value,bool) or not isinstance(self.inactive_value,bool) or self.easing!="step":
                raise ValueError("Visibility requires boolean step values")
        elif isinstance(self.active_value,bool) or isinstance(self.inactive_value,bool):
            raise ValueError("Numeric transform requires numeric values")
        return self

MATH_FUNCTIONS={"sin":1,"cos":1,"tan":1,"asin":1,"acos":1,"atan":1,"atan2":2,"sqrt":1,"abs":1,"exp":1,"log":1,"min":2,"max":2}
MATH_CONSTANTS={"pi","e"}
def check_expression(expression,inputs):
    """Parse arithmetic only. No eval, object access, indexing or assignment."""
    try:tree=ast.parse(expression,mode="eval")
    except (SyntaxError,ValueError,RecursionError) as exc:raise ValueError("Invalid mathematical expression") from exc
    if sum(1 for _ in ast.walk(tree))>96:raise ValueError("Expression too complex")
    def visit(node):
        if isinstance(node,ast.Constant):
            if type(node.value) not in (int,float) or not math.isfinite(node.value) or abs(node.value)>1e12:raise ValueError("Invalid numeric literal")
        elif isinstance(node,ast.Name):
            if node.id not in set(inputs)|MATH_CONSTANTS:raise ValueError("Unknown expression input")
        elif isinstance(node,ast.BinOp) and isinstance(node.op,(ast.Add,ast.Sub,ast.Mult,ast.Div,ast.Pow,ast.Mod)):
            visit(node.left);visit(node.right)
        elif isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):
            visit(node.operand)
        elif isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in MATH_FUNCTIONS and not node.keywords and len(node.args)==MATH_FUNCTIONS[node.func.id]:
            for arg in node.args:visit(arg)
        else:raise ValueError("Only restricted mathematical expressions are allowed")
    visit(tree.body)

class ExpressionParams(Strict):
    inputs: list[Id]=Field(min_length=1,max_length=24)
    target_property: Property
    expression: str=Field(min_length=1,max_length=512)
    @model_validator(mode="after")
    def expression_valid(self):
        if len(set(self.inputs))!=len(self.inputs) or set(self.inputs)&(set(MATH_FUNCTIONS)|MATH_CONSTANTS):
            raise ValueError("Invalid expression input names")
        if self.target_property=="visible":raise ValueError("Use event activation for visibility")
        check_expression(self.expression,self.inputs)
        return self

class ConstraintBase(Strict):
    id: Id
    target_component_id: Id
    depends_on: list[Id]=Field(default_factory=list,max_length=64)

class DrivenRotation(ConstraintBase):
    type: Literal["driven_rotation"]
    params: RotationParams
class GuidedTranslation(ConstraintBase):
    type: Literal["guided_translation"]
    params: GuideParams
class TwoAnchorConnection(ConstraintBase):
    type: Literal["two_anchor_connection"]
    params: BridgeParams
class FixedDistance(ConstraintBase):
    type: Literal["fixed_distance"]
    params: DistanceParams
class DirectedTransport(ConstraintBase):
    type: Literal["directed_transport"]
    params: TransportParams
class StateDependentActivation(ConstraintBase):
    type: Literal["state_dependent_activation"]
    params: ActivationParams
class CustomExpression(ConstraintBase):
    type: Literal["custom_expression"]
    params: ExpressionParams

Constraint=Annotated[DrivenRotation|GuidedTranslation|TwoAnchorConnection|FixedDistance|DirectedTransport|StateDependentActivation|CustomExpression,Field(discriminator="type")]

class EventBase(Strict):
    id: Id
    state_var_id: Id
    active_intervals: list[Interval]=Field(min_length=1,max_length=48)
    target_component_id: Id
    @model_validator(mode="after")
    def intervals_valid(self):
        if any(a>b for a,b in self.active_intervals):raise ValueError("Intervals must increase; split wraparound intervals")
        return self
class PulseParams(Strict):
    intensity: float=Field(default=1,ge=0,le=100)
    color: str=Field(default="#ffff66",pattern=r"^#[a-fA-F0-9]{6}$")
class ColorParams(Strict):
    active_color: str=Field(pattern=r"^#[a-fA-F0-9]{6}$")
    inactive_color: str=Field(pattern=r"^#[a-fA-F0-9]{6}$")
class VisibilityParams(Strict):
    active: bool=True
    inactive: bool=False
class FlowParams(Strict):
    transport_id: Id
class PropertyParams(ActivationParams):
    # No redundant event ID: the event itself is the driver.
    event_id: None=None
class PulseEvent(EventBase):
    effect: Literal["emissive_pulse"]
    effect_params: PulseParams
class ColorEvent(EventBase):
    effect: Literal["color_shift"]
    effect_params: ColorParams
class VisibilityEvent(EventBase):
    effect: Literal["visibility_toggle"]
    effect_params: VisibilityParams
class FlowEvent(EventBase):
    effect: Literal["particle_flow"]
    effect_params: FlowParams
class PropertyEvent(EventBase):
    effect: Literal["custom_property"]
    effect_params: PropertyParams
Event=Annotated[PulseEvent|ColorEvent|VisibilityEvent|FlowEvent|PropertyEvent,Field(discriminator="effect")]

class TelemetryTarget(Strict):
    metric: Literal["joint_separation","axis_deviation","link_length_variance","angular_displacement","event_activation_count"]
    source_id: Id
    expected_behavior: str=Field(min_length=1,max_length=500)

class PhysicalBehaviorModel(Strict):
    state_variables: list[StateVariable]=Field(min_length=1,max_length=24)
    anchors: list[Anchor]=Field(default_factory=list,max_length=128)
    constraints: list[Constraint]=Field(max_length=96)
    events: list[Event]=Field(max_length=64)
    telemetry_targets: list[TelemetryTarget]=Field(max_length=128)
    @model_validator(mode="after")
    def unique_ids(self):
        ids=[x.id for group in (self.state_variables,self.anchors,self.constraints,self.events) for x in group]
        if len(ids)!=len(set(ids)):raise ValueError("Behavior IDs must be unique")
        return self

def behavior_diagnostics(model:PhysicalBehaviorModel,component_ids):
    """Report unresolved bindings, dependencies and reachability, without grading physics."""
    states={v.id:v for v in model.state_variables}
    anchors={a.id:a for a in model.anchors}
    constraints={c.id:c for c in model.constraints}
    events={e.id:e for e in model.events}
    parts=set(component_ids)
    unresolved=[]
    def ref(owner,field,value,allowed):
        if value is not None and value not in allowed:unresolved.append({"owner":owner,"field":field,"value":value})
    for a in model.anchors:ref(a.id,"component_id",a.component_id,parts)
    for c in model.constraints:
        ref(c.id,"target_component_id",c.target_component_id,parts)
        p=c.params
        for d in c.depends_on:ref(c.id,"depends_on",d,constraints)
        if isinstance(p,(RotationParams,GuideParams,TransportParams)):ref(c.id,"state_var_id",p.state_var_id,states)
        if isinstance(p,GuideParams):
            for k in ("guide_origin","target_anchor_id","driver_anchor_id"):ref(c.id,k,getattr(p,k),anchors)
            if p.target_anchor_id in anchors and anchors[p.target_anchor_id].component_id!=c.target_component_id:
                unresolved.append({"owner":c.id,"field":"target_anchor_owner","value":p.target_anchor_id})
        if isinstance(p,(BridgeParams,DistanceParams)):
            ref(c.id,"anchor_a_id",p.anchor_a_id,anchors);ref(c.id,"anchor_b_id",p.anchor_b_id,anchors)
        if isinstance(p,TransportParams):
            for a in p.waypoint_anchor_ids:ref(c.id,"waypoint_anchor_ids",a,anchors)
            ref(c.id,"gate_event_id",p.gate_event_id,events)
        if isinstance(p,ActivationParams):ref(c.id,"event_id",p.event_id,events)
        if isinstance(p,ExpressionParams):
            for v in p.inputs:ref(c.id,"inputs",v,states)
    interval_report=[]
    for e in model.events:
        ref(e.id,"state_var_id",e.state_var_id,states)
        ref(e.id,"target_component_id",e.target_component_id,parts)
        if isinstance(e,FlowEvent):ref(e.id,"transport_id",e.effect_params.transport_id,{c.id for c in model.constraints if c.type=="directed_transport"})
        if e.state_var_id not in states:continue
        lo,hi=states[e.state_var_id].domain
        for a,b in e.active_intervals:
            left,right=max(lo,a),min(hi,b)
            status="unreachable" if left>right else "instant_only" if left==right else "partially_reachable" if a<lo or b>hi else "reachable"
            interval_report.append({"event_id":e.id,"interval":[a,b],"domain":[lo,hi],"status":status,"overlap":[left,right] if left<=right else None})
    metric_types={"joint_separation":{"two_anchor_connection","fixed_distance"},"axis_deviation":{"guided_translation"},"link_length_variance":{"two_anchor_connection","fixed_distance"}}
    for t in model.telemetry_targets:
        allowed=events if t.metric=="event_activation_count" else parts|{c.id for c in model.constraints if c.type=="driven_rotation"} if t.metric=="angular_displacement" else {c.id for c in model.constraints if c.type in metric_types[t.metric]}
        ref("telemetry",t.metric,t.source_id,allowed)
    try:sequence=order(constraints,lambda k:constraints[k].depends_on);dependency_error=None
    except ValueError as e:sequence=[];dependency_error=str(e)
    return {"unresolved_bindings":unresolved,"constraint_order":sequence,"dependency_error":dependency_error,"event_intervals":interval_report,
            "runtime_execution":"not_implemented","scientific_verification":"not_performed"}
