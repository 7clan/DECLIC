"""Data-only motion for locked AI-authored geometry.

Reuse the tested phase operators and renderer. Geometry modules remain AI
authored, but this stage cannot alter them or supply executable motion code.
Normalized phase describes a qualitative illustration, not measured dynamics.
"""
import hashlib,json
from typing import Annotated,Literal
from pydantic import BaseModel,ConfigDict,Field
from .physical_behavior import PhysicalBehaviorModel,PhaseHingeParams,PhaseTranslationParams,PhaseScaleParams,PhaseTransportParams,BridgeParams,SpatialExpressionParams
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
class Bridge(Strict):
    kind:Literal["bridge"]
    target:str
    params:BridgeParams
class Deformation(Strict):
    kind:Literal["deform"]
    target:str
    params:SpatialExpressionParams
class MarkerTransport(Strict):
    kind:Literal["marker_transport"]
    target:str=Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,39}$")
    params:PhaseTransportParams
    radius:float=Field(gt=0,le=2)
    color:str=Field(default="#d9a52c",pattern=r"^#[0-9a-fA-F]{6}$")
Action=Annotated[Hinge|Translate|Scale|MarkerTransport|Bridge|Deformation,Field(discriminator="kind")]
class ProposedWaypoint(Strict):
    id:str=Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,47}$")
    component_id:str
    local_point:tuple[float,float,float]
    justification:str=Field(min_length=8,max_length=600)

class MotionIntent(Strict):
    proposed_waypoints:list[ProposedWaypoint]=Field(default_factory=list,max_length=48)
    actions:list[Action]=Field(min_length=1,max_length=20)
    assumptions:list[str]=Field(default_factory=list,max_length=12)

