"""Experimental interface/assembly hypotheses with immutable source geometry.

No identifier substrings, nearest arbitrary points, or mechanism-specific
rules. A projection is evidence of a coordinate correspondence, not proof
that a physical bearing exists at that point.
"""
from copy import deepcopy
from hashlib import sha256
import numpy as np
from scipy.optimize import least_squares

def resolve_interfaces(declaration,anchors,parents,rest,tolerance=1e-8):
    raw=deepcopy(declaration);inventory={a["id"]:deepcopy(a) for a in anchors}
    receipts=[]
    roles={}
    def use(i,role):
        roles.setdefault(i,set()).add(role)
    for r in raw["relationships"]:
        k=r["kind"]
        if k in ("pin_joint","revolute_joint"):
            use(r["anchor_a_id"],"passive_joint");use(r["anchor_b_id"],"passive_joint")
        elif k=="prismatic_slider":
            use(r["guide_anchor_id"],"structural_frame");use(r["moving_anchor_id"],"guide_follower")
        elif k=="transport_path":
            for i in r["waypoint_anchor_ids"]:use(i,"transport_waypoint")
        elif k=="rotary_actuator" and r.get("pivot_anchor_id"):
            use(r["pivot_anchor_id"],"actuator_pivot")
    actors={r["component_id"]:r for r in raw["relationships"] if r["kind"]=="rotary_actuator"}
    def world(a):
        return (rest[a["component_id"]]@np.array([*a["local_point"],1.]))[:3]
    def match_or_project(owner,reference,relationship):
        pt=world(reference)
        # Only anchors already participating in physical joints/pivots are
        # eligible. Never pick a transport marker, arbitrary closest anchor,
        # or choose between equally plausible interface identities.
        matches=[a for a in inventory.values() if a["component_id"]==owner
                 and np.linalg.norm(world(a)-pt)<=tolerance
                 and roles.get(a["id"],set()) & {"passive_joint","actuator_pivot"}
                 and "transport_waypoint" not in roles.get(a["id"],set())]
        if len(matches)>1:raise ValueError("Ambiguous coincident physical interfaces: "+relationship["id"])
        if len(matches)==1:
            return matches[0]["id"],"existing_coincident_physical_interface"
        # No existing interface: a candidate coordinate is obtained by
        # expressing the exact authored moving pivot in the declared support
        # frame. The candidate is not a newly measured physical bearing.
        local=(np.linalg.inv(rest[owner])@np.array([*pt,1.]))[:3]
        key="u_interface_"+sha256((relationship["id"]+"|"+owner+"|"+reference["id"]).encode()).hexdigest()[:24]
        entry={"id":key,"component_id":owner,"local_point":local.tolist()}
        if key in inventory and inventory[key]!=entry:raise ValueError("Interface identity collision")
        inventory[key]=entry
        use(key,"passive_joint")
        return key,"inferred_support_projection_unverified"
    for r in raw["relationships"]:
        if r["kind"]!="revolute_joint":continue
        a,b=r["anchor_a_id"],r["anchor_b_id"]
        # An exact repeated anchor has an unambiguous moving-side identity
        # only if it is the explicitly actuated pivot on that body.
        if a==b and a in inventory:
            ref=inventory[a];moving=ref["component_id"];support=parents.get(moving)
            actor=actors.get(moving)
            if support is None or not actor or actor.get("pivot_anchor_id")!=a:continue
            field="anchor_b_id"
        else:
            pairs=[(a,b,"anchor_b_id"),(b,a,"anchor_a_id")]
            eligible=[]
            for ref_id,support_id,field_id in pairs:
                if ref_id not in inventory or support_id not in parents or support_id in inventory:continue
                ref=inventory[ref_id];moving=ref["component_id"];actor=actors.get(moving)
                if parents.get(moving)!=support_id or not actor:continue
                pivot=actor.get("pivot_anchor_id")
                if pivot!=ref_id and not (pivot is None and np.linalg.norm(ref["local_point"])<=tolerance):continue
                eligible.append((ref,support_id,field_id))
            if len(eligible)!=1:continue
            ref,support,field=eligible[0]
        old=r[field];new,basis=match_or_project(support,ref,r);r[field]=new
        receipts.append({"relationship_id":r["id"],"field":field,"previous":old,"replacement":new,
            "reference_anchor":ref["id"],"support_body":support,"basis":basis,
            "world_point":world(ref).tolist(),"scientific_verification":"not_performed"})
    return raw,list(inventory.values()),{"interface_changes":receipts,
        "interface_roles":{k:sorted(v) for k,v in roles.items()},
        "contains_inferred_interfaces":any(r["basis"].startswith("inferred") for r in receipts),
        "source_geometry_unchanged":True}

