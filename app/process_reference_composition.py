"""Reference-preserving process composition, never invented anatomical registration.

Overlay is permitted only after conservative geometry checks against an actual
source envelope and all loaded source surfaces. Otherwise use separate labeled
comparison views with no anatomical registration claim.
"""
import copy
import numpy as np
from app.process_scene_recovery import compile_recovered,actor_radius,LIBRARY as OLD_LIBRARY,GUIDE as OLD_GUIDE
from app.process_geometry import posed,cap_triangles,hits,clearance,in_envelope

LIBRARY={**OLD_LIBRARY,
 "hybrid":{"operation":"retain source anatomy and show separately colored illustrative internal actors and constructed passages in the same coordinates, subject to actual envelope and surface clearance checks","limits":"Contained in a geometric envelope does not prove anatomical lumen; no artificial entry through closed meshes."},
 "comparison":{"operation":"show retrieved reference and unregistered functional schematic simultaneously in distinct views","limits":"Separate visual explanations, not a fused anatomical model."}}
GUIDE=OLD_GUIDE+(
 " Prefer source-bound animation using the existing collision guard. Next prefer representation='hybrid': keep actual source geometry visible, use a separate colored conceptual overlay, choose one exact source envelope_component, and author only supported interior events. "
 " Hybrid constructed coordinates use source-world coordinates; route radius and actor sizes must fit the inspected envelope and avoid all source triangle surfaces. "
 " A closed exterior mesh cannot demonstrate entry through an actual inlet; explain omitted entry rather than fabricate it. "
 " If the overlay is not geometrically feasible, use representation='schematic'; this now renders as a simultaneous, explicitly unregistered reference and schematic comparison, never as a replacement for anatomy. "
 " Prefer meaningful named participants, stages and distinct visual changes. Do not mistake a generic passage for a complete organ or a scientific mechanism."
)
MAX_WORK=45_000_000

def _guard_hybrid(out,geometry,anchor):
    if anchor not in geometry:raise ValueError("Hybrid requires an exact loaded envelope_component")
    if geometry[anchor]["loops"] is None:raise ValueError("Hybrid envelope topology unclassifiable")
    phase0=out["phases"][0]
    tris={gid:posed(d,gid,phase0)[d["faces"]] for gid,d in geometry.items()}
    caps=cap_triangles(geometry[anchor],anchor,phase0)
    sealed=np.concatenate([tris[anchor],caps],axis=0)
    alltri=np.concatenate(list(tris.values()),axis=0)
    definitions={a["id"]:a for a in out["process_scene"]["actors"]}
    # Route-bound actors follow already checked complete conduits and fit
    # their radius by compile_recovered; avoid redundant high-poly queries.
    route_ids={a['actor'] for phase in out['phases'] for a in phase['process_instances'] if 'route_progress' in a}
    # Actor histories and the actual complete constructed conduit segments
    # are checked, including gaps between samples via conservative clearance.
    paths=[]
    for route in out["process_scene"].get("conduits",[]):
        radius=route["radius"]+.005 # visible endpoint rim allowance
        paths.append(("conduit:"+route["id"],[(np.asarray(p,float),radius) for p in route["points"]]))
    for aid,a in definitions.items():
        if aid in route_ids:continue
        for j in range(a["count"]):
            seq=[]
            for phase in out["phases"]:
                item=next(x for x in phase["process_instances"] if x["id"]==aid+":"+str(j))
                if not item["visible"]:
                    if seq:paths.append((aid,seq));seq=[]
                    continue
                seq.append((np.asarray(item["position"],float),actor_radius(a,item["scale"])))
            if seq:paths.append((aid,seq))
    # Limit repeated expensive mesh tests; never fall back to unverified overlay.
    count=sum(len(seq)+sum(max(1,int(np.ceil(np.linalg.norm(b-a)/.03))) for (a,_),(b,_) in zip(seq,seq[1:])) for _,seq in paths)
    if count*(len(alltri)+len(sealed))>MAX_WORK:raise ValueError("Hybrid mesh validation exceeds bounded work; use separate reference/schematic comparison")
    checked=0
    for name,seq in paths:
        for point,radius in seq:
            if in_envelope(point,sealed) is not True:raise ValueError(name+" lies outside or ambiguously within the actual source envelope at "+str(point.round(4).tolist()))
            if clearance(point,alltri,radius+.001)<radius-1e-6:raise ValueError(name+" intersects actual source surfaces at "+str(point.round(4).tolist()))
            checked+=1
        for (a,ra),(b,rb) in zip(seq,seq[1:]):
            # Split long conduit segments into bounded samples; check
            # midpoint sphere contains entire subsegment and its radius.
            n=max(1,int(np.ceil(np.linalg.norm(b-a)/.03)))
            for j in range(n):
                p=a+(b-a)*j/n;q=a+(b-a)*(j+1)/n;mid=(p+q)/2
                margin=max(ra,rb)+np.linalg.norm(q-p)/2
                if clearance(mid,alltri,margin+.001)<margin-1e-6 or in_envelope(mid,sealed) is not True:
                    raise ValueError(name+" crosses or lacks clearance in the actual source envelope near "+str(mid.round(4).tolist()))
                checked+=1
    if not checked:raise ValueError("Hybrid requires actual checked visible material or passage")
    return {"status":"hybrid_envelope_checked","checked":checked,"violations":[],"envelope_component":anchor,
            "scope":"Actual exterior-envelope and all loaded triangle-surface clearance, not verified anatomical lumens or physical contact."}

