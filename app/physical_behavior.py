"""Experimental declarative physical behavior contract; no code execution.

Validation describes representation, not scientific truth. The diagnostics are
advisory. The renderer has not yet been connected to this contract.
"""
import ast
import json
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
        # Normalized mode maps the whole domain to the lesson. Physical-time
        # mode uses absolute time and a declared rate, not accumulated dt.
        return self

class DerivedState(Strict):
    id: Id
    unit: str=Field(min_length=1,max_length=32)
    inputs: list[Id]=Field(min_length=1,max_length=24)
    expression: str=Field(min_length=1,max_length=512)
    domain: Interval|None=None
    @model_validator(mode="after")
    def valid(self):
        expression_ir(self.expression,self.inputs)
        if self.domain is not None and self.domain[0]>=self.domain[1]:raise ValueError("Derived domain must increase")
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

class GuideBase(Strict):
    guide_origin: Id
    guide_axis: Vec
    guide_space: Literal["world","origin_local"]="origin_local"
    target_anchor_id: Id
    @model_validator(mode="after")
    def axis_valid(self):
        nonzero(self.guide_axis)
        return self

class DirectGuideParams(GuideBase):
    mode: Literal["direct_state"]
    state_var_id: Id
    amplitude: float
    offset: float=0

class LinkGuideParams(GuideBase):
    mode: Literal["link_projection"]
    driver_anchor_id: Id
    link_length: float=Field(gt=0)
    branch: Literal[-1,1]=1

GuideParams=Annotated[DirectGuideParams|LinkGuideParams,Field(discriminator="mode")]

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
        if math.dist(self.local_endpoint_a,self.local_endpoint_b)<=1e-12:
            raise ValueError("local_endpoint_a and local_endpoint_b must be distinct points with nonzero separation; inspect the assembled target-local geometry")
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
def expression_ir(expression,inputs,predicate=False):
    """Compile a bounded mathematical AST to data, never to executable source."""
    if len(set(inputs))!=len(inputs) or set(inputs)&(set(MATH_FUNCTIONS)|MATH_CONSTANTS):
        raise ValueError("Invalid expression input names")
    try:tree=ast.parse(expression,mode="eval")
    except (SyntaxError,ValueError,RecursionError) as exc:raise ValueError("Invalid mathematical expression") from exc
    if sum(1 for _ in ast.walk(tree))>96:raise ValueError("Expression too complex")
    binary={ast.Add:"+",ast.Sub:"-",ast.Mult:"*",ast.Div:"/",ast.Pow:"**",ast.Mod:"%"}
    compare={ast.Lt:"<",ast.LtE:"<=",ast.Gt:">",ast.GtE:">=",ast.Eq:"==",ast.NotEq:"!="}
    def visit(node):
        if isinstance(node,ast.Constant):
            if type(node.value) not in (int,float) or abs(node.value)>1e12 or not math.isfinite(node.value):raise ValueError("Invalid numeric literal")
            return ["num",node.value]
        if isinstance(node,ast.Name):
            if node.id not in set(inputs)|MATH_CONSTANTS:raise ValueError("Unknown expression input")
            return ["var",node.id]
        if isinstance(node,ast.BinOp) and type(node.op) in binary:
            return ["bin",binary[type(node.op)],visit(node.left),visit(node.right)]
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):
            return ["un","+" if isinstance(node.op,ast.UAdd) else "-",visit(node.operand)]
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in MATH_FUNCTIONS and not node.keywords and len(node.args)==MATH_FUNCTIONS[node.func.id]:
            return ["call",node.func.id,*[visit(arg) for arg in node.args]]
        if predicate and isinstance(node,ast.Compare) and all(type(op) in compare for op in node.ops):
            nodes=[node.left,*node.comparators]
            return ["and",*[["cmp",compare[type(op)],visit(nodes[i]),visit(nodes[i+1])] for i,op in enumerate(node.ops)]]
        if predicate and isinstance(node,ast.BoolOp):
            return ["and" if isinstance(node.op,ast.And) else "or",*[visit(x) for x in node.values]]
        if predicate and isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.Not):
            return ["not",visit(node.operand)]
        raise ValueError("Only restricted mathematical expressions are allowed")
    result=visit(tree.body)
    if predicate and result[0] not in ("and","or","not","cmp"):raise ValueError("Predicate must be a comparison or boolean combination")
    return result