def assembly_candidates(joints,inventory,parents,rotary,slides,passive):
    """Only adjust local translations on a declared serial rotary path.
    Ground, passive closed-loop links, and slider guides are not moved by
    this pass; their independent constraints remain the runtime's job.
    """
    candidates=set()
    for r in joints:
        a=inventory[r["anchor_a_id"]]["component_id"]
        b=inventory[r["anchor_b_id"]]["component_id"]
        for anc,desc in ((a,b),(b,a)):
            path=[];cur=desc
            while cur is not None and cur!=anc:
                if cur in path:raise ValueError("Hierarchy cycle")
                path.append(cur);cur=parents.get(cur)
            if cur!=anc or not any(i in rotary for i in path):continue
            candidates.update(i for i in path if i in rotary or i==desc)
    return sorted(candidates-set(slides)-set(passive))

def fit_assembly(residual,candidates,limits,tolerance):
    """Fit a single fixed set of local translations against phase 0 and
    deterministic excitation probes. No per-frame corrections to geometry.
    Bounds are policy limits, not physical measurement uncertainties.
    """
    zero=np.zeros(3*len(candidates))
    before=np.asarray(residual(zero),dtype=float)
    if not np.isfinite(before).all():raise ValueError("Nonfinite assembly residual")
    maximum=lambda a:float(np.max(np.abs(a))) if len(a) else 0.
    report={"candidates":list(candidates),"initial_max_coordinate_residual":maximum(before),
        "policy_limits_scene_length":dict(zip(candidates,limits)),"applied":False}
    if not len(zero) or maximum(before)<=tolerance:
        report.update(status="no_adjustment_needed" if maximum(before)<=tolerance else "no_eligible_dofs",
            final_max_coordinate_residual=maximum(before),offsets={})
        return zero,report
    bounds=np.repeat(np.asarray(limits,dtype=float)/np.sqrt(3),3)
    if not np.all(np.isfinite(bounds)) or np.any(bounds<=0):raise ValueError("Invalid assembly displacement policy")
    def objective(q):
        # Small minimum-change prior; actual physical residual is measured
        # separately. Never claim that regularization is a physical equation.
        return np.r_[residual(q),1e-7*q]
    fit=least_squares(objective,zero,bounds=(-bounds,bounds),
        max_nfev=300,ftol=1e-13,xtol=1e-13,gtol=1e-13)
    actual=np.asarray(residual(fit.x));good=bool(fit.success and maximum(actual)<=tolerance/np.sqrt(3))
    report.update(status="candidate_closed" if good else "candidate_rejected",
        final_max_coordinate_residual=maximum(actual),converged=bool(fit.success),
        offsets={i:fit.x[3*j:3*j+3].tolist() for j,i in enumerate(candidates)},
        displacement_norms={i:float(np.linalg.norm(fit.x[3*j:3*j+3])) for j,i in enumerate(candidates)},
        physical_jacobian_rank=int(np.linalg.matrix_rank(fit.jac[:len(before)])),
        unknown_count=len(zero),applied=good,scientific_verification="not_performed")
    return (fit.x if good else zero),report


def coupled_roles(joints,inventory,roles,rotary,slides,rest,tolerance=1e-8):
    """Independent guide + actuator at distinct endpoints implies a passive
    link candidate even if the visual hierarchy makes it an ancestor.
    Infer only a coherent planar axis from explicit neighboring hinge/driver
    axes; do not change hierarchy or authored local anchor coordinates.
    """
    neighbors={}
    for r in joints:
        aa,bb=(inventory[r[k]] for k in ("anchor_a_id","anchor_b_id"))
        for u,v in ((aa,bb),(bb,aa)):
            neighbors.setdefault(u["component_id"],[]).append((u,v,r))
    output={};planes={};receipts=[]
    for i,rows in neighbors.items():
        if i in rotary or i in slides or len(rows)!=2:continue
        if roles[i]["role"] not in ("static_frame","inherited_frame","solved_passive_rigid_link"):continue
        if len({u["id"] for u,v,r in rows})!=2:continue
        owners={v["component_id"] for u,v,r in rows}
        drivers=owners&rotary.keys();followers=owners&slides.keys()
        if len(drivers)!=1 or len(followers)!=1:continue
        driver=next(iter(drivers));follower=next(iter(followers))
        if any(r["kind"] not in ("pin_joint","revolute_joint") for u,v,r in rows):continue
        axis=rest[driver][:3,:3]@np.array(rotary[driver]["axis_local"],dtype=float)
        axis/=np.linalg.norm(axis)
        guide=slides[follower]
        g=inventory[guide["guide_anchor_id"]]["component_id"]
        if g==i or g==follower or g==driver:continue
        # A direct independent guide reference, not the inherited frame,
        # establishes the follower as a distinct kinematic actor.
        ga=np.array(guide["axis"],dtype=float)
        if guide["axis_space"]=="origin_local":ga=rest[g][:3,:3]@ga
        ga/=np.linalg.norm(ga)
        if abs(np.dot(axis,ga))>tolerance:continue
        span=rest[i][:3,:3]@(np.array(rows[0][0]["local_point"])-np.array(rows[1][0]["local_point"]))
        if np.linalg.norm(span)<=tolerance or abs(np.dot(axis,span))>tolerance:continue
        if any(r["kind"]=="revolute_joint" and abs(abs(np.dot(axis,np.array(r["axis_world"])/np.linalg.norm(r["axis_world"])))-1)>tolerance for u,v,r in rows):continue
        output[i]="solved_passive_rigid_link";planes[i]=axis
        receipts.append({"body":i,"previous_role":roles[i]["role"],"role":output[i],
            "driver":driver,"independently_guided_follower":follower,"guide_support":g,
            "axis_world":axis.tolist(),"basis":"declared_distinct_endpoint_joints_driver_and_independent_guide",
            "scientific_verification":"not_performed"})
    return output,planes,receipts

