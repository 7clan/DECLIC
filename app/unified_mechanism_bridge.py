"""Experimental measured-frame bridge, independent of the legacy renderer.

Coordinates are scene_length unless an explicit physical calibration exists.
A pose residual is not a dynamics or source-verification certificate.
"""
import math
import numpy as np
import sympy as sp
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from .mechanism_compiler import (MechanismGraph, infer_body_roles,
    normalize_component_origin_refs)
from .mechanism_repair import project_spatial_interfaces
from .structural_scene3d import anchor_inventory
from .spatial_interfaces import matrix
from .unified_scientific import symbolic, dimension
from .unified_kinematics import Body, Site, KinematicModel

from .unified_scientific_ir import UnifiedScientificIR, units, evaluate, measured_parameter_bindings
from .unified_assembly import (resolve_interfaces, assembly_candidates, fit_assembly,
    coupled_roles, orthogonal_bases, fit_coupled_assembly)

def numeric_expression(expr,inputs,values,dimensions):
    return evaluate(expr,inputs,values,dimensions)

def sample_states(d,p,ir=None,include_reports=False):
    vals={};dims={}
    for s in d.state_variables:
        lo,hi=s.domain
        x=lo+(hi-lo)*p
        if d.clock_mode=="physical_time":
            rate=s.rate_per_second
            x=(hi if rate<0 else lo)+rate*d.duration_seconds*p
            if s.cyclic:
                mod=(x-lo)%(hi-lo)
                x=(lo if rate<0 else hi) if p==1 and abs(mod)<1e-10 else lo+mod
            else:x=min(hi,max(lo,x))
        vals[s.id]=x;dims[s.id]=units(s.unit)
    if ir is None:ir=UnifiedScientificIR.from_raw(d.model_dump(mode="json"))
    vals,dims,rows=ir.evaluate_states(vals,dims)
    return (vals,dims,rows) if include_reports else (vals,dims)

def normalize(v):
    v=np.asarray(v,dtype=float);n=np.linalg.norm(v)
    if n<1e-12 or not np.isfinite(n):raise ValueError("Invalid joint axis")
    return v/n

def rotation(axis,angle):
    return Rotation.from_rotvec(normalize(axis)*angle).as_matrix()

def homogeneous(pos,rot):
    m=np.eye(4);m[:3,:3]=rot;m[:3,3]=pos;return m