def check_expression(expression,inputs):
    expression_ir(expression,inputs)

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

class SpatialExpressionParams(Strict):
    inputs: list[Id]=Field(min_length=1,max_length=24)
    expression: str=Field(min_length=1,max_length=512)
    displacement_axis: Vec
    max_displacement: float=Field(gt=0,le=1000)
    max_vertices: int=Field(default=12000,ge=3,le=50000)
    @model_validator(mode="after")
    def valid(self):
        nonzero(self.displacement_axis)
        if set(self.inputs)&{"x","y","z"}:raise ValueError("Spatial coordinates are reserved")
        expression_ir(self.expression,[*self.inputs,"x","y","z"])
        return self

class ConstraintBase(Strict):
    id: Id
    target_component_id: Id
    depends_on: list[Id]=Field(default_factory=list,max_length=64)
    # Explicit source-defined normalized lesson windows; absent means always on.
    active_windows: list[Interval]|None=Field(default=None,min_length=1,max_length=32)
    @model_validator(mode="after")
    def valid_windows(self):
        if self.active_windows is not None:
            if any(not 0<=a<b<=1 for a,b in self.active_windows) or any(b>c for (_,b),(c,_) in zip(self.active_windows,self.active_windows[1:])):
                raise ValueError("Constraint windows must be ordered, positive-width, nonoverlapping normalized intervals")
        return self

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

class SpatialExpression(ConstraintBase):
    type: Literal["spatial_expression"]
    params: SpatialExpressionParams

# One continuous track per authored channel, evaluated against the shared
# lesson phase or an explicit numerical/derived state (in its declared units).
class ScalarMotionKey(Strict):
    at: float
    value: float
class VectorMotionKey(Strict):
    at: float
    value: Vec

class KeyframeBase(Strict):
    state_var_id: Id|None=None
    easing: Literal["linear","smoothstep"]="smoothstep"
    @model_validator(mode="after")
    def ordered_keys(self):
        keys=self.keyframes
        times=[k.at for k in keys]
        if not all(math.isfinite(x) and abs(x)<=1e6 for x in times) or any(a>=b for a,b in zip(times,times[1:])):
            raise ValueError("Motion keyframe coordinates must be finite and strictly increasing")
        if self.state_var_id is None and (times[0]!=0 or times[-1]!=1):
            raise ValueError("Lesson-phase motion keys must span [0,1]; use repeated values for holds")
        return self

class PhaseScaleParams(KeyframeBase):
    keyframes: list[VectorMotionKey]=Field(min_length=2,max_length=32)
    local_pivot: Vec=(0,0,0)
    @model_validator(mode="after")
    def valid_scale(self):
        if any(not .01<=x<=20 for k in self.keyframes for x in k.value):raise ValueError("Scale factors must lie in [0.01,20] on every axis; zero is singular, use an explicit visibility event for disappearance rather than scale zero")
        return self

class PhaseHingeParams(KeyframeBase):
    keyframes: list[ScalarMotionKey]=Field(min_length=2,max_length=32)
    local_axis: Vec
    local_pivot: Vec=(0,0,0)
    @model_validator(mode="after")
    def valid_angle(self):
        nonzero(self.local_axis)
        if any(not math.isfinite(k.value) or abs(k.value)>1000 for k in self.keyframes):raise ValueError("Hinge angle must be bounded radians")
        return self

class PhaseTranslationParams(KeyframeBase):
    keyframes: list[VectorMotionKey]=Field(min_length=2,max_length=32)
    @model_validator(mode="after")
    def valid_offset(self):
        if any(not math.isfinite(x) or abs(x)>1000 for k in self.keyframes for x in k.value):raise ValueError("Parent-local translation offset must be bounded")
        return self

