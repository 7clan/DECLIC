"""Source-declared physical relationships -> the existing deterministic behavior IR.

This is a data compiler, not a physics oracle. It never invents geometry,
joint locations, physical units, equations, or a mechanism-specific animation.
"""
from collections import defaultdict
from hashlib import sha256
import math
from typing import Annotated, Literal
from pydantic import Field, model_validator
from .physical_behavior import Id, StateVariable, DerivedState, Property, PhysicalBehaviorModel, Predicate, Interval, behavior_diagnostics, compile_behavior, nonzero
from .structural_scene3d import Strict, Vec, anchor_inventory
from .spatial_interfaces import SpatialInterfaces, BehaviorProposal, reconcile

NumericChannel=Literal["position.x","position.y","position.z","rotation.x","rotation.y","rotation.z","scale.x","scale.y","scale.z"]

class Relationship(Strict):
    id: Id
    component_id: Id
    source_note: str=Field(min_length=1,max_length=1500)

class RevoluteJoint(Relationship):
    kind: Literal["revolute_joint"]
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
    # A passive slider is solved by its connected rigid members.
    displacement_state_id: Id|None=None
    displacement_per_state_unit: float|None=None
    displacement_offset: float=0
    @model_validator(mode="after")
    def valid(self):
        nonzero(self.axis)
        if (self.displacement_state_id is None)!=(self.displacement_per_state_unit is None):raise ValueError("Prescribed slider requires state and displacement coefficient together")
        if self.displacement_state_id is None and self.displacement_offset!=0:raise ValueError("Passive slider displacement comes from its physical relationships")
        return self

class RigidLinkJoint(Relationship):
    kind: Literal["rigid_link_joint"]
    body_anchor_id: Id
    other_anchor_id: Id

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

Relation=Annotated[RevoluteJoint|PrismaticSlider|RigidLinkJoint|ElasticMember|ContinuousStageMotion|PrescribedMotion|DeformationField|TransportPath|VisualIndicator,Field(discriminator="kind")]

class MotionPlane(Strict):
    component_ids: list[Id]=Field(min_length=1,max_length=96)
    world_normal: Vec
    source_note: str=Field(min_length=1,max_length=1500)
    @model_validator(mode="after")
    def valid(self):nonzero(self.world_normal);return self

class MechanismGraph(Strict):
    state_variables: list[StateVariable]=Field(min_length=1,max_length=24)
    # Explicit assignments, not an implicit equation solver.
    governing_equations: list[DerivedState]=Field(default_factory=list,max_length=48)
    relationships: list[Relation]=Field(min_length=1,max_length=96)
    motion_planes: list[MotionPlane]=Field(default_factory=list,max_length=16)
    duration_seconds: float=Field(default=1,gt=0,le=3600)
    clock_mode: Literal["normalized_domain","physical_time"]="normalized_domain"
    proposed_spatial_interfaces: SpatialInterfaces=Field(default_factory=SpatialInterfaces)
    @model_validator(mode="after")
    def unique_ids(self):
        ids=[x.id for group in (self.state_variables,self.governing_equations,self.relationships) for x in group]
        if len(ids)!=len(set(ids)):raise ValueError("Mechanism relationship and state IDs must be unique")
        return self

class MechanismCompileError(ValueError):
    pass

