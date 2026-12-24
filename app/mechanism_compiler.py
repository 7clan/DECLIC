"""Source-declared physical relationships -> the existing deterministic behavior IR.

This is a data compiler, not a physics oracle. It never invents geometry,
joint locations, physical units, equations, or a mechanism-specific animation.
"""
from collections import defaultdict
from hashlib import sha256
import math
from typing import Annotated, Literal
from pydantic import Field, model_validator, ValidationError, TypeAdapter
from .physical_behavior import Id, StateVariable, DerivedState, Property, PhysicalBehaviorModel, Predicate, Interval, behavior_diagnostics, compile_behavior, nonzero
from .structural_scene3d import Strict, Vec, anchor_inventory
from .spatial_interfaces import SpatialInterfaces, BehaviorProposal, reconcile

NumericChannel=Literal["position.x","position.y","position.z","rotation.x","rotation.y","rotation.z","scale.x","scale.y","scale.z"]

class Relationship(Strict):
    id: Id
    component_id: Id
    source_note: str=Field(min_length=1,max_length=1500)

class RotaryActuator(Relationship):
    """Prescribed local-origin rotation; not a passive physical joint."""
    kind: Literal["rotary_actuator"]
    axis_local: Vec
    angle_state_id: Id
    angle_per_state_unit: float
    angle_unit: Literal["rad","deg"]
    offset_rad: float=0
    pivot_anchor_id: Id|None=None
    @model_validator(mode="after")
    def axis_valid(self):nonzero(self.axis_local);return self

class PrismaticSlider(Relationship):
    kind: Literal["prismatic_slider"]
    guide_anchor_id: Id
    moving_anchor_id: Id
    axis: Vec
    axis_space: Literal["world","origin_local"]="origin_local"
    @model_validator(mode="after")
    def valid(self):nonzero(self.axis);return self

class LinearActuator(Relationship):
    """Prescribed displacement along an existing prismatic guide.
    Expression returns scene-length displacement, not a second pose writer.
    """
    kind: Literal["linear_actuator"]
    slider_id: Id
    inputs: list[Id]=Field(min_length=1,max_length=24)
    expression: str=Field(min_length=1,max_length=512)
    reference: Literal["assembled_rest","guide_origin"]="assembled_rest"

class PassiveJoint(Strict):
    """An undirected connection between canonical anchors on distinct bodies."""
    id: Id
    source_note: str=Field(min_length=1,max_length=1500)
    anchor_a_id: Id
    anchor_b_id: Id

class PinJoint(PassiveJoint):
    kind: Literal["pin_joint"]

class RevoluteJoint(PassiveJoint):
    """Planar hinge: positional coincidence and source-declared rest axis.
    The point-network backend does not enforce full spatial hinge orientation.
    """
    kind: Literal["revolute_joint"]
    axis_world: Vec
    @model_validator(mode="after")
    def valid(self):nonzero(self.axis_world);return self

class ElasticMember(Relationship):
    kind: Literal["elastic_member"]
    body_end_a: Id
    body_end_b: Id
    support_end_a: Id
    support_end_b: Id

class ContinuousStageMotion(Relationship):
    kind: Literal["continuous_stage_motion"]
    channel: NumericChannel
    rest_value: float
    active_value: float
    # A pulse is continuous and returns to rest at both ends. For other
    # source profiles (including dwell), use a prescribed_motion expression.
    active_intervals: list[Interval]=Field(min_length=1,max_length=48)
    coordinate_space: Literal["normalized_progress","state_variable"]
    state_id: Id|None=None
    @model_validator(mode="after")
    def valid(self):
        if (self.coordinate_space=="state_variable")!=(self.state_id is not None):raise ValueError("Stage interval coordinate and state must agree")
        if any(b<=a for a,b in self.active_intervals):raise ValueError("Continuous motion requires positive-duration intervals")
        if self.coordinate_space=="normalized_progress" and any(a<0 or b>1 for a,b in self.active_intervals):raise ValueError("Normalized interval outside [0,1]")
        return self

class PrescribedMotion(Relationship):
    kind: Literal["prescribed_motion"]
    channel: NumericChannel
    inputs: list[Id]=Field(min_length=1,max_length=24)
    expression: str=Field(min_length=1,max_length=512)

class DeformationField(Relationship):
    kind: Literal["deformation_field"]
    inputs: list[Id]=Field(min_length=1,max_length=24)
    expression: str=Field(min_length=1,max_length=512)
    displacement_axis: Vec
    max_displacement: float=Field(gt=0,le=1000)

class TransportPath(Relationship):
    kind: Literal["transport_path"]
    waypoint_anchor_ids: list[Id]=Field(min_length=2,max_length=48)
    state_id: Id
    rate: float=Field(ge=0)
    rate_unit: Literal["cycles_per_state_unit","world_units_per_state_unit"]
    active_intervals: list[Interval]=Field(default_factory=list,max_length=48)
    coordinate_space: Literal["normalized_progress","state_variable"]="normalized_progress"

class VisualIndicator(Relationship):
    kind: Literal["visual_indicator"]
    # Explicitly illustrative: not a substitute for a physical solid's motion.
    appearance: Literal["visibility","emission"]
    active_intervals: list[Interval]=Field(min_length=1,max_length=48)
    coordinate_space: Literal["normalized_progress","state_variable"]
    state_id: Id|None=None
    color: str=Field(default="#ffff66",pattern=r"^#[a-fA-F0-9]{6}$")
    intensity: float=Field(default=1,ge=0,le=100)
    @model_validator(mode="after")
    def valid(self):
        if (self.coordinate_space=="state_variable")!=(self.state_id is not None):raise ValueError("Indicator interval coordinate and state must agree")
        return self

Relation=Annotated[PinJoint|RevoluteJoint|RotaryActuator|PrismaticSlider|LinearActuator|ElasticMember|ContinuousStageMotion|PrescribedMotion|DeformationField|TransportPath|VisualIndicator,Field(discriminator="kind")]

class MotionPlane(Strict):
    component_ids: list[Id]=Field(min_length=1,max_length=96)
    world_normal: Vec
    source_note: str=Field(min_length=1,max_length=1500)
    @model_validator(mode="after")
    def valid(self):nonzero(self.world_normal);return self