def compile_code_motion(plan,graph,raw,measured_frames=None):
    intent=MotionIntent.model_validate(raw)
    parts={p.id:p for p in graph.parts}
    anchors={a.id:p.id for p in graph.parts for a in p.named_anchors}
    constraints=[];writers=set();markers=[]
    original_plan=plan;original_graph=graph
    plan_data=plan.model_dump(mode='json');graph_data=graph.model_dump(mode='json')
    # Anchor annotations do not modify any mesh, offset, hierarchy or pose.
    # Require an explicit local point and source/geometry justification.
    # A local bounding-box check is advisory, not proof of lumen membership.
    rows={p["id"]:p for p in graph_data["parts"]}
    frames={f["id"]:f for f in (measured_frames or []) if isinstance(f,dict) and "id" in f}
    referenced={k for a in intent.actions if isinstance(a,MarkerTransport) for k in a.params.waypoint_anchor_ids}
    waypoint_receipts=[];unused_waypoints=[]
    for w in intent.proposed_waypoints:
        # An unreferenced annotation has no executable effect. Keep it in the
        # audit, not in the locked graph; never change a selected route.
        if w.id not in referenced:
            unused_waypoints.append(w.model_dump(mode="json"))
            continue
        if w.id in anchors:
            existing=next((a for p in graph.parts if p.id==w.component_id for a in p.named_anchors if a.id==w.id),None)
            if existing is not None and existing.local_point==w.local_point:
                waypoint_receipts.append({"id":w.id,"component_id":w.component_id,"local_point":w.local_point,"status":"reused_identical_canonical_anchor","scientifically_verified":False})
                continue
            raise ValueError("Referenced waypoint conflicts with existing anchor: "+w.id)
        if w.component_id not in parts or parts[w.component_id].helper:raise ValueError("Waypoint owner must be existing physical geometry: "+w.component_id)
        if any(abs(x)>100 for x in w.local_point):raise ValueError("Waypoint outside supported coordinate range")
        row=rows[w.component_id]
        row["named_anchors"].append({"id":w.id,"local_point":w.local_point,"origin":"behavior_reconciled","functional_role":"illustrative tracer waypoint","justification":w.justification})
        anchors[w.id]=w.component_id
        bounds=frames.get(w.component_id,{}).get("local_bounds")
        within=None if not bounds else all(a-1e-7<=x<=b+1e-7 for a,x,b in zip(bounds["min"],w.local_point,bounds["max"]))
        waypoint_receipts.append({"id":w.id,"component_id":w.component_id,"local_point":w.local_point,"within_local_aabb":within,"justification":w.justification,"scientifically_verified":False})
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
        if getattr(a.params,"state_var_id",None) is not None:raise ValueError("Use shared normalized phase, not unbound state variables")
        if isinstance(a,MarkerTransport):
            for k in a.params.waypoint_anchor_ids:
                if k not in anchors or anchors[k]==a.target:raise ValueError("Transport requires existing named anchors on other bodies: "+k)
        if isinstance(a,Bridge):
            if a.params.stretch_mode!="rigid":raise ValueError("Elastic bridge requires a separate axial-deformation contract")
            for k in (a.params.anchor_a_id,a.params.anchor_b_id):
                if k not in anchors or anchors[k]==a.target:raise ValueError("Bridge requires external canonical anchors")
        elif isinstance(a,Deformation):
            if a.params.inputs!=["lesson_phase"]:raise ValueError("Deformation requires lesson_phase")
        elif all(k.value==a.params.keyframes[0].value for k in a.params.keyframes):raise ValueError("Constant action; leave fixed components without an action")
        constraints.append({"id":"motion"+str(i),"type":{"hinge":"phase_hinge","translate":"phase_translation","scale":"phase_scale","marker_transport":"phase_transport","bridge":"two_anchor_connection","deform":"spatial_expression"}[a.kind],"target_component_id":a.target,"params":a.params.model_dump(mode="json")})
    model=PhysicalBehaviorModel.model_validate({"state_variables":[{"id":"lesson_phase","unit":"1","domain":[0,1],"rate_per_second":1,"cyclic":False}],"constraints":constraints,"events":[],"telemetry_targets":[]})
    original=assemble_payload(original_plan,original_graph)
    plan=Blueprint.model_validate(plan_data);graph=Graph.model_validate(graph_data)
    lesson,binding=compile_lesson(plan,graph,model,{"tracks":{},"receipts":[]},[])
    prefix="return api.assembleGraph("
    before=json.loads(original["world_code"][len(prefix):-2]);after=json.loads(lesson["world_code"][len(prefix):-2])
    if before["parts"]!=[p for p in after["parts"] if p["id"] not in {m["id"] for m in markers}] or original["steps"]!=lesson["steps"] or after["motion_code"] or not after.get("behavior"):
        raise ValueError("Locked geometry or deterministic behavior invariant violated")
    audit={"geometry_sha256":hashlib.sha256(original_graph.model_dump_json().encode()).hexdigest(),"added_illustrative_tracers":markers,"proposed_waypoint_receipts":waypoint_receipts,"unused_waypoint_annotations":unused_waypoints,"geometry_definitions_preserved":True,"ai_executable_motion_code":False,"motion_mode":"typed_phase_operators","library_motion_enabled":True,"intent":intent.model_dump(mode="json"),"scientific_certification":False}
    return lesson,audit,model,binding,plan,graph


# The advertised tools must match the executable discriminated union. This is
# tested so a newly implemented operation cannot remain invisible to the planner.
MOTION_GUIDANCE={
    "hinge":"Rotate a rigid body about a source-supported local joint pivot and axis; radians.",
    "translate":"Parent-local translation offsets from the rest pose; use for rigid sliding, not bending.",
    "scale":"Positive scale factors about an explicit local pivot; use only for source-supported illustrative scaling, not arbitrary bending.",
    "marker_transport":"Create a new illustrative marker along canonical named anchors on existing physical parts. Never move a physical passage as material.",
    "bridge":"Keep a rigid link between two externally owned canonical anchors; supply local endpoints. Valid only when their separation remains compatible with the rigid length. Not a general loop solver.",
    "deform":"Continuous vertex displacement in mesh-local coordinates via a safe mathematical expression using lesson_phase and x,y,z, a displacement axis, and explicit maximum displacement. Use when the source requires changing shape; not a structural solver or automatically verified physics.",
}
def motion_capability_menu():
    mapping=MotionIntent.model_json_schema()["properties"]["actions"]["items"]["discriminator"]["mapping"]
    if set(mapping)!=set(MOTION_GUIDANCE):raise ValueError("Motion capability guidance and compiler schema disagree")
    return "\n".join(kind+": "+MOTION_GUIDANCE[kind] for kind in sorted(mapping))