def bridge(raw,graph,frames,tolerance=1e-8,bindings=(),assembly=False,coupled=False,semantic=False):
    """Use declared rotary/linear commands, point closure and prismatic guides.
    Passive planar links use two in-plane translation coordinates and one
    rotation coordinate; spatial pin roll without enough constraints stays
    unsupported. Nonrigid and visual behavior is explicitly not executed.
    """
    if semantic:
        from .unified_semantics import reconcile_declaration,pulse_envelopes,pulse_angle
        raw,semantic_receipts=reconcile_declaration(raw)
    else:semantic_receipts=[]
    if not 0<tolerance<1:raise ValueError("Invalid tolerance")
    # Validate structural schema separately; original equations are retained in IR.
    d=MechanismGraph.model_validate({**{k:v for k,v in raw.items() if k!="geometric_parameter_bindings"},"governing_equations":[]})
    graph,_=project_spatial_interfaces(raw,graph,frames,strict=True)
    parents={p.id:p.parent_id for p in graph.parts}
    rest={f["id"]:matrix(f) for f in frames if f["id"] in parents}
    if set(rest)!=set(parents):raise ValueError("Missing measured rest frames")
    anchors=anchor_inventory(graph);interface_report={"interface_changes":[]}
    if assembly:
        candidate,anchors,interface_report=resolve_interfaces(d.model_dump(mode="json"),anchors,parents,rest,tolerance)
        d=MechanismGraph.model_validate(candidate)
    d,anchors,_=normalize_component_origin_refs(d,anchors,parents,frames)
    inv={a["id"]:a for a in anchors}
    resolved_bindings=measured_parameter_bindings(raw,anchors,bindings) if coupled else bindings
    ir=UnifiedScientificIR.from_raw(raw,resolved_bindings)
    for m in rest.values():
        r=m[:3,:3]
        if not np.allclose(r.T@r,np.eye(3),atol=1e-8) or not np.isclose(np.linalg.det(r),1):
            raise ValueError("Nonrigid rest frame not supported")
    local={i:np.linalg.inv(rest[p])@rest[i] if p is not None else rest[i] for i,p in parents.items()}
    roles=infer_body_roles(d,anchors,parents)["bodies"]
    rs=[r.model_dump(mode="json") for r in d.relationships]
    rot={};slides={};linear={};joints=[];other=[]
    for r in rs:
        kind=r["kind"]
        if kind=="rotary_actuator":
            k=r["component_id"]
            if k in rot:raise ValueError("Multiple rotary writers")
            rot[k]=r
        elif kind=="prismatic_slider":
            k=r["component_id"]
            if k in slides:raise ValueError("Multiple guides")
            slides[k]=r
        elif kind=="linear_actuator":
            k=r["slider_id"]
            if k in linear:raise ValueError("Multiple linear writers")
            linear[k]=r
        elif kind in ("pin_joint","revolute_joint"):joints.append(r)
        else:other.append({"id":r["id"],"kind":kind,"status":"not_executed_by_rigid_bridge"})
    if not joints and not slides and not rot:
        if not semantic:raise ValueError("No supported rigid relationships")
        from .unified_equation_execution import equation_report
        return equation_report(d,ir,parents,frames,anchors,semantic_receipts)
    if set(rot)&set(slides):raise ValueError("Combined rotary and prismatic DOFs not supported")
    if set(linear)-{r["id"] for r in slides.values()}:raise ValueError("Unknown linear actuator guide")
    def anchor(i):
        if i not in inv:raise ValueError("Unknown canonical anchor: "+i)
        a=inv[i];return a["component_id"],np.array(a["local_point"],dtype=float)
    for r in joints:
        a,_=anchor(r["anchor_a_id"]);b,_=anchor(r["anchor_b_id"])
        if a==b:raise ValueError("Joint endpoints on same body")
    # Unknown passive links are not reparented or assigned arbitrary free roll.
    plane={}
    for mp in d.motion_planes:
        n=normalize(mp.world_normal)
        for i in mp.component_ids:
            if i in plane and not np.allclose(plane[i],n):raise ValueError("Conflicting motion planes")
            plane[i]=n
    role_receipts=[]
    if coupled:
        overrides,derived_planes,role_receipts=coupled_roles(joints,inv,roles,rot,slides,rest,tolerance)
        for i,role in overrides.items():
            roles[i]={**roles[i],"role":role}
            if i in plane and abs(abs(float(np.dot(plane[i],derived_planes[i])))-1)>tolerance:
                raise ValueError("Declared and inferred motion plane conflict")
            plane.setdefault(i,derived_planes[i])
    pulses,pulse_receipts=pulse_envelopes(d,anchors,parents,rest,roles) if semantic else ({},[])
    passive=[i for i,r in roles.items() if r["role"]=="solved_passive_rigid_link"]
    if any(r["role"]=="unresolved_multi_joint_body" for r in roles.values()):
        raise ValueError("Ambiguous passive body roles")
    # Use a MuJoCo world of fixed local sites and scalar joint coordinates for
    # each independent planar rigid link. Pose calculations for actuated
    # hierarchy and slider closure are expressed explicitly in measured frames.
    # The same MuJoCo FK engine evaluates all final site positions, not a
    # substitution of commanded residuals for measured ones.
    free=[];basis={}
    for i in passive:
        if i not in plane:raise ValueError("Passive link needs explicit motion plane: "+i)
        n=plane[i];e=np.eye(3)[np.argmin(np.abs(n))];u=normalize(np.cross(n,e));v=np.cross(n,u)
        basis[i]=(u,v,n);free.extend([(i,"u"),(i,"v"),(i,"angle")])
    for i,r in slides.items():
        if r["id"] not in linear:free.append((i,"slide"))
    idx={key:i for i,key in enumerate(free)}
    # Use MuJoCo free-body forward kinematics with only authored rest-site
    # coordinates. Inertial placeholders are NOT used to predict dynamics.
    import mujoco
    import xml.etree.ElementTree as ET
    root=ET.Element("mujoco");world=ET.SubElement(root,"worldbody")
    def vec(v):return " ".join(str(float(x)) for x in v)
    for i in parents:
        b=ET.SubElement(world,"body",name=i)
        ET.SubElement(b,"freejoint",name=i)
        ET.SubElement(b,"inertial",pos="0 0 0",mass="1",diaginertia="1 1 1")
        for a in anchors:
            if a["component_id"]==i:
                ET.SubElement(b,"site",name=a["id"],pos=vec(a["local_point"]),size="0.001")
    model=mujoco.MjModel.from_xml_string(ET.tostring(root,encoding="unicode"));data=mujoco.MjData(model)
    addr={i:int(model.joint(i).qposadr[0]) for i in parents}
    def poses(x,vals,dims):
        out={};visiting=set()
        def get(i):
            if i in out:return out[i]
            if i in visiting:raise ValueError("Moving guide/hierarchy dependency cycle")
            visiting.add(i)
            if i in basis:
                u,v,n=basis[i]
                m=homogeneous(rest[i][:3,3]+u*x[idx[i,"u"]]+v*x[idx[i,"v"]],
                    rotation(n,x[idx[i,"angle"]])@rest[i][:3,:3])
            elif i in slides:
                s=slides[i];g,ga=anchor(s["guide_anchor_id"]);owner,ma=anchor(s["moving_anchor_id"])
                if owner!=i or g==i:raise ValueError("Invalid slider anchor ownership")
                gm=get(g);axis=normalize(s["axis"])
                if s["axis_space"]=="origin_local":axis=gm[:3,:3]@axis
                ori=gm[:3,:3]@rest[g][:3,:3].T@rest[i][:3,:3]
                ref=gm[:3,:3]@ga+gm[:3,3]
                ar=linear.get(s["id"])
                if ar:
                    delta,di=numeric_expression(ar["expression"],ar["inputs"],vals,dims)
                    if di not in ({},{"scene_length":1}):raise ValueError("Linear actuator dimension mismatch")
                    # Legacy declaration explicitly returns scene-length displacement.
                    if ar["reference"]=="assembled_rest":
                        rest_axis=normalize(s["axis"])
                        if s["axis_space"]=="origin_local":rest_axis=rest[g][:3,:3]@rest_axis
                        delta+=float(np.dot(rest_axis,(rest[i][:3,:3]@ma+rest[i][:3,3])-(rest[g][:3,:3]@ga+rest[g][:3,3])))
                else:delta=x[idx[i,"slide"]]
                m=homogeneous(ref+axis*delta-ori@ma,ori)
            else:
                parent=parents[i];m=(get(parent)@local[i] if parent is not None else local[i].copy())
                if i in rot or i in pulses:
                    r=rot[i] if i in rot else pulses[i];pivot=np.zeros(3)
                    if r.get("pivot_anchor_id"):
                        owner,pivot=anchor(r["pivot_anchor_id"])
                        if owner!=i:raise ValueError("Rotary pivot on wrong body")
                    if i in pulses:angle=pulse_angle(r,current_progress,vals)
                    else:
                        angle=vals[r["angle_state_id"]]*r["angle_per_state_unit"]
                        if r["angle_unit"]=="deg":angle=math.radians(angle)
                        angle+=r["offset_rad"]
                    R=m[:3,:3]@rotation(r["axis_local"],angle)
                    m=homogeneous(m[:3,3]+m[:3,:3]@pivot-R@pivot,R)
            out[i]=m;visiting.remove(i);return m
        for i in parents:get(i)
        return out
    def measure(x,vals,dims):
        pp=poses(x,vals,dims)
        for i,m in pp.items():
            q=Rotation.from_matrix(m[:3,:3]).as_quat()
            k=addr[i];data.qpos[k:k+3]=m[:3,3];data.qpos[k+3:k+7]=q[[3,0,1,2]]
        mujoco.mj_kinematics(model,data)
        points={a["id"]:data.site(a["id"]).xpos.copy() for a in anchors}
        gaps={r["id"]:points[r["anchor_a_id"]]-points[r["anchor_b_id"]] for r in joints}
        residual=list(gaps.values());hinges={}
        for r in joints:
            if r["kind"]=="revolute_joint":
                a,_=anchor(r["anchor_a_id"]);b,_=anchor(r["anchor_b_id"])
                n=normalize(r["axis_world"])
                na=pp[a][:3,:3]@rest[a][:3,:3].T@n;nb=pp[b][:3,:3]@rest[b][:3,:3].T@n
                hinges[r["id"]]=na-nb;residual.append(na-nb)
        return pp,points,gaps,hinges,np.concatenate(residual) if residual else np.empty(0)
    current_progress=0.
    result=[];x=np.zeros(len(free))
    for i,r in slides.items():
        if (i,"slide") in idx:
            g,ga=anchor(r["guide_anchor_id"]);_,ma=anchor(r["moving_anchor_id"])
            ax=normalize(r["axis"]);ax=rest[g][:3,:3]@ax if r["axis_space"]=="origin_local" else ax
            x[idx[i,"slide"]]=np.dot(ax,(rest[i][:3,:3]@ma+rest[i][:3,3])-(rest[g][:3,:3]@ga+rest[g][:3,3]))
    assembly_report={"status":"not_requested","applied":False}
    if assembly:
        candidates=assembly_candidates(joints,inv,parents,rot,slides,passive)
        # Only serial-joint translation DOFs are proposed. In a mechanism
        # with free closure coordinates, do not conflate calibration with
        # motion; the closed-loop extension remains explicitly unsupported.
        if coupled:
            originals={i:local[i].copy() for i in candidates}
            bounds_by_id={f["id"]:f.get("local_bounds") for f in frames}
            limits=[]
            for i in candidates:
                b=bounds_by_id.get(i)
                if not b:raise ValueError("Assembly candidate lacks measured bounds: "+i)
                limits.append(.25*float(np.linalg.norm(np.array(b["max"])-np.array(b["min"]))))
            bases=orthogonal_bases(candidates,parents,rot,rest)
            probes=[sample_states(d,p,ir) for p in (0.,.125,.25,.5,.75,1.)]
            def set_offsets(q):
                for i in candidates:
                    local[i]=originals[i].copy();local[i][:3,3]+=q[i]
            # Seed probe closure by sequentially solving the immutable rest
            # assembly, retaining independent DOFs and all residuals.
            seed=x.copy();seeds=[]
            for p_probe,(v,di) in zip((0.,.125,.25,.5,.75,1.),probes):
                current_progress=p_probe
                if len(seed):
                    fit=least_squares(lambda z:measure(z,v,di)[-1],seed,max_nfev=300,ftol=1e-12,xtol=1e-12,gtol=1e-12)
                    seed=fit.x
                seeds.append(seed.copy())
            def residual(q,z):
                nonlocal current_progress
                set_offsets(q)
                rows=[]
                for k,(v,di) in enumerate(probes):
                    current_progress=(0.,.125,.25,.5,.75,1.)[k];rows.append(measure(z[k],v,di)[-1])
                return np.concatenate(rows)
            correction,initial,assembly_report=fit_coupled_assembly(residual,bases,limits,np.asarray(seeds),tolerance)
            set_offsets(correction)
            if len(initial):x=initial[0].copy()
            assembly_report["role_resolution"]=role_receipts
            assembly_report["axis_orthogonal_basis"]={i:b.tolist() for i,b in bases.items()}
        elif free:
            assembly_report={"status":"closed_loop_rest_calibration_not_implemented","applied":False}
        elif candidates:
            originals={i:local[i].copy() for i in candidates}
            bounds_by_id={f["id"]:f.get("local_bounds") for f in frames}
            limits=[]
            for i in candidates:
                b=bounds_by_id.get(i)
                if not b:raise ValueError("Assembly candidate lacks measured bounds: "+i)
                # Policy: at most one quarter of own mesh diagonal, no
                # rotations or scaling. This is not a measured tolerance.
                limits.append(.25*float(np.linalg.norm(np.array(b["max"])-np.array(b["min"]))))
            probes=[sample_states(d,p,ir) for p in (0.,.125,.25,.5,.75,1.)]
            def set_offsets(q):
                for n,i in enumerate(candidates):
                    local[i]=originals[i].copy();local[i][:3,3]+=q[3*n:3*n+3]
            def residual(q):
                set_offsets(q)
                return np.concatenate([measure(x,v,di)[-1] for v,di in probes])
            correction,assembly_report=fit_assembly(residual,candidates,limits,tolerance)
            set_offsets(correction)
        else:assembly_report={"status":"no_eligible_serial_translation_dofs","applied":False}
    for j in range(81):
        p=j/80;current_progress=p;vals,dims,equations=sample_states(d,p,ir,True)
        if len(free):
            def f(q):return measure(q,vals,dims)[-1]
            fit=least_squares(f,x,max_nfev=300,ftol=1e-12,xtol=1e-12,gtol=1e-12)
            x=fit.x;rank=int(np.linalg.matrix_rank(fit.jac));converged=bool(fit.success)
        else:rank=0;converged=True
        pp,points,gaps,hinges,res=measure(x,vals,dims)
        maxgap=max((float(np.linalg.norm(g)) for g in gaps.values()),default=0.)
        maxaxis=max((float(np.linalg.norm(g)) for g in hinges.values()),default=0.)
        # Native field names for rigid pose consumption. No invented material,
        # visibility, events, or causal probes: this is a subset of telemetry.
        components={k:{"position":data.body(k).xpos.tolist(),
            "quaternion":data.body(k).xquat[[1,2,3,0]].tolist(),
            "scale":[1,1,1],"local_scale":[1,1,1]} for k in pp}
        result.append({"progress":p,"states":vals,"components":components,
            "anchor_positions":{k:v.tolist() for k,v in points.items()},
            "measurements":{k:{"joint_separation":float(np.linalg.norm(g))} for k,g in gaps.items()},
            "max_joint_gap_scene_length":maxgap,"max_hinge_axis_residual":maxaxis,
            "equation_results":equations,"joint_count":len(gaps),"rank":rank,"unknown_count":len(free),
            "accepted":converged and rank==len(free) and maxgap<=tolerance and maxaxis<=tolerance})
    return {"backend":"sympy+scipy+mujoco_fk","coordinate_unit":"scene_length",
        "frames":result,"phase_count":len(result),"tolerance_scene_length":tolerance,
        "all_rigid_samples_accepted":all(f["accepted"] for f in result),
        "unsupported_relationships":other,"equation_annotations":list(ir.annotations),
        "all_scalar_equations_evaluated":all(e["status"]=="evaluated" for f in result for e in f["equation_results"]),
        "scalar_equation_count":len(ir.equations),"equation_annotation_count":len(ir.annotations),
        "mathematics_status":"no_scalar_equations" if not ir.equations else ("evaluated" if all(e["status"]=="evaluated" for f in result for e in f["equation_results"]) else "incomplete"),
        "geometric_parameter_bindings":list(resolved_bindings),
        "max_joint_gap_scene_length":max(f["max_joint_gap_scene_length"] for f in result),
        "interface_resolution":interface_report,"assembly_resolution":assembly_report,
        "semantic_receipts":semantic_receipts,"rigid_pulse_receipts":pulse_receipts,
        "runtime_metadata":{"parents":parents,"rest_frames":frames,"anchors":anchors,"joints":joints,
            "pose_ids":sorted(set(parents)-{r["component_id"] for r in rs if r["kind"] in ("transport_path","continuous_stage_motion","prescribed_motion","elastic_member","deformation_field") and r.get("component_id") not in set(rot)|set(pulses)|set(slides)|set(passive)|{inv[j[k]]["component_id"] for j in joints for k in ("anchor_a_id","anchor_b_id")}})},
        "renderer_verified":False,
        "scientific_verification":"not_performed"}