class EquationAnnotation(Strict):
    """Preserve source mathematics without giving it executable state identity.
    An annotation is not a solved equation, numerical predicate, or proof.
    """
    id: Id
    kind: Literal["symbolic_equation","singularity_condition"]
    expression: str=Field(min_length=1,max_length=2000)
    source_note: str=Field(min_length=1,max_length=1500)

class MechanismGraph(Strict):
    state_variables: list[StateVariable]=Field(min_length=1,max_length=24)
    # Explicit assignments, not an implicit equation solver.
    governing_equations: list[DerivedState]=Field(default_factory=list,max_length=48)
    equation_annotations: list[EquationAnnotation]=Field(default_factory=list,max_length=48)
    relationships: list[Relation]=Field(min_length=1,max_length=96)
    # Deprecated advisory compatibility hint. Graph incidence, not this
    # list, determines kinematic roles and ownership of pose writers.
    passive_rigid_body_ids: list[Id]=Field(default_factory=list,max_length=96)
    motion_planes: list[MotionPlane]=Field(default_factory=list,max_length=16)
    duration_seconds: float=Field(default=1,gt=0,le=3600)
    clock_mode: Literal["normalized_domain","physical_time"]="normalized_domain"
    proposed_spatial_interfaces: SpatialInterfaces=Field(default_factory=SpatialInterfaces)
    @model_validator(mode="after")
    def unique_ids(self):
        ids=[x.id for group in (self.state_variables,self.governing_equations,self.relationships,self.equation_annotations) for x in group]
        if len(ids)!=len(set(ids)):raise ValueError("Mechanism relationship and state IDs must be unique")
        return self

class MechanismCompileError(ValueError):
    pass

def normalize_component_origin_refs(declaration,anchors,parents,frames):
    """Exact component IDs can denote measured coordinate origins, never
    a guessed bearing, port, or arbitrary similarly named physical anchor.
    Persist deterministic origin interfaces via compile_mechanism.
    """
    d=declaration if isinstance(declaration,MechanismGraph) else MechanismGraph.model_validate(declaration)
    raw=d.model_dump(mode="json")
    inv={a["id"]:dict(a) for a in anchors}
    frame_map={f["id"]:f["matrix_world"] for f in frames if "matrix_world" in f}
    changes=[];new=[]
    def world(a):
        m=frame_map.get(a["component_id"])
        if m is None:return None
        q=a["local_point"]
        return [sum(m[4*k+i]*q[k] for k in range(3))+m[12+i] for i in range(3)]
    def resolve(r,k):
        original=r[k]
        if original in inv or original not in parents:return False
        if original not in frame_map:raise MechanismCompileError(f"Component-origin reference {original} needs a measured rest frame")
        existing=sorted(i for i,v in inv.items() if v["component_id"]==original and math.hypot(*v["local_point"])<=1e-12)
        if existing:i=existing[0]
        else:
            i="m_origin_"+sha256(original.encode()).hexdigest()[:24]
            entry={"id":i,"component_id":original,"local_point":[0.,0.,0.]}
            if i in inv and inv[i]!=entry:raise MechanismCompileError("Canonical origin ID collision")
            if i not in inv:
                inv[i]=entry
                new.append({**entry,"functional_role":"Component coordinate origin (not an inferred physical contact)","justification":"Exact component-ID reference resolved to measured local frame origin; no mesh change."})
        r[k]=i
        changes.append({"relationship_id":r["id"],"field":k,"from_component_id":original,"to_anchor_id":i,"local_point":[0.,0.,0.],"basis":"exact_component_id_to_coordinate_origin"})
        return True
    # Named anchors retain precedence. Only fields with an explicit geometric
    # point meaning accept a component origin; never infer flow waypoint names.
    for r in raw["relationships"]:
        if r["kind"]=="prismatic_slider":
            resolve(r,"guide_anchor_id");resolve(r,"moving_anchor_id")
        elif r["kind"] in ("pin_joint","revolute_joint"):
            changed_a=resolve(r,"anchor_a_id");changed_b=resolve(r,"anchor_b_id")
            if changed_a or changed_b:
                a,b=inv.get(r["anchor_a_id"]),inv.get(r["anchor_b_id"])
                if a is not None and b is not None:
                    x,y=world(a),world(b)
                    if x is None or y is None or math.dist(x,y)>1e-7:
                        import json
                        raise MechanismCompileError(json.dumps({"relationship_id":r["id"],"field":"anchor_pair","reason":"Component origin is not a coincident physical bearing; explicitly identify or request the actual joint interface","measured_origin_joint_gap":None if x is None or y is None else math.dist(x,y),"normalizations":changes},ensure_ascii=False))
    return MechanismGraph.model_validate(raw),list(inv.values()),{"normalizations":changes,"new_anchors":new}