def compile_relationships(declaration,anchors,parents,frames):
    """Compile canonical relationships without mutating the declaration or geometry."""
    d=declaration if isinstance(declaration,MechanismGraph) else MechanismGraph.model_validate(declaration)
    inventory={a["id"]:a for a in anchors}
    states={s.id:s for s in [*d.state_variables,*d.governing_equations]}
    frame_map={f["id"]:f["matrix_world"] for f in frames if "matrix_world" in f}
    constraints=[];events=[];telemetry=[];mapping=defaultdict(list);pairs=defaultdict(list)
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
    for r in d.relationships:
        target=r.component_id
        if target not in parents:fail(r.id,"component_id","Unknown component",parents)
        if isinstance(r,RevoluteJoint):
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
            if r.displacement_state_id is None:p["mode"]="closed_loop"
            else:
                state(r.id,r.displacement_state_id)
                p.update(mode="direct_state",state_var_id=r.displacement_state_id,amplitude=r.displacement_per_state_unit,offset=r.displacement_offset)
            emit(r.id,r.id,target,"guided_translation",p)
            measure("axis_deviation",r.id,"Follower remains on declared guide")
        elif isinstance(r,RigidLinkJoint):
            anchor(r.id,r.body_anchor_id,owner=target);anchor(r.id,r.other_anchor_id,external=target)
            pairs[target].append(r)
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
    for target,js in sorted(pairs.items()):
        js=sorted(js,key=lambda x:x.id)
        if len(js)!=2:fail(js[0].id,"rigid_link_joints",f"Supported rigid member {target} requires exactly two explicitly declared endpoint joints; found {len(js)}")
        a,b=js
        span(a.id,target,a.body_anchor_id,b.body_anchor_id,a.other_anchor_id,b.other_anchor_id,"rigid",fresh("rigid:"+target),[a.id,b.id])
        for j in js:
            emit(j.id,j.id,target,"fixed_distance",{"anchor_a_id":j.other_anchor_id,"anchor_b_id":j.body_anchor_id,"distance":0,"mode":"observe"})
            measure("joint_separation",j.id,"External pin coincidence")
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
    def world(a):
        m=frame_map.get(a["component_id"])
        if m is None:return None
        q=a["local_point"]
        return [sum(m[4*k+i]*q[k] for k in range(3))+m[12+i] for i in range(3)]
    def dot(a,b):return sum(x*y for x,y in zip(a,b))
    def unit(v):return [x/math.hypot(*v) for x in v]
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
      "derived_state_variables":[s.model_dump(mode="json") for s in d.governing_equations],"duration_seconds":d.duration_seconds,"clock_mode":d.clock_mode,
      "anchors":list(inventory.values()),"constraints":constraints,"events":events,"telemetry_targets":telemetry})
    diagnostics=behavior_diagnostics(model,parents,parents)
    if diagnostics["executable_physics_errors"] or diagnostics["dependency_error"] or diagnostics["conflicting_channel_writers"]:
        import json
        raise MechanismCompileError(json.dumps({"executable_physics_errors":diagnostics["executable_physics_errors"],"dependency_error":diagnostics["dependency_error"],
            "conflicting_channel_writers":diagnostics["conflicting_channel_writers"]},ensure_ascii=False))
    ir=compile_behavior(model,parents,parents)
    return model,ir,{"relationship_to_runtime":{k:sorted(v) for k,v in sorted(mapping.items())},
        "automatic_coupled_groups":groups,"compiled_execution_order":ir["execution_order"],"diagnostics":diagnostics,
        "scientific_verification":"not_performed","limits":"Point-network kinematics and explicit prescribed equations; not a general dynamics, fluid or implicit equation solver."}

def compile_mechanism(declaration,graph,frames):
    """Reconcile explicitly requested spatial interfaces, then lower the graph."""
    skeleton=BehaviorProposal(state_variables=declaration.state_variables,derived_state_variables=declaration.governing_equations,
        duration_seconds=declaration.duration_seconds,clock_mode=declaration.clock_mode,constraints=[],events=[],telemetry_targets=[],
        proposed_spatial_interfaces=declaration.proposed_spatial_interfaces)
    projected,_,reconciliation=reconcile(graph,skeleton,frames)
    model,ir,report=compile_relationships(declaration,anchor_inventory(projected),{p.id:p.parent_id for p in projected.parts},frames)
    proposal=BehaviorProposal.model_validate({**model.model_dump(mode="json"),"proposed_spatial_interfaces":declaration.proposed_spatial_interfaces.model_dump(mode="json")})
    report["spatial_reconciliation"]=reconciliation
    return proposal,ir,report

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
    removed_joints=[r.id for r in previous.relationships if isinstance(r,RigidLinkJoint) and (r.id not in now or now[r.id]["kind"]!="rigid_link_joint")]
    if locked or locked_states or removed_joints:
        raise MechanismCompileError(f"Preserve locked relationships {locked}, locked states {locked_states}, and physical joint identities {removed_joints}")
    return {"editable_relationship_ids":sorted(editable),"preserved_relationship_ids":sorted(set(old)-editable)}