def sampled_motion_keyframes(values,tolerance=1e-5,max_keys=32):
    """Compress 81 scalar or XYZ samples to existing linear keyframes.
    Preserve endpoints and explicitly report maximum interpolation error.
    """
    import math
    if len(values)!=81 or type(tolerance) not in (int,float) or not math.isfinite(tolerance) or tolerance<=0 or type(max_keys) is not int or not 2<=max_keys<=32:raise ValueError("Sampled trajectory contract")
    scalar=type(values[0]) in (int,float)
    rows=[[v] if scalar else v for v in values]
    if any(not isinstance(r,(list,tuple)) or len(r)!=(1 if scalar else 3) or any(type(v) not in (int,float) or not math.isfinite(v) for v in r) for r in rows):raise ValueError("Finite consistent trajectory samples required")
    keys=[0,80]
    while True:
        worst=0.;index=None
        for a,b in zip(keys,keys[1:]):
            for i in range(a+1,b):
                t=(i-a)/(b-a);error=math.dist(rows[i],[(1-t)*x+t*y for x,y in zip(rows[a],rows[b])])
                if error>worst:worst=error;index=i
        if worst<=tolerance:break
        if len(keys)>=max_keys:return {"status":"trajectory_exceeds_keyframe_budget","keyframes":None,"max_sample_error":worst,"key_count":len(keys)}
        keys.append(index);keys.sort()
    return {"status":"sampled_trajectory_within_tolerance","keyframes":[{"at":i/80,"value":rows[i][0] if scalar else list(rows[i])} for i in keys],"max_sample_error":worst,"key_count":len(keys),"scope":"81 samples only; interpolation between source samples unverified"}



def synchronized_motion_keyframes(tracks,tolerances,event_phases=(),max_keys=32):
    """Shared piecewise-linear time grid; each scalar/XYZ track has its own error budget.
    Required event phases are explicit sample indices. No generated motion code.
    """
    import math
    if not isinstance(tracks,dict) or not 1<=len(tracks)<=20 or set(tracks)!=set(tolerances) or type(max_keys) is not int or not 2<=max_keys<=32:raise ValueError("Synchronized motion contract")
    if any(type(i) is not int or not 0<=i<=80 for i in event_phases):raise ValueError("Explicit event sample index required")
    keys=sorted({0,80,*event_phases});data={};scalar={}
    for k,values in tracks.items():
        t=tolerances[k]
        if len(values)!=81 or type(t) not in (int,float) or not math.isfinite(t) or t<=0:raise ValueError("Track budget")
        scalar[k]=type(values[0]) in (int,float);rows=[[v] if scalar[k] else v for v in values]
        if any(not isinstance(r,(list,tuple)) or len(r)!=(1 if scalar[k] else 3) or any(type(v) not in (int,float) or not math.isfinite(v) for v in r) for r in rows):raise ValueError("Invalid track samples")
        data[k]=rows
    if len(keys)>max_keys:return {"status":"event_grid_exceeds_budget","tracks":None,"key_count":len(keys)}
    while True:
        errors={k:0. for k in tracks};worst=0.;index=None
        for a,b in zip(keys,keys[1:]):
            for i in range(a+1,b):
                t=(i-a)/(b-a)
                for k,rows in data.items():
                    e=math.dist(rows[i],[(1-t)*x+t*y for x,y in zip(rows[a],rows[b])]);errors[k]=max(errors[k],e)
                    if e/tolerances[k]>worst:worst=e/tolerances[k];index=i
        if worst<=1:break
        if len(keys)>=max_keys:return {"status":"synchronized_trajectory_exceeds_budget","tracks":None,"max_errors":errors,"key_count":len(keys)}
        keys.append(index);keys.sort()
    return {"status":"synchronized_trajectory_within_tolerance","tracks":{k:[{"at":i/80,"value":rows[i][0] if scalar[k] else list(rows[i])} for i in keys] for k,rows in data.items()},"max_errors":errors,"key_count":len(keys),"sample_indices":keys,"scope":"81 declared samples and event indices; between-sample physics unverified"}