def infer_body_roles(declaration,anchors,parents):
    """Classify writer roles before lowering. The compatibility list cannot
    override a guide, actuator, deformation, or structural reference.
    Two distinct endpoint joints on an unactuated/unguided body are the
    supported rigid point-network case, not a general rigid-body DOF solver.
    """
    d=declaration if isinstance(declaration,MechanismGraph) else MechanismGraph.model_validate(declaration)
    inv={a["id"]:a for a in anchors}
    incid=defaultdict(list);by_body=defaultdict(list);guide_refs=defaultdict(list)
    for r in d.relationships:
        if isinstance(r,PassiveJoint):
            for k,l in ((r.anchor_a_id,r.anchor_b_id),(r.anchor_b_id,r.anchor_a_id)):
                a,b=inv.get(k),inv.get(l)
                if a is not None and b is not None and a["component_id"]!=b["component_id"]:
                    incid[a["component_id"]].append({"relationship_id":r.id,"local_anchor_id":k,"external_anchor_id":l,"external_owner":b["component_id"]})
        else:
            by_body[r.component_id].append(r)
            if isinstance(r,PrismaticSlider) and r.guide_anchor_id in inv:
                guide_refs[inv[r.guide_anchor_id]["component_id"]].append(r.id)
    def ancestor_of(a,b):
        visited=set()
        while b in parents and parents[b] is not None and b not in visited:
            visited.add(b);b=parents[b]
            if a==b:return True
        return False
    rows={}
    for body,parent in sorted(parents.items()):
        rs=by_body[body];js=incid[body]
        actuator=[r.id for r in rs if isinstance(r,(RotaryActuator,LinearActuator))]
        guide=[r.id for r in rs if isinstance(r,PrismaticSlider)]
        prescribed=[r.id for r in rs if isinstance(r,(ContinuousStageMotion,PrescribedMotion,TransportPath))]
        deform=[r.id for r in rs if isinstance(r,(ElasticMember,DeformationField))]
        local_ids={x["local_anchor_id"] for x in js}
        other_owners={x["external_owner"] for x in js}
        # An unactuated ancestor of an incident body is a structural frame
        # in the existing transform hierarchy; never turn that frame into
        # a moving link from the number of mounted joint observations.
        structural=any(ancestor_of(body,x) for x in other_owners)
        if actuator:role="actuated_body"
        elif guide:role="guided_follower"
        elif prescribed:role="prescribed_motion_body"
        elif deform:role="deformation_body"
        elif structural:role="static_frame" if parent is None else "inherited_frame"
        elif len(js)==2 and len(local_ids)==2 and len(other_owners)==2:role="solved_passive_rigid_link"
        elif len(js)>=2:role="unresolved_multi_joint_body"
        elif guide_refs[body]:role="static_frame" if parent is None else "guide_reference_frame"
        else:role="static_frame" if parent is None else "inherited_frame"
        rows[body]={"role":role,"parent_id":parent,"incident_joints":js,"actuator_ids":actuator,"slider_ids":guide,"prescribed_motion_ids":prescribed,"deformation_ids":deform,"guide_reference_for":guide_refs[body],"structural_ancestor":structural,
            "basis":"declared_relationships_and_assembled_hierarchy"}
    inferred={b for b,v in rows.items() if v["role"]=="solved_passive_rigid_link"}
    hint=set(d.passive_rigid_body_ids)
    return {"bodies":rows,"inferred_passive_rigid_body_ids":sorted(inferred),"legacy_hint":list(d.passive_rigid_body_ids),
        "ignored_hint_ids":sorted(hint-inferred),"inferred_without_hint":sorted(inferred-hint),
        "unresolved_multi_joint_body_ids":sorted(b for b,v in rows.items() if v["role"]=="unresolved_multi_joint_body"),
        "limits":"One or zero unactuated pin connections do not establish an independent moving body; static/inherited frame roles describe the supported assembly convention, not a proof of physical ground. Multi-pin ground without hierarchy or explicit actuation may remain ambiguous."}