class PhaseTransportParams(KeyframeBase):
    keyframes: list[ScalarMotionKey]=Field(min_length=2,max_length=32)
    waypoint_anchor_ids: list[Id]=Field(min_length=2,max_length=48)
    @model_validator(mode="after")
    def valid_path(self):
        if any(not 0<=k.value<=1 for k in self.keyframes):raise ValueError("Path fractions must be in [0,1]")
        if len(set(self.waypoint_anchor_ids))<2:raise ValueError("Transport requires distinct waypoints")
        return self

class PhaseScale(ConstraintBase):
    type: Literal["phase_scale"]
    params: PhaseScaleParams
class PhaseHinge(ConstraintBase):
    type: Literal["phase_hinge"]
    params: PhaseHingeParams
class PhaseTranslation(ConstraintBase):
    type: Literal["phase_translation"]
    params: PhaseTranslationParams
class PhaseTransport(ConstraintBase):
    type: Literal["phase_transport"]
    params: PhaseTransportParams

Constraint=Annotated[DrivenRotation|GuidedTranslation|TwoAnchorConnection|FixedDistance|DirectedTransport|StateDependentActivation|CustomExpression|SpatialExpression|PhaseScale|PhaseHinge|PhaseTranslation|PhaseTransport,Field(discriminator="type")]

class Predicate(Strict):
    inputs: list[Id]=Field(min_length=1,max_length=24)
    expression: str=Field(min_length=1,max_length=512)
    @model_validator(mode="after")
    def valid(self):
        expression_ir(self.expression,self.inputs,predicate=True)
        return self

class EventBase(Strict):
    id: Id
    state_var_id: Id|None=None
    active_intervals: list[Interval]=Field(default_factory=list,max_length=48)
    coordinate_space: Literal["state_variable","normalized_progress"]|None=None
    predicate: Predicate|None=None
    target_component_id: Id
    @model_validator(mode="after")
    def intervals_valid(self):
        progress=self.coordinate_space=="normalized_progress"
        interval_mode=bool(self.active_intervals) and (progress or self.state_var_id is not None)
        if interval_mode==(self.predicate is not None):raise ValueError("Choose interval or predicate event")
        if self.predicate is not None and (self.state_var_id is not None or self.active_intervals or self.coordinate_space is not None):raise ValueError("Mixed event conditions")
        if progress and self.state_var_id is not None:raise ValueError("Normalized progress intervals must omit state_var_id; they use the lesson phase directly")
        if any(a>b for a,b in self.active_intervals):raise ValueError("Intervals must increase; split wraparound intervals")
        if progress and any(a<0 or b>1 for a,b in self.active_intervals):raise ValueError("Normalized progress intervals must be within [0,1]")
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
    duration_seconds: float=Field(default=1,gt=0,le=3600)
    clock_mode: Literal["normalized_domain","physical_time"]="normalized_domain"
    derived_state_variables: list[DerivedState]=Field(default_factory=list,max_length=48)
    anchors: list[Anchor]=Field(default_factory=list,max_length=1024)
    constraints: list[Constraint]=Field(max_length=96)
    events: list[Event]=Field(max_length=64)
    telemetry_targets: list[TelemetryTarget]=Field(max_length=128)
    @model_validator(mode="after")
    def unique_ids(self):
        # Spatial interface IDs and execution-node IDs are separate typed namespaces.
        # Canonical hydration must not make an otherwise valid state/constraint ID invalid.
        ids=[x.id for group in (self.state_variables,self.derived_state_variables,self.constraints,self.events) for x in group]
        if len(ids)!=len(set(ids)) or len(self.anchors)!=len({a.id for a in self.anchors}):
            raise ValueError("Behavior execution IDs and anchor IDs must be unique within their namespaces")
        return self