def unwrap_sampled_angles(principal_angles,max_step_rad):
    """Unwrap adjacent measured principal angles with an explicit sampling bound.
    A full turn between samples is intrinsically unobservable; caller must justify the bound.
    """
    import math
    if len(principal_angles)!=81 or type(max_step_rad) not in (int,float) or not math.isfinite(max_step_rad) or not 0<max_step_rad<math.pi:raise ValueError("Explicit sub-pi angular sampling bound required")
    if any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>math.pi+1e-9 for v in principal_angles):raise ValueError("Finite principal angles required")
    out=[principal_angles[0]]
    for i,(a,b) in enumerate(zip(principal_angles,principal_angles[1:]),1):
        step=math.remainder(b-a,2*math.pi)
        if abs(step)>max_step_rad+1e-9:return {"status":"angular_sampling_bound_exceeded","angles":None,"first_unresolved_index":i}
        out.append(out[-1]+step)
    return {"status":"unwrapped_under_declared_sampling_bound","angles":out,"scope":"No inference of turns hidden between samples"}


def bind_solved_motion_tracks(solution,bindings,event_phases=()):
    """Convert dimension-checked solver output to typed translations or hinges.
    Explicit state-to-scene conversion; no invented scale, axis, or joint."""
    import math
    rows=solution.get("phases",[])
    if len(rows)!=81 or any(abs(r["phase"]-i/80)>1e-8 for i,r in enumerate(rows)) or not 1<=len(bindings)<=20:raise ValueError("Ordered sampled solver output required")
    tracks={};tolerances={};actions={}
    for b in bindings:
        k=b["target"];state=b["state"];factor=b["factor"];tol=b["tolerance"];axis=b["axis"]
        if k in actions or b["kind"] not in ("hinge","translate") or not str(b.get("evidence","")).strip() or type(factor) not in (int,float) or not math.isfinite(factor) or factor==0 or len(axis)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in axis) or math.hypot(*axis)<1e-12:raise ValueError("Explicit unique motion binding")
        u=[x/math.hypot(*axis) for x in axis];values=[r["values_si"][state] for r in rows]
        if not all(type(x) in (int,float) and math.isfinite(x) for x in values):raise ValueError("Nonfinite state")
        values=[(v-values[0])*factor for v in values]
        tracks[k]=values if b["kind"]=="hinge" else [[v*x for x in u] for v in values]
        tolerances[k]=tol;actions[k]={"kind":b["kind"],"target":k,"params":{"easing":"linear",**({"local_axis":u,"local_pivot":b["pivot"]} if b["kind"]=="hinge" else {})}}
    receipt=synchronized_motion_keyframes(tracks,tolerances,event_phases)
    if receipt["tracks"] is None:return {"status":receipt["status"],"actions":None,"trajectory":receipt}
    for k,a in actions.items():
        a["params"]["keyframes"]=receipt["tracks"][k]
        (Hinge if a["kind"]=="hinge" else Translate).model_validate(a)
    return {"status":"bound_sampled_solver_tracks","actions":list(actions.values()),"trajectory":receipt,"expected_tracks":tracks,"scope":"Explicit conversion and sampled tracks; validate units and runtime binding separately"}


