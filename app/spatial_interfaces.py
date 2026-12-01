"""Non-destructive reconciliation of explicitly requested physical interfaces.

Matrices and bounds come from the assembled renderer, not guesses about offsets.
No geometry, motion code, parent transforms or unrelated anchors are changed.
"""
import math
import numpy as np
from pydantic import Field
from .structural_scene3d import Strict, Graph, Vec, anchor_inventory
from .physical_behavior import Id, PhysicalBehaviorModel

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

class SpatialInterfaces(Strict):
    new_anchors: list[NewAnchor]=Field(default_factory=list,max_length=64)
    ownership_transfers: list[OwnershipTransfer]=Field(default_factory=list,max_length=64)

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
        records.append({"operation":kind,"anchor_id":i,"applied":False,
                        "spatial_classification":classification,"reason":reason,"request":request})
    for kind,items in (("add",req.new_anchors),("transfer",req.ownership_transfers)):
        for r in items:
            request=r.model_dump(mode="json")
            i=r.id if kind=="add" else r.anchor_id
            owner=r.component_id if kind=="add" else r.to_component_id
            if i in seen:
                failure(kind,i,"duplicate interface request",request);continue
            seen.add(i)
            if owner not in parts or (kind=="transfer" and r.from_component_id not in parts):
                failure(kind,i,"invalid component reference",request,"invalid_component");continue
            if owner not in frame_map:
                failure(kind,i,"missing assembled rest frame",request);continue
            old=inventory.get(i)
            if kind=="add" and old is not None:
                failure(kind,i,"cannot overwrite existing anchor",request);continue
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
            records.append({"operation":kind,"anchor_id":i,"applied":True,"origin":"behavior_reconciled",
                            "from_component_id":old["component_id"] if old else None,"to_component_id":owner,
                            "justification":r.justification,"spatial_classification":classification,
                            "before_local":before,"world":world,"after_local":local,"after_world":after_world,
                            "world_displacement":residual,"previous_anchor":previous,"new_anchor":new})
    merged=Graph.model_validate(raw)
    canonical={a["id"]:a for a in anchor_inventory(merged)}
    behavior=proposal.model_dump(mode="json",exclude={"proposed_spatial_interfaces"})
    # Canonicalize only explicitly modified interfaces; never silently repair
    # an unrelated mismatched locked anchor.
    for a in behavior["anchors"]:
        if a["id"] in changed:a.update(canonical[a["id"]])
    present={a["id"] for a in behavior["anchors"]}
    behavior["anchors"].extend(canonical[i] for i in sorted(changed-present))
    report={"requests":records,"applied":sum(x["applied"] for x in records),
            "unapplied":sum(not x["applied"] for x in records),
            "geometry_unchanged":graph.model_dump(exclude={"parts"})==merged.model_dump(exclude={"parts"}) and
              [p.model_dump(exclude={"named_anchors"}) for p in graph.parts]==[p.model_dump(exclude={"named_anchors"}) for p in merged.parts],
            "requires_review":any(not x["applied"] or x.get("spatial_classification") in ("outside_without_justification","geometry_bounds_unavailable") for x in records),
            "scientific_verification":"not_performed"}
    return merged,PhysicalBehaviorModel.model_validate(behavior),report