def behavior_diagnostics(model:PhysicalBehaviorModel,component_ids,parents=None):
    """Report unresolved bindings, dependencies and reachability, without grading physics."""
    states={v.id:v for v in [*model.state_variables,*model.derived_state_variables]}
    anchors={a.id:a for a in model.anchors}
    constraints={c.id:c for c in model.constraints}
    events={e.id:e for e in model.events}
    parts=set(component_ids)
    unresolved=[]
    def ref(owner,field,value,allowed):
        if value is not None and value not in allowed:
            entry={"owner":owner,"field":field,"value":value,"allowed_ids":sorted(allowed)}
            if allowed is anchors:
                entry["reason"]="component_id_used_where_anchor_id_required" if value in parts else "missing_named_anchor"
                entry["hint"]=(f"Request an explicit named anchor on '{value}' via proposed_spatial_interfaces.new_anchors rather than referencing the component ID directly." if value in parts else
                               "Use a physically appropriate canonical anchor ID or explicitly request the missing interface via proposed_spatial_interfaces.new_anchors.")
            unresolved.append(entry)
    for v in model.derived_state_variables:
        for k in v.inputs:ref(v.id,"inputs",k,states)
    for a in model.anchors:ref(a.id,"component_id",a.component_id,parts)
    for c in model.constraints:
        ref(c.id,"target_component_id",c.target_component_id,parts)
        p=c.params
        for d in c.depends_on:ref(c.id,"depends_on",d,constraints)
        if isinstance(p,(RotationParams,DirectGuideParams,TransportParams,KeyframeBase)):ref(c.id,"state_var_id",p.state_var_id,states)
        if isinstance(p,GuideBase):
            for k in ("guide_origin","target_anchor_id","driver_anchor_id"):ref(c.id,k,getattr(p,k,None),anchors)
            if p.target_anchor_id in anchors and anchors[p.target_anchor_id].component_id!=c.target_component_id:
                unresolved.append({"owner":c.id,"field":"target_anchor_owner","value":p.target_anchor_id,"actual_component_id":anchors[p.target_anchor_id].component_id,"expected_component_id":c.target_component_id,"allowed_ids":sorted(a.id for a in model.anchors if a.component_id==c.target_component_id)})
        if isinstance(p,(BridgeParams,DistanceParams)):
            ref(c.id,"anchor_a_id",p.anchor_a_id,anchors);ref(c.id,"anchor_b_id",p.anchor_b_id,anchors)
        if isinstance(p,TransportParams):
            for a in p.waypoint_anchor_ids:ref(c.id,"waypoint_anchor_ids",a,anchors)
            ref(c.id,"gate_event_id",p.gate_event_id,events)
        if isinstance(p,PhaseTransportParams):
            for a in p.waypoint_anchor_ids:ref(c.id,"waypoint_anchor_ids",a,anchors)
            if any(a in anchors and anchors[a].component_id==c.target_component_id for a in p.waypoint_anchor_ids):
                unresolved.append({"owner":c.id,"field":"waypoint_anchor_ids","reason":"Transport cannot follow its own moving anchors"})
        if isinstance(p,ActivationParams):ref(c.id,"event_id",p.event_id,events)
        if isinstance(p,(ExpressionParams,SpatialExpressionParams)):
            for v in p.inputs:ref(c.id,"inputs",v,states)
    interval_report=[];coordinate_diagnostics=[]
    for e in model.events:
        ref(e.id,"state_var_id",e.state_var_id,states)
        ref(e.id,"target_component_id",e.target_component_id,parts)
        if isinstance(e,FlowEvent):ref(e.id,"transport_id",e.effect_params.transport_id,{c.id for c in model.constraints if c.type=="directed_transport"})
        if e.predicate:
            for k in e.predicate.inputs:ref(e.id,"predicate.inputs",k,states)
            continue
        if e.coordinate_space=="normalized_progress":
            lo,hi=0.,1.;unit="normalized_progress"
        else:
            if e.state_var_id not in states or states[e.state_var_id].domain is None:continue
            state=states[e.state_var_id];lo,hi=state.domain;unit=state.unit
            # Heuristic, not conversion: narrow physical windows can be real.
            threshold=2*math.pi-.01 if unit=="rad" else 10.
            if e.coordinate_space is None and hi-lo>=threshold and e.active_intervals and all(0<=a<=b<=1 for a,b in e.active_intervals):
                coordinate_diagnostics.append({"code":"suspected_normalized_interval_on_unnormalized_state","event_id":e.id,"state_id":e.state_var_id,
                    "state_domain":[lo,hi],"state_unit":unit,"intervals":[list(v) for v in e.active_intervals],
                    "hint":"Legacy interval coordinates are state-variable units. Check source intent: explicitly choose normalized_progress without state_var_id, or state_variable with physically justified intervals. Do not rescale automatically."})
        for a,b in e.active_intervals:
            left,right=max(lo,a),min(hi,b)
            status="unreachable" if left>right else "instant_only" if left==right else "partially_reachable" if a<lo or b>hi else "reachable"
            interval_report.append({"event_id":e.id,"coordinate_space":e.coordinate_space or "state_variable","coordinate_space_declared":e.coordinate_space is not None,"unit":unit,"interval":[a,b],"domain":[lo,hi],"status":status,"overlap":[left,right] if left<=right else None})
    from .telemetry_bindings import resolve_telemetry
    _,telemetry_normalizations,telemetry_warnings=resolve_telemetry(model.model_dump(mode="json"),parts)
    executable_errors=list(unresolved)
    # Retain combined diagnostics for historical reports and repair scopes.
    unresolved.extend(telemetry_warnings)
    nodes={}
    for v in model.state_variables:nodes[v.id]=[]
    for v in model.derived_state_variables:nodes[v.id]=list(v.inputs)
    for e in model.events:nodes[e.id]=list(e.predicate.inputs) if e.predicate else [] if e.coordinate_space=="normalized_progress" else [e.state_var_id]
    for c in model.constraints:
        p=c.params;deps=list(c.depends_on)
        if isinstance(p,(RotationParams,DirectGuideParams,TransportParams,KeyframeBase)) and p.state_var_id:deps.append(p.state_var_id)
        if isinstance(p,(ExpressionParams,SpatialExpressionParams)):deps.extend(p.inputs)
        if isinstance(p,ActivationParams):deps.append(p.event_id)
        if isinstance(p,TransportParams) and p.gate_event_id:deps.append(p.gate_event_id)
        if isinstance(p,TransportParams):deps.extend(e.id for e in model.events if isinstance(e,FlowEvent) and e.effect_params.transport_id==c.id)
        nodes[c.id]=deps
    from .behavior_dependencies import infer_dependencies
    nodes,inference=infer_dependencies(model.model_dump(mode="json"),parents or {},nodes)
    try:sequence=order(nodes,lambda k:nodes[k]);dependency_error=None
    except ValueError as e:sequence=[];dependency_error=str(e)
    # Preserve an exact closed cycle path rather than a generic ordering failure.
    visited=set();active=set();stack=[]
    def find_cycle(node):
        if node in active:return stack[stack.index(node):]+[node]
        if node in visited or node not in nodes:return None
        active.add(node);stack.append(node)
        for dep in nodes[node]:
            cycle=find_cycle(dep)
            if cycle:return cycle
        stack.pop();active.remove(node);visited.add(node)
        return None
    dependency_cycle=None
    if dependency_error:
        for node in nodes:
            dependency_cycle=find_cycle(node)
            if dependency_cycle:break
    return {"unresolved_bindings":unresolved,"executable_physics_errors":executable_errors,"telemetry_binding_warnings":telemetry_warnings,"telemetry_normalizations":telemetry_normalizations,"constraint_order":[k for k in sequence if k in constraints],"execution_order":sequence,"dependency_error":dependency_error,"dependency_cycle":dependency_cycle,"dependency_inference":inference,"conflicting_channel_writers":inference.get("conflicting_channel_writers",[]),"event_intervals":interval_report,"event_coordinate_diagnostics":coordinate_diagnostics,
            "predicate_events":[e.id for e in model.events if e.predicate],
            "runtime_execution":"available_standalone","scientific_verification":"not_performed"}