def audit_interpolated_relative_tracks(trajectory,pairs):
    """Audit declared relative XYZ displacement at all 81 sample times.
    No assumption that any two animated components are physically connected."""
    import math
    tracks=trajectory.get("tracks")
    if not isinstance(tracks,dict) or not 1<=len(pairs)<=32:raise ValueError("Compiled vector tracks and explicit pair constraints required")
    def at(track,t):
        if len(track)<2 or track[0]["at"]!=0 or track[-1]["at"]!=1:raise ValueError("Complete keyframe range")
        for a,b in zip(track,track[1:]):
            if a["at"]<=t<=b["at"]:
                f=(t-a["at"])/(b["at"]-a["at"]);u,v=a["value"],b["value"]
                if len(u)!=3 or len(v)!=3:raise ValueError("XYZ track required")
                return [(1-f)*x+f*y for x,y in zip(u,v)]
        raise ValueError("Invalid keyframe order")
    out=[]
    for p in pairs:
        a,b=p["a"],p["b"];expected=p["relative_displacements"];tol=p["tolerance"]
        if a==b or len(expected)!=81 or type(tol) not in (int,float) or not math.isfinite(tol) or tol<=0 or not str(p.get("evidence","")).strip():raise ValueError("Explicit relative trajectory contract")
        errors=[]
        for i,v in enumerate(expected):
            if len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v):raise ValueError("Finite relative sample")
            x,y=at(tracks[a],i/80),at(tracks[b],i/80)
            errors.append(math.dist([q-r for q,r in zip(x,y)],v))
        out.append({"a":a,"b":b,"max_relative_error":max(errors),"violating_samples":[i for i,e in enumerate(errors) if e>tol],"status":"within_declared_tolerance" if max(errors)<=tol else "relative_track_error_exceeds_tolerance"})
    return {"rows":out,"scope":"Interpolated translations in the same declared coordinate frame; not mesh contact or full rigid pose"}


def compile_analytic_drive(target,expression,axis="x",channel="position",evidence=""):
    """Build the existing mathematical AST operator, not executable AI code.
    Scalar output is an absolute parent-local coordinate or angle.
    """
    from .physical_behavior import ExpressionParams
    if not isinstance(target,str) or not target or axis not in ("x","y","z") or channel not in ("position","rotation","scale") or not isinstance(evidence,str) or not evidence.strip():raise ValueError("Explicit analytic drive contract")
    params=ExpressionParams.model_validate({"target_property":channel+"."+axis,"expression":expression,"inputs":["lesson_phase"]})
    return {"type":"custom_expression","target_component_id":target,"params":params.model_dump(mode="json"),"evidence":evidence,"scope":"Mathematical phase expression; no physical-law inference"}


def audit_fixed_material_points(rest_points,phase_points,tolerance=1e-6):
    """Check explicitly identified fixed points of a deforming mesh, in one frame.
    No inference of tissue constraints, material laws, or point correspondence."""
    import math
    if not isinstance(rest_points,dict) or not 1<=len(rest_points)<=128 or len(phase_points)!=81 or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Fixed material point contract")
    def valid(p):return isinstance(p,(tuple,list)) and len(p)==3 and all(type(x) in (int,float) and math.isfinite(x) for x in p)
    if not all(valid(v) for v in rest_points.values()):raise ValueError("Invalid reference point")
    rows=[]
    for k,p in rest_points.items():
        missing=[];errors=[]
        for i,row in enumerate(phase_points):
            q=row.get(k)
            if not valid(q):missing.append(i);continue
            errors.append((i,math.dist(p,q)))
        bad=[i for i,e in errors if e>tolerance]
        rows.append({"id":k,"missing_phases":missing,"violating_phases":bad,"maximum_displacement":max((e for _,e in errors),default=None),"status":"incomplete" if missing else "fixed_point_moved" if bad else "matches_declared_fixed_point"})
    return {"rows":rows,"scope":"Explicit material point correspondence at sampled phases, no FEM or contact certification"}


def audit_sampled_attachment_points(samples,connections,tolerance=1e-6):
    """Explicit local attachment endpoints, transformed by measured column-major world matrices."""
    import math
    if len(samples)!=81 or not 1<=len(connections)<=48 or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Attachment audit budget")
    def world(m,p):
        if len(m)!=16 or len(p)!=3 or not all(type(x) in (float,int) and math.isfinite(x) for x in [*m,*p]):raise ValueError("Finite matrix and local point")
        return [sum(m[j*4+i]*p[j] for j in range(3))+m[12+i] for i in range(3)]
    out=[]
    for c in connections:
        errors=[];missing=[]
        for i,s in enumerate(samples):
            try:
                a,b=s[c["a"]],s[c["b"]]
                errors.append((i,math.dist(world(a,c["point_a"]),world(b,c["point_b"]))))
            except (KeyError,TypeError,ValueError):missing.append(i)
        bad=[i for i,x in errors if x>tolerance]
        out.append({"id":c["id"],"missing_phases":missing,"separated_phases":bad,"max_gap":max((x for _,x in errors),default=None),"status":"incomplete" if missing else "attachment_separated" if bad else "declared_points_coincident"})
    return {"rows":out,"scope":"Sampled declared point contact, not mesh contact or scientific certification"}


