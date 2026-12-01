"""Non-destructive reconciliation of explicitly requested physical interfaces.

Matrices and bounds come from the assembled renderer, not guesses about offsets.
Only explicit justified requests may change interface ownership or hierarchy; meshes and unrelated anchors are preserved.
"""
import math
import numpy as np
from pydantic import Field
from .structural_scene3d import Strict, Graph, Vec, anchor_inventory, order
from .physical_behavior import Id, PhysicalBehaviorModel, canonicalize_anchors, same_interface

class NewAnchor(Strict):
    id: Id
    component_id: Id
    local_point: Vec
    functional_role: str=Field(default="",max_length=500)
    justification: str=Field(default="",max_length=1000)

class OwnershipTransfer(Strict):
    anchor_id: Id
    from_component_id: Id
    to_component_id: Id
    justification: str=Field(default="",max_length=1000)

class ReparentRequest(Strict):
    component_id: Id
    new_parent_id: Id|None
    justification: str=Field(min_length=1,max_length=1000)

class SpatialInterfaces(Strict):
    new_anchors: list[NewAnchor]=Field(default_factory=list,max_length=64)
    ownership_transfers: list[OwnershipTransfer]=Field(default_factory=list,max_length=64)
    reparent_requests: list[ReparentRequest]=Field(default_factory=list,max_length=64)

class BehaviorProposal(PhysicalBehaviorModel):
    proposed_spatial_interfaces: SpatialInterfaces=Field(default_factory=SpatialInterfaces)

def matrix(frame):
    # Three.js Matrix4.toArray is column-major.
    m=np.asarray(frame["matrix_world"],dtype=float).reshape((4,4),order="F")
    if not np.isfinite(m).all() or not np.allclose(m[3],[0,0,0,1]):
        raise ValueError("Invalid affine rest matrix")
    return m

def point(m,p):
    q=m@np.array([*p,1.],dtype=float)
    if not np.isfinite(q).all() or abs(q[3])<1e-12:
        raise ValueError("Invalid transformed interface point")
    return (q[:3]/q[3]).tolist()

def classify(p,frame,justification):
    b=frame.get("local_bounds")
    if b is None:return "geometry_bounds_unavailable"
    q=np.array(p);lo=np.array(b["min"]);hi=np.array(b["max"])
    tol=1e-7*max(1.,float(np.max(np.abs([lo,hi]))))
    if np.any(q<lo-tol) or np.any(q>hi+tol):
        return "outside_with_justification" if justification.strip() else "outside_without_justification"
    if np.any(np.abs(q-lo)<=tol) or np.any(np.abs(q-hi)<=tol):
        return "on_boundary"
    return "inside_geometry"

def rigid_local_pose(local):
    """The graph stores translation + XYZ Euler rotation, not arbitrary affine
    shear or scale. Reject unrepresentable matrices instead of losing pose."""
    r=local[:3,:3]
    if not np.allclose(r.T@r,np.eye(3),rtol=1e-8,atol=1e-8) or not math.isclose(float(np.linalg.det(r)),1.,abs_tol=1e-8):
        raise ValueError("New local pose contains scale, reflection or shear unsupported by this graph")
    y=math.asin(float(np.clip(r[0,2],-1,1)))
    if abs(r[0,2])<1-1e-12:
        x=math.atan2(-r[1,2],r[2,2]);z=math.atan2(-r[0,1],r[0,0])
    else:x=math.atan2(r[2,1],r[1,1]);z=0.
    cx,sx=math.cos(x),math.sin(x);cy,sy=math.cos(y),math.sin(y);cz,sz=math.cos(z),math.sin(z)
    rx=np.array([[1,0,0],[0,cx,-sx],[0,sx,cx]])
    ry=np.array([[cy,0,sy],[0,1,0],[-sy,0,cy]])
    rz=np.array([[cz,-sz,0],[sz,cz,0],[0,0,1]])
    reconstructed=np.eye(4);reconstructed[:3,:3]=rx@ry@rz;reconstructed[:3,3]=local[:3,3]
    if not np.allclose(local,reconstructed,rtol=1e-8,atol=1e-8):raise ValueError("XYZ pose reconstruction failed")
    return local[:3,3].tolist(),[x,y,z],reconstructed