def compile_relationships(declaration,anchors,parents,frames):
    """Compile canonical relationships without mutating the declaration or geometry."""
    d,anchors,origin_report=normalize_component_origin_refs(declaration,anchors,parents,frames)
    role_report=infer_body_roles(d,anchors,parents)
    inventory={a["id"]:a for a in anchors}
    states={s.id:s for s in [*d.state_variables,*d.governing_equations]}
    frame_map={f["id"]:f["matrix_world"] for f in frames if "matrix_world" in f}
    constraints=[];events=[];telemetry=[];mapping=defaultdict(list);pairs=defaultdict(list)
    generated_states=[];joint_records=[];passive_bodies=set(role_report["inferred_passive_rigid_body_ids"])
    used=set(states)|{r.id for r in d.relationships}
    def fail(r,field,msg,allowed=()):
        import json
        raise MechanismCompileError(json.dumps({"relationship_id":r,"field":field,"reason":msg,"allowed_ids":sorted(allowed)},ensure_ascii=False))
    def fresh(label):
        # Stable across ordering and candidate repair; no AI-generated execution IDs.
        v="m_"+sha256(label.encode()).hexdigest()[:24]
        while v in used:v="m_"+sha256(v.encode()).hexdigest()[:24]
        used.add(v);return v
    def anchor(r,i,owner=None,external=None):
        a=inventory.get(i)
        allowed=[k for k,v in inventory.items() if (owner is None or v["component_id"]==owner) and (external is None or v["component_id"]!=external)]
        if a is None or i not in allowed:fail(r,"anchor_id",f"Canonical anchor {i!r} missing or wrong owner",allowed)
        return a
    def state(r,i):
        if i not in states:fail(r,"state_id",f"Unknown state {i!r}",states)
        return states[i]
    def emit(r,i,target,kind,params):
        constraints.append({"id":i,"target_component_id":target,"type":kind,"params":params})
        for rid in ([r] if isinstance(r,str) else r):mapping[rid].append(i)
        return constraints[-1]
    def event(r,i,effect,params,intervals,space,state_id):
        if space=="state_variable":state(r.id,state_id)
        item={"id":i,"target_component_id":r.component_id,"effect":effect,"effect_params":params,
              "active_intervals":intervals,"coordinate_space":space}
        if space=="state_variable":item["state_var_id"]=state_id
        events.append(item);mapping[r.id].append(i)
    def measure(metric,i,description):telemetry.append({"metric":metric,"source_id":i,"expected_behavior":description})
    def span(r,target,body_a,body_b,other_a,other_b,stretch,i,ids):
        a=anchor(r,body_a,owner=target);b=anchor(r,body_b,owner=target)
        x=anchor(r,other_a,external=target);y=anchor(r,other_b,external=target)
        if x["component_id"]==y["component_id"]:fail(r,"external_owners","Two-anchor runtime requires distinct external component owners")
        if math.dist(a["local_point"],b["local_point"])<=1e-12:fail(r,"body_endpoints","Distinct nonzero body-local span required")
        c=emit(ids,i,target,"two_anchor_connection",{"anchor_a_id":other_a,"anchor_b_id":other_b,
            "local_endpoint_a":a["local_point"],"local_endpoint_b":b["local_point"],"stretch_mode":stretch})
        measure("joint_separation",i,"Measure both external joint closures")
        measure("link_length_variance",i,"Measure rigid length preservation or declared elastic variation")
        return c
    def world(a):
        m=frame_map.get(a["component_id"])
        if m is None:return None
        q=a["local_point"]
        return [sum(m[4*k+i]*q[k] for k in range(3))+m[12+i] for i in range(3)]
    def dot(a,b):return sum(x*y for x,y in zip(a,b))
    def unit(v):return [x/math.hypot(*v) for x in v]
    def world_axis(slider):
        axis=list(slider.axis)
        if slider.axis_space=="origin_local":
            m=frame_map.get(inventory[slider.guide_anchor_id]["component_id"])
            if m is None:return None
            axis=[sum(m[4*k+i]*axis[k] for k in range(3)) for i in range(3)]
        return unit(axis) if math.hypot(*axis)>1e-12 else None
    # Detect malformed physical topology before aggregating its incidence
    # into roles; reverse-duplicate pins must retain their exact diagnostic.
    physical_pairs=set()
    for r in d.relationships:
        if not isinstance(r,PassiveJoint):continue
        a=anchor(r.id,r.anchor_a_id);b=anchor(r.id,r.anchor_b_id)
        if a["component_id"]==b["component_id"]:fail(r.id,"anchor_owners","Passive joint requires distinct body owners")
        key=tuple(sorted((r.anchor_a_id,r.anchor_b_id)))
        if key in physical_pairs:fail(r.id,"anchor_pair","Declare each physical joint once; reverse duplicate is not a second joint")
        physical_pairs.add(key)
    if role_report["unresolved_multi_joint_body_ids"]:
        fail("mechanism","joint_incidence","Unsupported multi-joint body: "+", ".join(role_report["unresolved_multi_joint_body_ids"])+"; need distinct canonical endpoints and a supported kinematic role, not a legacy hint")
    for body,row in role_report["bodies"].items():
        if row["slider_ids"] and row["prescribed_motion_ids"]:
            fail(body,"pose_writers","Guided body has separate prescribed transform(s) "+", ".join(row["prescribed_motion_ids"])+"; use one linear_actuator through the slider or a passive solved guide, not competing pose writers")
    sliders={r.id:r for r in d.relationships if isinstance(r,PrismaticSlider)}
    linear_by_slider={}
    for r in d.relationships:
        if not isinstance(r,LinearActuator):continue
        slider=sliders.get(r.slider_id)
        if slider is None or slider.component_id!=r.component_id:fail(r.id,"slider_id","Linear actuator must drive a declared slider on the same component",sliders)
        if r.slider_id in linear_by_slider:fail(r.id,"slider_id","Multiple actuators on one prismatic guide")
        linear_by_slider[r.slider_id]=r
    seen_pairs=set()
    for r in d.relationships:
        if isinstance(r,PassiveJoint):
            a=anchor(r.id,r.anchor_a_id);b=anchor(r.id,r.anchor_b_id)
            oa,ob=a["component_id"],b["component_id"]
            if oa==ob:fail(r.id,"anchor_owners","Passive joint requires distinct body owners")
            key=tuple(sorted((r.anchor_a_id,r.anchor_b_id)))
            if key in seen_pairs:fail(r.id,"anchor_pair","Declare each physical joint once; reverse duplicate is not a second joint")
            seen_pairs.add(key)
            joint_records.append((r,oa,ob))
            if oa in passive_bodies:pairs[oa].append((r,r.anchor_a_id,r.anchor_b_id))
            if ob in passive_bodies:pairs[ob].append((r,r.anchor_b_id,r.anchor_a_id))
            continue
        target=r.component_id
        if target not in parents:fail(r.id,"component_id","Unknown component",parents)
        if target in passive_bodies and isinstance(r,(RotaryActuator,LinearActuator,PrismaticSlider,ElasticMember,ContinuousStageMotion,PrescribedMotion)):
            fail(r.id,"component_id","Passive rigid body has a separate pose writer; declare actuation or passive pin solving, not both")
        if isinstance(r,RotaryActuator):
            s=state(r.id,r.angle_state_id)
            if r.pivot_anchor_id is not None:
                a=anchor(r.id,r.pivot_anchor_id,owner=target)
                if math.hypot(*a["local_point"])>1e-8:fail(r.id,"pivot_anchor_id","This runtime rotates about the component-local origin; declare the correct spatial pivot first")
            radians=r.angle_per_state_unit*(math.pi/180 if r.angle_unit=="deg" else 1)
            # The existing runtime automatically converts a 'deg' state.
            ratio=radians/(math.pi/180 if s.unit=="deg" else 1)
            emit(r.id,r.id,target,"driven_rotation",{"state_var_id":s.id,"axis":r.axis_local,"ratio":ratio,"offset":r.offset_rad})
            measure("angular_displacement",r.id,"Measure commanded and observed angular travel")
        elif isinstance(r,PrismaticSlider):
            anchor(r.id,r.guide_anchor_id);anchor(r.id,r.moving_anchor_id,owner=target)
            p={"guide_origin":r.guide_anchor_id,"target_anchor_id":r.moving_anchor_id,"guide_axis":r.axis,"guide_space":r.axis_space}
            actuator=linear_by_slider.get(r.id)
            if actuator is None:
                p["mode"]="closed_loop"
                emit(r.id,r.id,target,"guided_translation",p)
            else:
                for i in actuator.inputs:state(actuator.id,i)
                offset=0.
                if actuator.reference=="assembled_rest":
                    o=world(inventory[r.guide_anchor_id]);tip=world(inventory[r.moving_anchor_id]);axis=world_axis(r)
                    if any(x is None for x in (o,tip,axis)):fail(actuator.id,"reference","Measured assembled rest frames are required for rest-relative linear motion")
                    delta=[tip[i]-o[i] for i in range(3)];offset=dot(delta,axis)
                    perpendicular=math.hypot(*(delta[i]-offset*axis[i] for i in range(3)))
                    if perpendicular>1e-7:fail(actuator.id,"reference","Assembled moving anchor is off its guide; reconcile the geometry or declare a justified guide-origin displacement")
                sid=fresh("linear_displacement:"+actuator.id)
                derived=DerivedState(id=sid,unit="scene_length",inputs=actuator.inputs,expression=actuator.expression)
                generated_states.append(derived);states[sid]=derived
                p.update(mode="direct_state",state_var_id=sid,amplitude=1.,offset=offset)
                emit([r.id,actuator.id],r.id,target,"guided_translation",p)
                mapping[actuator.id].append(sid)
            measure("axis_deviation",r.id,"Follower remains on declared guide")
        elif isinstance(r,LinearActuator):
            # Its displacement was compiled through its declared prismatic
            # guide, independent of declaration order. No second writer.
            continue
        elif isinstance(r,ElasticMember):
            span(r.id,target,r.body_end_a,r.body_end_b,r.support_end_a,r.support_end_b,"elastic",r.id,[r.id])
        elif isinstance(r,ContinuousStageMotion):
            event(r,r.id,"custom_property",{"property":r.channel,"inactive_value":r.rest_value,"active_value":r.active_value,"easing":"smoothstep_pulse"},r.active_intervals,r.coordinate_space,r.state_id)
            measure("event_activation_count",r.id,"Measure the continuous stage motion window")
        elif isinstance(r,PrescribedMotion):
            for i in r.inputs:state(r.id,i)
            emit(r.id,r.id,target,"custom_expression",{"inputs":r.inputs,"target_property":r.channel,"expression":r.expression})
        elif isinstance(r,DeformationField):
            for i in r.inputs:state(r.id,i)
            emit(r.id,r.id,target,"spatial_expression",{"inputs":r.inputs,"expression":r.expression,"displacement_axis":r.displacement_axis,"max_displacement":r.max_displacement})
        elif isinstance(r,TransportPath):
            for i in r.waypoint_anchor_ids:anchor(r.id,i)
            if len(set(r.waypoint_anchor_ids))<2:fail(r.id,"waypoint_anchor_ids","Transport needs two distinct canonical waypoints")
            state(r.id,r.state_id)
            emit(r.id,r.id,target,"directed_transport",{"waypoint_anchor_ids":r.waypoint_anchor_ids,"state_var_id":r.state_id,"flow_rate":r.rate,"rate_unit":r.rate_unit})
            if r.active_intervals:
                event(r,fresh("gate:"+r.id),"particle_flow",{"transport_id":r.id},r.active_intervals,r.coordinate_space,r.state_id)
        elif isinstance(r,VisualIndicator):
            effect="visibility_toggle" if r.appearance=="visibility" else "emissive_pulse"
            params={"active":True,"inactive":False} if r.appearance=="visibility" else {"color":r.color,"intensity":r.intensity}
            event(r,r.id,effect,params,r.active_intervals,r.coordinate_space,r.state_id)
    # Two physical joints become ONE rigid pose writer, plus independent
    # observation-only closure measurements. Never use a bridge's own endpoint
    # as an external target, and never delete the individual joint identities.
    for target in sorted(passive_bodies):
        js=sorted(pairs[target],key=lambda x:x[0].id)
        if len(js)!=2:fail(target,"passive_rigid_body_ids",f"Supported rigid member requires exactly two distinct endpoint joints; found {len(js)}")
        (a,la,ea),(b,lb,eb)=js
        span(a.id,target,la,lb,ea,eb,"rigid",fresh("rigid:"+target),[a.id,b.id])
    # Observe each physical joint once even if shared by two passive members.
    for r,oa,ob in joint_records:
        target=oa if oa in passive_bodies or ob not in passive_bodies else ob
        emit(r.id,r.id,target,"fixed_distance",{"anchor_a_id":r.anchor_a_id,"anchor_b_id":r.anchor_b_id,"distance":0,"mode":"observe"})
        measure("joint_separation",r.id,"Physical joint positional coincidence; full spatial hinge orientation not solved")
    # Find connected components of *passive* bodies. Prescribed motion
    # writers are upstream. Each compatible connected point network is grouped.
    bridges={c["target_component_id"]:c for c in constraints if c["type"]=="two_anchor_connection" and c["params"]["stretch_mode"]=="rigid"}
    guides={c["target_component_id"]:c for c in constraints if c["type"]=="guided_translation" and c["params"]["mode"]=="closed_loop"}
    passive={**bridges,**guides}
    if len(passive)!=len(bridges)+len(guides):fail("mechanism","writers","A passive rigid member cannot simultaneously have a separate guide writer")
    neighbors={k:set() for k in passive}
    for owner,c in bridges.items():
        for k in ("anchor_a_id","anchor_b_id"):
            other=inventory[c["params"][k]]["component_id"]
            if other in passive:neighbors[owner].add(other);neighbors[other].add(owner)
    seen=set();groups=[]
    for root in sorted(passive):
        if root in seen:continue
        stack=[root];members=set()
        while stack:
            v=stack.pop()
            if v in members:continue
            members.add(v);stack.extend(neighbors[v])
        seen.update(members)
        bs=sorted(members&bridges.keys());gs=sorted(members&guides.keys())
        if not bs:fail(guides[root]["id"],"passive_slider","No rigid link connects this passive slider to a driven or fixed anchor")
        if len(bs)==1 and not gs:continue
        gid=fresh("network:"+",".join(sorted(members)))
        planes=[unit(p.world_normal) for p in d.motion_planes if members&set(p.component_ids)]
        planes.extend(unit(r.axis_world) for r,oa,ob in joint_records if isinstance(r,RevoluteJoint) and members&{oa,ob})
        if planes and any(abs(dot(planes[0],v))<1-1e-8 for v in planes[1:]):fail(gid,"motion_plane","Connected network has inconsistent declared planes")
        for owner in members:passive[owner]["params"]["loop_group"]=gid
        if planes:bridges[bs[0]]["params"]["plane_normal"]=planes[0]
        for owner in gs:
            p=guides[owner]["params"]
            if inventory[p["guide_origin"]]["component_id"] in members:fail(guides[owner]["id"],"guide_anchor_id","Guide reference must be upstream of its coupled group")
        # An exact simple link/slider assembly has an analytic branch seed.
        # Derive it from the measured rest pose, never ask the AI for a seed.
        seed_report=None
        if len(bs)==len(gs)==1:
            b=bridges[bs[0]];p=b["params"];g=guides[gs[0]]["params"];tip=g["target_anchor_id"]
            if tip in (p["anchor_a_id"],p["anchor_b_id"]):
                driver=p["anchor_b_id"] if p["anchor_a_id"]==tip else p["anchor_a_id"]
                o=world(inventory[g["guide_origin"]]);t=world(inventory[tip]);q=world(inventory[driver])
                aa=world({"component_id":bs[0],"local_point":p["local_endpoint_a"]})
                bb=world({"component_id":bs[0],"local_point":p["local_endpoint_b"]})
                axis=list(g["guide_axis"])
                if g["guide_space"]=="origin_local":
                    m=frame_map.get(inventory[g["guide_origin"]]["component_id"])
                    axis=[sum(m[4*k+i]*axis[k] for k in range(3)) for i in range(3)] if m is not None else None
                if all(x is not None for x in (o,t,q,aa,bb,axis)) and math.hypot(*axis)>1e-12:
                    side=dot([t[i]-q[i] for i in range(3)],unit(axis));length=math.dist(aa,bb)
                    if abs(side)>1e-8 and length>1e-10:
                        seed={"driver_anchor_id":driver,"link_length":length,"branch":1 if side>0 else -1}
                        g["projection_seed"]=seed;seed_report=seed
        groups.append({"id":gid,"components":sorted(members),"members":sorted(passive[v]["id"] for v in members),"plane_normal":planes[0] if planes else None,"derived_projection_seed":seed_report})
    model=PhysicalBehaviorModel.model_validate({"state_variables":[s.model_dump(mode="json") for s in d.state_variables],
      "derived_state_variables":[s.model_dump(mode="json") for s in [*d.governing_equations,*generated_states]],"duration_seconds":d.duration_seconds,"clock_mode":d.clock_mode,
      "anchors":list(inventory.values()),"constraints":constraints,"events":events,"telemetry_targets":telemetry})
    diagnostics=behavior_diagnostics(model,parents,parents)
    if diagnostics["executable_physics_errors"] or diagnostics["dependency_error"] or diagnostics["conflicting_channel_writers"]:
        import json
        raise MechanismCompileError(json.dumps({"executable_physics_errors":diagnostics["executable_physics_errors"],"dependency_error":diagnostics["dependency_error"],
            "conflicting_channel_writers":diagnostics["conflicting_channel_writers"]},ensure_ascii=False))
    ir=compile_behavior(model,parents,parents)
    return model,ir,{"relationship_to_runtime":{k:sorted(v) for k,v in sorted(mapping.items())},
        "automatic_coupled_groups":groups,"compiled_execution_order":ir["execution_order"],"diagnostics":diagnostics,
        "passive_joint_ids":[r.id for r,_,_ in joint_records],"passive_rigid_body_ids":sorted(passive_bodies),
        "body_role_inference":role_report,"component_origin_resolution":origin_report,
        "actuator_ids":[r.id for r in d.relationships if isinstance(r,(RotaryActuator,LinearActuator))],
        "scientific_verification":"not_performed","limits":"Point-network kinematics and explicit prescribed equations; not a general dynamics, fluid or implicit equation solver."}