def compile_behavior(model:PhysicalBehaviorModel,component_ids,parents=None):
    """Build data-only IR for the isolated JS runtime. Invalid bindings cannot run."""
    diagnostics=behavior_diagnostics(model,component_ids,parents)
    if diagnostics["executable_physics_errors"] or diagnostics["dependency_error"]:
        detail={"unresolved_bindings":diagnostics["unresolved_bindings"],"dependency_error":diagnostics["dependency_error"],"dependency_cycle":diagnostics["dependency_cycle"],"dependency_inference":diagnostics["dependency_inference"]}
        raise ValueError("Unresolved behavior bindings or dependency cycle: "+json.dumps(detail,ensure_ascii=False))
    from .telemetry_bindings import resolve_telemetry
    data,normalizations,warnings=resolve_telemetry(model.model_dump(mode="json"),component_ids)
    quarantined={w["index"] for w in warnings}
    data["telemetry_targets"]=[t for i,t in enumerate(data["telemetry_targets"]) if i not in quarantined]
    data["telemetry_binding_warnings"]=warnings
    data["telemetry_normalizations"]=normalizations
    data["execution_order"]=diagnostics["execution_order"]
    data["dependency_inference"]=diagnostics["dependency_inference"]
    for v in data["derived_state_variables"]:v["ir"]=expression_ir(v["expression"],v["inputs"])
    for event in data["events"]:
        if event["predicate"]:
            p=event["predicate"];p["ir"]=expression_ir(p["expression"],p["inputs"],predicate=True)
    for c in data["constraints"]:
        p=c["params"]
        if c["type"]=="custom_expression":p["ir"]=expression_ir(p["expression"],p["inputs"])
        if c["type"]=="spatial_expression":p["ir"]=expression_ir(p["expression"],[*p["inputs"],"x","y","z"])
    return data