def verify_rest_frames(before,after):
    """Compare actual assembled matrices and own-mesh local bounds, all parts."""
    old={f["id"]:f for f in before};new={f["id"]:f for f in after};rows=[]
    for i in sorted(set(old)|set(new)):
        row={"component_id":i,"pose_preserved":False,"bounds_preserved":False}
        if i in old and i in new:
            a,b=matrix(old[i]),matrix(new[i])
            row["matrix_max_abs_error"]=float(np.max(np.abs(a-b)))
            row["pose_preserved"]=bool(np.allclose(a,b,rtol=1e-8,atol=1e-7))
            x,y=old[i].get("local_bounds"),new[i].get("local_bounds")
            row["bounds_preserved"]=(x is None and y is None) or (x is not None and y is not None and all(np.allclose(x[k],y[k],rtol=1e-7,atol=1e-7) for k in ("min","max")))
        rows.append(row)
    return {"all_preserved":bool(rows) and all(r["pose_preserved"] and r["bounds_preserved"] for r in rows),"components":rows,"method":"actual_assembled_rest_frames"}

def reconcile(graph,proposal,frames):
    """Return new graph, canonical behavior and complete audit. Never mutate inputs.

    Invalid requests are reported and left unapplied. Valid independent requests
    survive. Only explicit requests can change ownership or coordinates.
    """
    raw=graph.model_dump(mode="json")
    parts={p["id"]:p for p in raw["parts"]}
    inventory={a["id"]:a for a in anchor_inventory(graph)}
    frame_map={f["id"]:f for f in frames}
    req=proposal.proposed_spatial_interfaces
    records=[];changed=set();seen=set()
    def failure(kind,i,reason,request,classification="unresolved"):
        records.append({"operation":kind,"anchor_id":i,"applied":False,"status":"unapplied",
                        "spatial_classification":classification,"reason":reason,"request":request})
    for kind,items in (("add",req.new_anchors),("transfer",req.ownership_transfers)):
        for r in items:
            request=r.model_dump(mode="json")
            i=r.id if kind=="add" else r.anchor_id
            owner=r.component_id if kind=="add" else r.to_component_id
            old=inventory.get(i)
            if kind=="add" and old is not None:
                equal=same_interface(request,old)
                records.append({"operation":kind,"anchor_id":i,"applied":False,
                                "status":"already_present_idempotent" if equal else "conflict_preserved_original",
                                "existing":old,"request":request,
                                "reason":"Canonical anchor already present" if equal else "Existing anchor is immutable; use a distinct ID or explicit ownership transfer."})
                continue
            if i in seen:
                failure(kind,i,"duplicate interface request",request);continue
            seen.add(i)
            if owner not in parts or (kind=="transfer" and r.from_component_id not in parts):
                failure(kind,i,"invalid component reference",request,"invalid_component");continue
            if owner not in frame_map:
                failure(kind,i,"missing assembled rest frame",request);continue
            if kind=="transfer" and (old is None or old["component_id"]!=r.from_component_id or owner==r.from_component_id):
                failure(kind,i,"transfer must identify the actual distinct current owner",request);continue
            if kind=="transfer" and not r.justification.strip():
                failure(kind,i,"ownership transfer requires justification",request);continue
            if len(parts[owner]["named_anchors"])>=16:
                failure(kind,i,"component anchor capacity exceeded",request);continue
            try:
                dst=matrix(frame_map[owner])
                if kind=="add":
                    local=list(r.local_point);world=point(dst,local);before=None
                else:
                    src=matrix(frame_map[r.from_component_id])
                    before=list(old["local_point"]);world=point(src,before)
                    local=point(np.linalg.inv(dst),world)
                after_world=point(dst,local)
                residual=math.dist(world,after_world)
                if residual>1e-8*max(1.,math.hypot(*world)):
                    raise ValueError("World point preservation failed")
                classification=classify(local,frame_map[owner],r.justification)
            except (ValueError,KeyError,np.linalg.LinAlgError) as exc:
                failure(kind,i,str(exc),request);continue
            previous=None
            if kind=="transfer":
                source=parts[r.from_component_id]["named_anchors"]
                previous=next(a for a in source if a["id"]==i)
                source.remove(previous)
            new={"id":i,"local_point":local,"origin":"behavior_reconciled",
                 "functional_role":r.functional_role if kind=="add" else previous.get("functional_role",""),
                 "justification":r.justification}
            parts[owner]["named_anchors"].append(new)
            changed.add(i)
            records.append({"operation":kind,"anchor_id":i,"applied":True,"status":"applied","origin":"behavior_reconciled",
                            "from_component_id":old["component_id"] if old else None,"to_component_id":owner,
                            "justification":r.justification,"spatial_classification":classification,
                            "before_local":before,"world":world,"after_local":local,"after_world":after_world,
                            "world_displacement":residual,"previous_anchor":previous,"new_anchor":new})
    # Reparenting changes transform inheritance but must keep the entire
    # assembled rest pose. Original world matrices remain authoritative for
    # every request; a successfully reparented parent retains that same pose.
    reparent_counts={}
    for r in req.reparent_requests:reparent_counts[r.component_id]=reparent_counts.get(r.component_id,0)+1
    for r in req.reparent_requests:
        i=r.component_id;parent=r.new_parent_id;request=r.model_dump(mode="json")
        row={"operation":"reparent","component_id":i,"request":request,"applied":False,"status":"unapplied"}
        records.append(row)
        try:
            if i not in parts or (parent is not None and parent not in parts):raise ValueError("Unknown component or parent")
            if reparent_counts[i]>1:raise ValueError("Duplicate reparent requests")
            if not r.justification.strip():raise ValueError("Explicit reparent justification required")
            p=parts[i];old=p.copy()
            row["old_parent_id"]=old["parent_id"];row["new_parent_id"]=parent
            if parent==old["parent_id"]:
                row["status"]="already_present_idempotent";continue
            world=matrix(frame_map[i]);parent_world=matrix(frame_map[parent]) if parent is not None else np.eye(4)
            local=np.linalg.inv(parent_world)@world
            offset,rotation,reconstructed=rigid_local_pose(local)
            # Check both parent and attachment ordering before any mutation.
            def dependencies(k):
                q=parts[k]
                if k==i:return [parent] if parent is not None else []
                return [x for x in (q["parent_id"],q["attachment"]["target_id"] if q["attachment"] else None) if x is not None]
            order(parts,dependencies)
            computed=parent_world@reconstructed
            if not np.allclose(world,computed,rtol=1e-8,atol=1e-7):raise ValueError("World pose preservation failed")
            p.update(parent_id=parent,local_offset=offset,rotation=rotation,attachment=None)
            row.update({"applied":True,"status":"applied","old_local_offset":old["local_offset"],"old_rotation":old["rotation"],
                        "baked_attachment":old["attachment"],"new_local_offset":offset,"new_rotation":rotation,
                        "world_matrix_before":world.flatten(order="F").tolist(),"world_matrix_predicted_after":computed.flatten(order="F").tolist(),
                        "matrix_max_abs_error":float(np.max(np.abs(world-computed))),"local_bounds_before":frame_map[i].get("local_bounds"),
                        "pose_verification":"analytic_only_until_renderer_reassembles"})
        except (ValueError,KeyError,np.linalg.LinAlgError) as exc:row["reason"]=str(exc)
    merged=Graph.model_validate(raw)
    behavior,resolution=canonicalize_anchors(proposal,merged,previous_graph=graph)
    report={"requests":records,"applied":sum(x["applied"] for x in records),
            "unapplied":sum(not x["applied"] and x["status"]!="already_present_idempotent" for x in records),
            "idempotent":sum(x["status"]=="already_present_idempotent" for x in records),
            "canonical_anchor_resolution":resolution,
            "geometry_unchanged":graph.model_dump(exclude={"parts"})==merged.model_dump(exclude={"parts"}) and
              [p.model_dump(exclude={"named_anchors"}) for p in graph.parts]==[p.model_dump(exclude={"named_anchors"}) for p in merged.parts],
            "requires_review":resolution["requires_review"] or any((not x["applied"] and x["status"]!="already_present_idempotent") or x.get("spatial_classification") in ("outside_without_justification","geometry_bounds_unavailable") for x in records),
            "mesh_geometry_unchanged":[p.model_dump(exclude={"named_anchors","parent_id","local_offset","rotation","attachment"}) for p in graph.parts]==[p.model_dump(exclude={"named_anchors","parent_id","local_offset","rotation","attachment"}) for p in merged.parts],
            "scientific_verification":"not_performed"}
    return merged,behavior,report