def audit_declared_transport_path(centers,waypoints,tolerance=1e-6):
    """Distance to the explicit sampled polyline in a common world frame.
    This verifies path adherence, not the correctness or containment of the path."""
    import math
    if len(centers)!=81 or len(waypoints)!=81 or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Transport path contract")
    def point(p):return isinstance(p,(list,tuple)) and len(p)==3 and all(type(x) in (int,float) and math.isfinite(x) for x in p)
    errors=[]
    for c,ps in zip(centers,waypoints):
        if not point(c) or not 2<=len(ps)<=48 or not all(point(p) for p in ps):raise ValueError("Finite explicit path samples")
        dist=[]
        for a,b in zip(ps,ps[1:]):
            u=[y-x for x,y in zip(a,b)];n=sum(x*x for x in u)
            t=max(0,min(1,sum((x-y)*z for x,y,z in zip(c,a,u))/n)) if n else 0
            dist.append(math.dist(c,[x+t*y for x,y in zip(a,u)]))
        errors.append(min(dist))
    return {"max_path_distance":max(errors),"off_path_phases":[i for i,e in enumerate(errors) if e>tolerance],"scope":"Sampled center distance to explicitly declared world polyline; no lumen certification"}


def audit_signed_transport_progress(samples,expected_direction,tolerance=1e-7):
    """Check an explicitly unidirectional path coordinate without treating
    oscillation or displacement magnitude as flow direction."""
    import math
    if len(samples)!=81 or expected_direction not in (-1,1) or not math.isfinite(tolerance) or tolerance<0 or not all(type(x) in (float,int) and math.isfinite(x) for x in samples):raise ValueError("Explicit signed transport progress contract")
    steps=[expected_direction*(b-a) for a,b in zip(samples,samples[1:])]
    return {"reverse_intervals":[i for i,x in enumerate(steps) if x< -tolerance],"signed_net_progress":expected_direction*(samples[-1]-samples[0]),"minimum_signed_step":min(steps),"scope":"Declared scalar path coordinate; not inferred flow direction or volume"}


def bind_dimensioned_motion_tracks(solution,bindings,event_phases=()):
    """Bind dimension-verified state values to scene displacement/angle.
    Conversion must carry units, not just an untyped numerical factor."""
    dims=solution.get("state_dimensions",{})
    duration=solution.get("duration_seconds")
    import math
    if type(duration) not in (int,float) or not math.isfinite(duration) or duration<=0:raise ValueError("Physical duration required")
    if len(solution.get("phases",[]))!=81 or any(abs(r["time_seconds"]-duration*i/80)>1e-9*max(duration,1) for i,r in enumerate(solution["phases"])):raise ValueError("Physical time alignment mismatch")
    for b in bindings:
        d=dims.get(b["state"]);fd=b.get("factor_dimension")
        if not isinstance(d,list) or not isinstance(fd,list) or len(d)!=7 or len(fd)!=7 or any(type(x) is not int or abs(x)>12 for x in [*d,*fd]):raise ValueError("Explicit seven-base-unit dimensions required")
        # Output is a dimensionless numerical scene-coordinate or radian angle.
        # Scene scale is an explicit reciprocal-length conversion for translation.
        if any(x+y for x,y in zip(d,fd)):raise ValueError("State and scene conversion dimensions do not cancel")
        if b["kind"]=="translate" and d!=[1,0,0,0,0,0,0]:raise ValueError("Translation binding requires a length state")
        if b["kind"]=="hinge" and d!=[0]*7:raise ValueError("Hinge binding requires dimensionless radian state")
    result=bind_solved_motion_tracks(solution,[{k:v for k,v in b.items() if k!="factor_dimension"} for b in bindings],event_phases)
    result["physical_duration_seconds"]=duration
    result["state_dimensions_verified"]=True
    return result