def same_interface(a,b):
    return a["component_id"]==b["component_id"] and all(math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-8) for x,y in zip(a["local_point"],b["local_point"]))


def canonicalize_anchors(model:PhysicalBehaviorModel,graph,previous_graph=None):
    """Use the spatial inventory as the authority, without mutating either input.

    Legacy behavior declarations are advisory assertions, never spatial changes.
    A previously valid declaration is not a conflict after an explicit audited transfer.
    """
    from .structural_scene3d import anchor_inventory
    inventory={a["id"]:a for a in anchor_inventory(graph)}
    previous={a["id"]:a for a in anchor_inventory(previous_graph)} if previous_graph is not None else {}
    provided={a.id:a.model_dump(mode="json") for a in model.anchors}
    discrepancies=[]
    for i,a in provided.items():
        actual=inventory.get(i)
        if actual is None:
            discrepancies.append({"anchor_id":i,"status":"undeclared_behavior_anchor","proposed":a,
                                  "hint":"Use an existing anchor or explicitly request a new spatial interface."})
        elif not same_interface(a,actual) and not (i in previous and same_interface(a,previous[i])):
            discrepancies.append({"anchor_id":i,"status":"conflict_preserved_original","proposed":a,"existing":actual,
                                  "hint":"Use the canonical anchor, an audited ownership transfer, or a distinct new anchor ID."})
    raw=model.model_dump(mode="json",exclude={"proposed_spatial_interfaces"})
    raw["anchors"]=list(inventory.values())
    return PhysicalBehaviorModel.model_validate(raw),{
        "canonical_anchor_ids":sorted(inventory),"hydrated_anchor_ids":sorted(set(inventory)-set(provided)),
        "discrepancies":discrepancies,"requires_review":bool(discrepancies)}


def compile_bound_behavior(model:PhysicalBehaviorModel,graph):
    """Compile with canonical spatial anchors; standalone compilation is unchanged."""
    canonical,resolution=canonicalize_anchors(model,graph)
    data=compile_behavior(canonical,[p.id for p in graph.parts],{p.id:p.parent_id for p in graph.parts})
    data["canonical_anchor_resolution"]=resolution
    return data