def compile_mechanism(declaration,graph,frames):
    """Reconcile explicitly requested spatial interfaces, then lower the graph."""
    skeleton=BehaviorProposal(state_variables=declaration.state_variables,derived_state_variables=declaration.governing_equations,
        duration_seconds=declaration.duration_seconds,clock_mode=declaration.clock_mode,constraints=[],events=[],telemetry_targets=[],
        proposed_spatial_interfaces=declaration.proposed_spatial_interfaces)
    projected,_,reconciliation=reconcile(graph,skeleton,frames)
    model,ir,report=compile_relationships(declaration,anchor_inventory(projected),{p.id:p.parent_id for p in projected.parts},frames)
    # Materialize only exact origin aliases as explicit, deterministic spatial
    # requests, so the later canonical reconciliation cannot discard them.
    requests=declaration.proposed_spatial_interfaces.model_dump(mode="json")
    requests["new_anchors"].extend(report["component_origin_resolution"]["new_anchors"])
    proposal=BehaviorProposal.model_validate({**model.model_dump(mode="json"),"proposed_spatial_interfaces":requests})
    report["spatial_reconciliation"]=reconciliation
    report["non_executable_equation_annotations"]=[x.model_dump(mode="json") for x in declaration.equation_annotations]
    report["annotation_verification"]="not_performed"
    return proposal,ir,report