def orthogonal_bases(candidates,parents,rotary,rest):
    """Translate in the nearest authored rotary axis's normal plane, in
    parent-local coordinates. No axis inferred from a component name.
    """
    bases={}
    for i in candidates:
        cur=i;seen=set()
        while cur is not None and cur not in rotary:
            if cur in seen:raise ValueError("Hierarchy cycle")
            seen.add(cur);cur=parents[cur]
        if cur is None:
            bases[i]=np.eye(3);continue
        axis=rest[cur][:3,:3]@np.array(rotary[cur]["axis_local"],dtype=float)
        if parents[i] is not None:axis=rest[parents[i]][:3,:3].T@axis
        axis/=np.linalg.norm(axis)
        e=np.eye(3)[np.argmin(np.abs(axis))]
        u=np.cross(axis,e);u/=np.linalg.norm(u);v=np.cross(axis,u)
        bases[i]=np.column_stack((u,v))
    return bases

def fit_coupled_assembly(residual,bases,limits,initial,tolerance):
    """One static offset vector and one free closure seed per probe.
    Probe seeds are motion DOFs, not changing geometry. Only the first seed
    is returned to the independent 81-phase continuation. Report rank before
    regularization; minimum-change priors do not create physical constraints.
    """
    ids=list(bases);sizes=[bases[i].shape[1] for i in ids];n=sum(sizes)
    start=np.asarray(initial,dtype=float).copy();shape=start.shape
    def offsets(q):
        out={};p=0
        for i,s in zip(ids,sizes):out[i]=bases[i]@q[p:p+s];p+=s
        return out
    def physical(z):return np.asarray(residual(offsets(z[:n]),z[n:].reshape(shape)),dtype=float)
    z0=np.r_[np.zeros(n),start.ravel()]
    before=physical(z0)
    if not np.isfinite(before).all():raise ValueError("Nonfinite assembly residual")
    maximum=lambda x:float(np.max(np.abs(x))) if len(x) else 0.
    report={"mode":"coupled_static_offsets_and_probe_closure","candidates":ids,
        "static_unknown_count":n,"motion_unknown_count":int(start.size),
        "initial_max_coordinate_residual":maximum(before),
        "policy_limits_scene_length":dict(zip(ids,limits)),"applied":False}
    if not len(z0) or maximum(before)<=tolerance/np.sqrt(3):
        report.update(status="no_adjustment_needed" if maximum(before)<=tolerance/np.sqrt(3) else "no_eligible_dofs",
            final_max_coordinate_residual=maximum(before),offsets={})
        return offsets(np.zeros(n)),start,report
    b=np.concatenate([np.full(s,l/np.sqrt(s)) for s,l in zip(sizes,limits)]) if n else np.empty(0)
    if not np.isfinite(b).all() or np.any(b<=0):raise ValueError("Invalid assembly bounds")
    # Continuation seeds are only softly regularized, not clamped to geometry
    # displacement bounds. Static translations alone have hard bounds.
    def objective(z):
        return np.r_[physical(z),1e-7*z[:n],1e-9*(z[n:]-start.ravel())]
    fit=least_squares(objective,z0,bounds=(np.r_[-b,np.full(start.size,-np.inf)],np.r_[b,np.full(start.size,np.inf)]),
        max_nfev=500,ftol=1e-13,xtol=1e-13,gtol=1e-13)
    actual=physical(fit.x);good=bool(fit.success and maximum(actual)<=tolerance/np.sqrt(3))
    jac=fit.jac[:len(before)]
    sv=np.linalg.svd(jac,compute_uv=False)
    threshold=max(jac.shape)*np.finfo(float).eps*max(float(sv[0]) if len(sv) else 0.,1.)
    # A numerical finite-difference Jacobian can obscure exact gauge modes.
    # Report a separate practical threshold instead of inflating rank.
    practical=max(threshold,1e-7*max(float(sv[0]) if len(sv) else 0.,1.))
    rank=int(np.sum(sv>practical))
    proposed=offsets(fit.x[:n])
    report.update(status="candidate_closed" if good else "candidate_rejected",
        final_max_coordinate_residual=maximum(actual),converged=bool(fit.success),
        offsets={i:v.tolist() for i,v in proposed.items()},
        displacement_norms={i:float(np.linalg.norm(v)) for i,v in proposed.items()},
        physical_jacobian_rank=rank,unknown_count=len(z0),physical_rank_threshold=practical,
        physical_singular_values=sv.tolist(),physical_nullity=len(z0)-rank,
        regularized_rank=int(np.linalg.matrix_rank(fit.jac)),applied=good,
        scientific_verification="not_performed")
    return (proposed if good else offsets(np.zeros(n))), (fit.x[n:].reshape(shape) if good else start),report
