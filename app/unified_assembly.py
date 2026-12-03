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