def audit_mechanism_declaration(declaration,graph,frames,tolerance=1e-7):
    """Collect independent schema, reference, topology and rest-pose issues.
    Non-mutating diagnostic pass, not proof of nonlinear dynamic feasibility.
    """
    import json
    import numpy as np
    from .spatial_interfaces import matrix,point
    findings=[]
    def add(code,ids,detail,severity="error",**evidence):
        findings.append({"code":code,"relationship_ids":list(dict.fromkeys(ids)),
                         "severity":severity,"detail":detail,"evidence":evidence})
    raw=declaration.model_dump(mode="json") if isinstance(declaration,MechanismGraph) else declaration
    d=None
    try:d=MechanismGraph.model_validate(raw)
    except ValidationError as exc:
        for row in exc.errors(include_url=False,include_context=False,include_input=False):
            loc=list(row["loc"]);ids=[]
            if len(loc)>1 and loc[0]=="relationships" and isinstance(loc[1],int) and isinstance(raw,dict):
                items=raw.get("relationships",[])
                if isinstance(items,list) and loc[1]<len(items) and isinstance(items[loc[1]],dict):ids=[str(items[loc[1]].get("id",loc[1]))]
            add("schema_error",ids,row["msg"],location=loc)
    raw=raw if isinstance(raw,dict) else {}
    if d is None:
        rs=[]
        for item in raw.get("relationships",[]) if isinstance(raw.get("relationships"),list) else []:
            try:rs.append(TypeAdapter(Relation).validate_python(item))
            except ValidationError:pass
        states={x.get("id") for k in ("state_variables","governing_equations") for x in (raw.get(k,[]) if isinstance(raw.get(k),list) else []) if isinstance(x,dict) and isinstance(x.get("id"),str)}
    else:
        rs=d.relationships;states={s.id for s in [*d.state_variables,*d.governing_equations]}
    projected=graph
    try:
        interfaces=d.proposed_spatial_interfaces if d is not None else SpatialInterfaces.model_validate(raw.get("proposed_spatial_interfaces",{}))
        skeleton=BehaviorProposal(state_variables=[StateVariable(id="audit_phase",unit="normalized",domain=(0,1),rate_per_second=1,cyclic=False)],constraints=[],events=[],telemetry_targets=[],proposed_spatial_interfaces=interfaces)
        projected,_,reconciliation=reconcile(graph,skeleton,frames)
        for row in reconciliation["requests"]:
            if not row["applied"] and row["status"]!="already_present_idempotent":
                add("unapplied_spatial_request",[],row.get("reason","Unapplied spatial request"),request=row)
    except (ValueError,KeyError,TypeError) as exc:add("spatial_reconciliation_error",[],str(exc))
    parents={p.id:p.parent_id for p in projected.parts}
    inv={a["id"]:a for a in anchor_inventory(projected)}
    fm={f["id"]:f for f in frames if "matrix_world" in f}
    matrices={}
    for owner,frame in fm.items():
        try:matrices[owner]=matrix(frame)
        except (ValueError,KeyError,TypeError) as exc:add("invalid_rest_frame",[],str(exc),"review",component_id=owner)
    def ref(r,field,i,owner=None,waypoint=False):
        a=inv.get(i)
        if a is None and i in parents:
            if waypoint:add("component_waypoint_reference",[r.id],"Explicitly name the physical transport waypoint; a bare component ID is not a flow anchor.",field=field,reference=i)
            if i in matrices:a={"id":i,"component_id":i,"local_point":[0.,0.,0.]}
        if a is None:add("missing_anchor",[r.id],"Unresolved canonical anchor.",field=field,reference=i,allowed_ids=sorted(inv))
        elif owner is not None and a["component_id"]!=owner:add("anchor_owner_mismatch",[r.id],"Anchor belongs to a different body.",field=field,reference=i,actual_owner=a["component_id"],expected_owner=owner)
        return a
    def world(a):
        if a is None or a["component_id"] not in matrices:return None
        return point(matrices[a["component_id"]],a["local_point"])
    def direction(owner,v):
        if owner not in matrices:return None
        q=matrices[owner][:3,:3]@np.asarray(v,dtype=float);n=np.linalg.norm(q)
        return q/n if n>1e-12 else None
    def ancestor(a,b):
        visited=set()
        while b in parents and parents[b] is not None and b not in visited:
            visited.add(b);b=parents[b]
            if b==a:return True
        return False
    joints=defaultdict(list);pairs={};rotaries=defaultdict(list);sliders=defaultdict(list);linear=defaultdict(list)
    writers=defaultdict(list);guides={}
    for r in rs:
        if isinstance(r,PassiveJoint):
            x=ref(r,"anchor_a_id",r.anchor_a_id);y=ref(r,"anchor_b_id",r.anchor_b_id)
            if x is None or y is None:continue
            oa,ob=x["component_id"],y["component_id"]
            if oa==ob:
                add("same_body_joint",[r.id],"Physical joint endpoints have the same owner.",component_id=oa);continue
            key=tuple(sorted((r.anchor_a_id,r.anchor_b_id)))
            if key in pairs:add("duplicate_joint",[pairs[key],r.id],"Physical endpoint pair declared more than once.",anchor_ids=list(key))
            pairs[key]=r.id
            joints[oa].append((r,x,y));joints[ob].append((r,y,x))
            p,q=world(x),world(y)
            if p is None or q is None:add("missing_rest_frame",[r.id],"Joint rest measurement unavailable.","review",owners=[oa,ob])
            else:
                gap=math.dist(p,q)
                if gap>tolerance:add("rest_joint_gap",[r.id],"Joint points are separated in the assembled rest pose.","review",gap=gap,tolerance=tolerance,anchor_ids=[r.anchor_a_id,r.anchor_b_id],world_points=[p,q])
            continue
        target=r.component_id
        if target not in parents:add("missing_component",[r.id],"Unknown relationship target.",component_id=target)
        elif target not in matrices:add("missing_rest_frame",[r.id],"Target rest frame unavailable.","review",component_id=target)
        refs=[]
        if isinstance(r,RotaryActuator):
            rotaries[target].append(r);writers[target].append((r.id,"rotation"));refs.append(r.angle_state_id)
            if r.pivot_anchor_id is not None:
                p=ref(r,"pivot_anchor_id",r.pivot_anchor_id,target)
                if p is not None and math.hypot(*p["local_point"])>tolerance:add("non_origin_actuator_pivot",[r.id],"Rotary backend rotates about its component origin.",local_point=p["local_point"])
        elif isinstance(r,PrismaticSlider):
            sliders[target].append(r);writers[target].append((r.id,"position"))
            o=ref(r,"guide_anchor_id",r.guide_anchor_id);tip=ref(r,"moving_anchor_id",r.moving_anchor_id,target)
            axis=direction(o["component_id"],r.axis) if o is not None and r.axis_space=="origin_local" else np.asarray(r.axis,dtype=float)/math.hypot(*r.axis) if r.axis_space=="world" else None
            guides[r.id]=(o,tip,axis)
            if o is not None and (o["component_id"]==target or ancestor(target,o["component_id"])):add("moving_guide_reference",[r.id],"Guide belongs to follower or its descendant.",guide_owner=o["component_id"],target=target)
            if o is not None and tip is not None and axis is not None:
                p,q=world(o),world(tip)
                if p is not None and q is not None:
                    delta=np.asarray(q)-np.asarray(p);gap=float(np.linalg.norm(delta-axis*np.dot(delta,axis)))
                    if gap>tolerance:add("rest_guide_offset",[r.id],"Assembled moving anchor is off the guide axis.","review",perpendicular_gap=gap,tolerance=tolerance)
        elif isinstance(r,LinearActuator):
            linear[target].append(r);refs.extend(r.inputs)
            if not any(isinstance(s,PrismaticSlider) and s.id==r.slider_id and s.component_id==target for s in rs):add("invalid_linear_slider",[r.id],"Actuator must reference a guide on the same body.",slider_id=r.slider_id)
        elif isinstance(r,ElasticMember):
            writers[target].append((r.id,"pose"))
            for k in ("body_end_a","body_end_b","support_end_a","support_end_b"):ref(r,k,getattr(r,k),target if k.startswith("body_") else None)
        elif isinstance(r,ContinuousStageMotion):
            writers[target].append((r.id,r.channel))
            if r.state_id is not None:refs.append(r.state_id)
            if target in matrices and r.channel.startswith("position."):
                parent=parents.get(target);p=matrices[target];local=np.linalg.inv(matrices[parent])@p if parent in matrices else p if parent is None else None
                if local is not None:
                    observed=float(local["xyz".index(r.channel[-1]),3])
                    if abs(observed-r.rest_value)>tolerance:add("stage_rest_mismatch",[r.id],"Inactive command differs from assembled parent-local rest position.","review",channel=r.channel,declared_rest=r.rest_value,assembled_rest=observed,delta=observed-r.rest_value)
        elif isinstance(r,PrescribedMotion):
            writers[target].append((r.id,r.channel));refs.extend(r.inputs)
        elif isinstance(r,DeformationField):refs.extend(r.inputs)
        elif isinstance(r,TransportPath):
            writers[target].append((r.id,"position"));refs.append(r.state_id)
            for i,k in enumerate(r.waypoint_anchor_ids):ref(r,f"waypoint_anchor_ids[{i}]",k,waypoint=True)
            if len(set(r.waypoint_anchor_ids))<2:add("degenerate_transport",[r.id],"Transport requires distinct waypoint references.")
        elif isinstance(r,VisualIndicator) and r.state_id is not None:refs.append(r.state_id)
        for i in refs:
            if i not in states:add("missing_state",[r.id],"Unresolved state reference.",state_id=i)
    for body,rows in writers.items():
        for i,(a,x) in enumerate(rows):
            for b,y in rows[i+1:]:
                if x=="pose" or y=="pose" or x==y or x.startswith(y+".") or y.startswith(x+"."):add("competing_pose_writers",[a,b],"Overlapping transform writers.",component_id=body,channels=[x,y])
    for body,rows in linear.items():
        if len(rows)>1 and len({r.slider_id for r in rows})<len(rows):add("duplicate_linear_actuator",[r.id for r in rows],"Multiple actuators command the same guide.",component_id=body)
    # Independently inspect two-ended link incidence even when incorrect
    # parentage prevents the existing role classifier from recognizing it.
    for link,js in joints.items():
        if link in writers or len(js)!=2:continue
        (ja,la,ea),(jb,lb,eb)=js
        if la["id"]==lb["id"] or ea["component_id"]==eb["component_id"]:continue
        for left,right in ((ea["component_id"],eb["component_id"]),(eb["component_id"],ea["component_id"])):
            for driver in rotaries[left]:
                for slider in sliders[right]:
                    ids=[ja.id,jb.id,driver.id,slider.id]
                    if linear[right]:add("independent_linked_follower_actuation",ids+[r.id for r in linear[right]],"Independently prescribed slider in driven rigid-link network; closure compatibility unproven. Use a coupled passive guide or justify consistent multi-actuator motion.","review",link=link,follower=right)
                    _,_,axis=guides[slider.id];spin=direction(left,driver.axis_local)
                    if spin is not None and axis is not None:
                        alignment=abs(float(np.dot(spin,axis)))
                        if alignment>1-1e-7:add("parallel_planar_driver_guide",ids,"Parallel rotary and translation axes are incompatible with the supported planar link/slider stroke.",axis_alignment=alignment,link=link)
                    if ancestor(link,right) or ancestor(right,link) or ancestor(left,link) or ancestor(left,right):add("coupled_hierarchy_conflict",ids,"Independently solved bodies inherit another moving transform; verify stable reference and preserve world pose when reparenting.","review",parents={k:parents.get(k) for k in (left,link,right)})
    lowering={"status":"not_attempted_invalid_schema"}
    if d is not None:
        try:
            _,_,r=compile_mechanism(d,graph,frames)
            lowering={"status":"compiled","compiler_diagnostics":r["diagnostics"]}
        except (ValueError,KeyError,TypeError) as exc:
            try:detail=json.loads(str(exc))
            except (ValueError,TypeError):detail=str(exc)
            lowering={"status":"failed","detail":detail}
            add("lowering_error",[detail["relationship_id"]] if isinstance(detail,dict) and "relationship_id" in detail else [],"Deterministic lowering failed; independent findings above are retained.",compiler_error=detail)
    findings.sort(key=lambda x:(x["code"],x["relationship_ids"],json.dumps(x["evidence"],sort_keys=True)))
    return {"findings":findings,"error_count":sum(x["severity"]=="error" for x in findings),"review_count":sum(x["severity"]=="review" for x in findings),"lowering":lowering,
            "scope":"Independent schema, references, measured rest geometry, writer topology and supported planar link/guide checks; not exhaustive dynamics or runtime certification","scientific_verification":"not_performed"}