def enrich_geometry_inventory(geometry,inventory,phase):
    """Supply source-world interior samples without assuming actual lumens.

    Sample a bounded set of dense source envelopes only when the existing
    low-resolution inspection has not provided candidates.
    """
    from itertools import product
    candidates=sorted(geometry,key=lambda g:float(np.prod(np.maximum(geometry[g]["bounds"][1]-geometry[g]["bounds"][0],1e-9))),reverse=True)
    budget=12_000_000
    for gid in candidates:
        d=geometry[gid];item=inventory[gid]
        lo,hi=d["bounds"];extent=np.maximum(hi-lo,1e-9)
        for sample in item["interior_envelope_samples"]:
            sample["source_world"]=(lo+np.asarray(sample["bbox"])*extent).round(5).tolist()
        if item["interior_envelope_samples"] or d["loops"] is None:continue
        cost=27*4*len(d["faces"])
        if cost>budget:continue
        budget-=cost
        tri=posed(d,gid,phase)[d["faces"]];cap=cap_triangles(d,gid,phase)
        sealed=np.concatenate([tri,cap],axis=0)
        samples=[]
        for f in product((.2,.5,.8),repeat=3):
            p=lo+np.asarray(f)*extent
            if in_envelope(p,sealed) is True:
                r=clearance(p,tri,.25)
                if r>=.012:samples.append({"bbox":list(f),"source_world":p.round(5).tolist(),"surface_clearance":round(r,4)})
        item["interior_envelope_samples"]=sorted(samples,key=lambda s:-s["surface_clearance"])[:12]
    return inventory

def compile_reference_scene(track,bounds,plan,evidence,geometry):
    mode=plan.get("representation","source")
    if mode!="hybrid":
        out,report=compile_recovered(track,bounds,plan,evidence,geometry)
        if mode=="schematic" and report["decision"]=="scene":
            out["process_scene"]["reference_layout"]="comparison"
            report["reference_layout"]="comparison"
            report["scope"]="Independent functional schematic alongside original reference; not anatomically registered."
        return out,report
    if plan.get("decision")!="scene":raise ValueError("Hybrid requires a scene")
    p=copy.deepcopy(plan)
    p["representation"]="schematic"
    anchor=p.pop("envelope_component",None)
    if not isinstance(anchor,str) or anchor not in geometry:raise ValueError("Hybrid requires an exact loaded envelope_component")
    # Use existing schematic compiler without bypassing its route constraints.
    # Hybrid source cannot move: envelope validation uses static source surfaces.
    out,report=compile_recovered(track,bounds,p,evidence,geometry)
    audit=_guard_hybrid(out,geometry,anchor)
    spec=out["process_scene"]
    spec.update(representation="hybrid",reference_layout="overlay",envelope_component=anchor,
                reveal={gid:{"mode":"transparent","opacity":.28} for gid in geometry},
                scope="Original source anatomy with distinct illustrative overlay; checked exterior envelope, not verified anatomical lumen or physical solver.")
    # Coordinate-only regions must not render unrelated wireframe around anatomy.
    for r in spec.get("regions",[]):r["style"]="hidden"
    report.update(representation="hybrid",reference_layout="overlay",geometry_guard=audit,scope=spec["scope"])
    return out,report