def scoped_declaration_change(previous,new,report,scope):
    """Graph-level repair preserves untouched relationships and state declarations."""
    implicated={i for ids in scope.get("ids",{}).values() for i in ids}
    mapping=report["relationship_to_runtime"]
    editable={r for r,ids in mapping.items() if implicated&set(ids)}
    old={r.id:r.model_dump(mode="json") for r in previous.relationships}
    now={r.id:r.model_dump(mode="json") for r in new.relationships}
    locked=[i for i,v in old.items() if i not in editable and now.get(i)!=v]
    prior_states={s.id:s.model_dump(mode="json") for s in [*previous.state_variables,*previous.governing_equations]}
    next_states={s.id:s.model_dump(mode="json") for s in [*new.state_variables,*new.governing_equations]}
    locked_states=[i for i,v in prior_states.items() if i not in implicated and next_states.get(i)!=v]
    removed_joints=[r.id for r in previous.relationships if isinstance(r,PassiveJoint) and (r.id not in now or now[r.id]["kind"] not in ("pin_joint","revolute_joint"))]
    if previous.equation_annotations!=new.equation_annotations:raise MechanismCompileError("Preserve source equation annotations during runtime-only repair")
    if locked or locked_states or removed_joints:
        raise MechanismCompileError(f"Preserve locked relationships {locked}, locked states {locked_states}, and physical joint identities {removed_joints}")
    return {"editable_relationship_ids":sorted(editable),"preserved_relationship_ids":sorted(set(old)-editable)}
