"""Geometry-based guard for illustrative transported material.

The immutable rendered triangle surface is the reference. Boundary loops are
geometric openings, not anatomically identified ports. Temporary caps are
used only to classify the exterior envelope; they are never rendered or
claimed to be an actual lumen. No contact/fluid/tissue solver.
"""
import math
from collections import defaultdict
import numpy as np
import trimesh

MAX_TRIANGLES=120000
MAX_CHECKS=35000000
EPS=1e-8

def apply(points,matrix):
    m=np.asarray(matrix,float)
    return points@m[:3,:3].T+m[:3,3]

def hits(a,b,tri):
    """Finite center-segment/triangle intersections, ignoring virtual caps."""
    d=b-a
    if np.linalg.norm(d)<EPS or not len(tri):return np.empty(0)
    mask=np.all(tri.max(1)>=np.minimum(a,b)-EPS,axis=1)&np.all(tri.min(1)<=np.maximum(a,b)+EPS,axis=1)
    tri=tri[mask]
    if not len(tri):return np.empty(0)
    e1=tri[:,1]-tri[:,0];e2=tri[:,2]-tri[:,0];p=np.cross(d,e2)
    det=np.einsum("ij,ij->i",e1,p);ok=np.abs(det)>1e-12
    inv=np.divide(1.,det,out=np.zeros_like(det),where=ok)
    q=a-tri[:,0];u=np.einsum("ij,ij->i",q,p)*inv
    r=np.cross(q,e1);v=r@d*inv;t=np.einsum("ij,ij->i",e2,r)*inv
    raw=np.sort(t[ok&(u>=-EPS)&(v>=-EPS)&(u+v<=1+EPS)&(t>=0)&(t<=1)])
    return raw[np.r_[True,np.diff(raw)>1e-6]] if len(raw) else raw

def clearance(point,tri,limit):
    """Exact nearest surface distance within a conservative search radius."""
    if not len(tri):return float("inf")
    lo=tri.min(1);hi=tri.max(1)
    delta=np.maximum(np.maximum(lo-point,point-hi),0)
    subset=tri[np.einsum("ij,ij->i",delta,delta)<=limit*limit]
    if not len(subset):return limit
    near=trimesh.triangles.closest_point(subset,np.broadcast_to(point,(len(subset),3)))
    return min(limit,float(np.linalg.norm(near-point,axis=1).min()))

def loops_for(mesh):
    # Merge duplicated glTF attribute vertices for topology only. The
    # original vertex and triangle arrays are retained for intersections.
    m=mesh.copy();m.merge_vertices(merge_tex=True,merge_norm=True)
    edges,counts=np.unique(m.edges_sorted,axis=0,return_counts=True)
    if np.any(counts>2):return None
    graph=defaultdict(set)
    for i,j in edges[counts==1]:
        graph[int(i)].add(int(j));graph[int(j)].add(int(i))
    if any(len(v)!=2 for v in graph.values()):return None
    loops=[]
    while graph:
        start=min(graph);ring=[start];prev=None;cur=start
        while True:
            nxt=min(graph[cur]-({prev} if prev is not None else set()))
            if nxt==start:break
            if nxt in ring:return None
            ring.append(nxt);prev,cur=cur,nxt
        for idx in ring:del graph[idx]
        if len(ring)<3:return None
        pts=np.asarray(m.vertices[ring],float)
        center=pts.mean(0);_,_,vh=np.linalg.svd(pts-center,full_matrices=False)
        normal=vh[-1];r=float(np.linalg.norm(pts-center,axis=1).max())
        if r<EPS or np.max(np.abs((pts-center)@normal))>max(.002,.2*r):return None
        # Only simple, convex, approximately planar loops support the
        # temporary fan cap used for envelope classification.
        xy=(pts-center)@vh[:2].T
        cross=np.cross(np.roll(xy,-1,axis=0)-xy,np.roll(xy,-2,axis=0)-np.roll(xy,-1,axis=0))
        if np.any(cross>1e-10) and np.any(cross<-1e-10):return None
        edge=np.roll(pts,-1,axis=0)-pts
        w=np.clip(np.einsum("ij,ij->i",center-pts,edge)/np.maximum(np.einsum("ij,ij->i",edge,edge),1e-20),0,1)
        radius=float(np.linalg.norm(pts+w[:,None]*edge-center,axis=1).min())
        loops.append({"points":pts,"center":center,"normal":normal,"clearance_radius":radius})
    return loops

def mesh_data(path,track):
    scene=trimesh.load(str(path),file_type="glb",force="scene",process=False)
    result={}
    for gid in track["meshes"]:
        if gid not in scene.graph.nodes_geometry:raise ValueError("Missing exact mesh node "+gid)
        _,name=scene.graph[gid];mesh=scene.geometry[name]
        if not isinstance(mesh,trimesh.Trimesh):raise ValueError("Nontriangle source "+gid)
        vertices=np.asarray(mesh.vertices,float);faces=np.asarray(mesh.faces,int)
        if not len(faces) or not np.isfinite(vertices).all():raise ValueError("Invalid source mesh "+gid)
        # The viewer reads source-local positions and overrides node matrices
        # from track; do not apply the GLB node transform a second time.
        base=np.asarray(track["phases"][0]["world_transforms"][gid],float)
        world=apply(vertices,base)
        topology=trimesh.Trimesh(vertices=world,faces=faces,process=False)
        result[gid]={"vertices":vertices,"faces":faces,"base":base,"loops":loops_for(topology) if len(faces)<=MAX_TRIANGLES else None,"bounds":[world.min(0),world.max(0)]}
    return result

def deform_world(points,gid,phase):
    points=np.asarray(points,float).copy()
    for field in phase.get("wave_fields",[]):
        if gid not in field["components"]:continue
        rel=points-np.asarray(field["origin"]);axis=np.asarray(field["axis"]);ax=rel@axis
        weight=field["strength"]*np.exp(-.5*((ax-field["center"])/field["width"])**2)
        points+=weight[:,None]*(rel-ax[:,None]*axis)
    return points

def posed(data,gid,phase):
    world=apply(data["vertices"],data["base"])
    world=deform_world(world,gid,phase)
    return apply(world,np.asarray(phase["world_transforms"][gid])@np.linalg.inv(data["base"]))

def cap_triangles(data,gid,phase):
    if data["loops"] is None:return None
    caps=[]
    transform=np.asarray(phase["world_transforms"][gid])@np.linalg.inv(data["base"])
    for loop in data["loops"]:
        pts=apply(deform_world(loop["points"],gid,phase),transform)
        center=apply(deform_world(loop["center"][None,:],gid,phase),transform)[0]
        caps.extend(np.stack([np.repeat(center[None,:],len(pts),axis=0),pts,np.roll(pts,-1,axis=0)],axis=1))
    return np.asarray(caps).reshape(-1,3,3)

def in_envelope(point,tri):
    # Multiple directions reduce edge/vertex parity ambiguity. If the
    # classifications disagree, report unknown rather than guess.
    far=max(4.,float(np.linalg.norm(tri.reshape(-1,3)-point,axis=1).max())+1)
    votes=[]
    for d in ([1,.371,.217],[-.173,1,.419],[.237,-.311,1]):
        v=np.asarray(d);v=v/np.linalg.norm(v)
        votes.append(len(hits(point,point+v*far,tri))%2==1)
    return votes[0] if len(set(votes))==1 else None

def inspect_geometry(data):
    """Give the AI actual openings and sampled exterior-envelope waypoints."""
    inventory={}
    from itertools import product
    for gid,d in data.items():
        lo,hi=d["bounds"];extent=np.maximum(hi-lo,EPS)
        loops=d["loops"]
        item={"scope":"Triangle surface only; boundary loops are unverified geometric openings, not anatomical entrances.",
              "triangles":len(d["faces"]),"envelope_classifiable":loops is not None,"boundary_loops":[],"interior_envelope_samples":[]}
        if loops is not None:
            for i,l in enumerate(loops):
                item["boundary_loops"].append({"id":gid+":opening:"+str(i),"center_bbox":((l["center"]-lo)/extent).round(4).tolist(),"normal_source":l["normal"].round(4).tolist(),"clearance_radius":round(l["clearance_radius"],5)})
            # Bound the inspection cost for large references. No inferred
            # centerline; sampled points only, no guarantee between them.
            if len(d["faces"])<=12000:
                phase={"world_transforms":{gid:d["base"].tolist()}}
                tri=posed(d,gid,phase)[d["faces"]];cap=cap_triangles(d,gid,phase)
                sealed=np.concatenate([tri,cap],axis=0)
                candidates=[]
                for f in product(np.linspace(.1,.9,5),repeat=3):
                    point=lo+np.asarray(f)*extent
                    if in_envelope(point,sealed) is True:
                        radius=clearance(point,tri,.25)
                        if radius>=.012:candidates.append({"bbox":list(f),"surface_clearance":round(radius,4)})
                item["interior_envelope_samples"]=sorted(candidates,key=lambda x:-x["surface_clearance"])[:24]
        inventory[gid]=item
    return inventory

def audit_scene(data,track,plan):
    """Check source-bound internal paths against actual posed surface triangles.

    Check every visible sample and center segment. Clearance uses a bounding
    sphere and a conservative half-step plus vertex-motion margin; it can
    reject otherwise valid close fits. These checks are not proof of lumen,
    tissue collision physics, or continuous-time deformation.
    """
    if not track.get("process_scene"):return {"status":"not_applicable","checked":0,"violations":[],"paths":[]}
    phases=track["phases"];spec=track["process_scene"]
    definitions={a["id"]:a for a in spec["actors"]}
    by_actor={a["id"]:a for a in plan.get("actors",[])}
    relevant={aid:sorted({a.get("anchor"),*[k.get("anchor",a.get("anchor")) for k in a["keyframes"]]}&set(data)) for aid,a in by_actor.items() if a.get("internal") is True}
    # An internal actor in an independently authored region is not thereby
    # an internal source path. Require spatial separation from real geometry.
    for aid,a in by_actor.items():
        if a.get("internal") is not True:continue
        if not relevant[aid]:
            for phase in phases:
                for item in phase.get("process_instances",[]):
                    if item["actor"]!=aid or not item["visible"]:continue
                    p=np.asarray(item["position"]);radius=max(definitions[aid]["size"])*item["scale"]/2
                    if any(np.all(p+radius>=d["bounds"][0]) and np.all(p-radius<=d["bounds"][1]) for d in data.values()):
                        return {"status":"rejected","checked":0,"paths":[],"violations":["Independent schematic internal actor overlaps actual source geometry; keep schematic region separate or author a checked source-bound route"]}
    pairs=sum(definitions[aid]["count"]*len(phases)*sum(len(data[g]["faces"]) for g in gids) for aid,gids in relevant.items())
    if pairs>MAX_CHECKS:return {"status":"unverified","checked":0,"violations":["Internal geometry check exceeds bounded triangle budget"],"paths":[]}
    violations=[];paths=[];checked=0
    for aid,gids in relevant.items():
        a=definitions[aid]
        if not gids:
            paths.append({"actor":aid,"status":"schematic_region_only","scope":"No source anatomical path checked"})
            continue
        for gid in gids:
            d=data[gid];last_vertices=None;last={};crossings=[];near=[];unknown=[];envelope=[];transition=[]
            for i,phase in enumerate(phases):
                vertices=posed(d,gid,phase);tri=vertices[d["faces"]]
                caps=cap_triangles(d,gid,phase)
                sealed=None if caps is None else np.concatenate([tri,caps],axis=0)
                move=0. if last_vertices is None else float(np.linalg.norm(vertices-last_vertices,axis=1).max())
                for item in phase.get("process_instances",[]):
                    if item["actor"]!=aid:continue
                    ident=item["id"]
                    if not item["visible"]:last.pop(ident,None);continue
                    p=np.asarray(item["position"],float);radius=float(max(a["size"]))*item["scale"]/2
                    # Capsule geometry is twice its nominal length.
                    if a["shape"]=="capsule":radius=max(radius,a["size"][1]*item["scale"])
                    old=last.get(ident)
                    distance=clearance(p,tri,radius+.001)
                    if distance<radius-1e-6:near.append([i,ident,round(distance,5),round(radius,5)])
                    inside=None if sealed is None else in_envelope(p,sealed)
                    if inside is None:unknown.append(i)
                    if old is not None:
                        prev,prev_radius,prev_inside=old
                        if len(hits(prev,p,tri)) or len(hits(prev,p,last_vertices[d["faces"]])):crossings.append([i-1,i,ident])
                        # Midpoint with radius + maximum endpoint distance +
                        # maximum vertex displacement is a conservative guard
                        # over this sampled interval, not a continuous solver.
                        margin=max(radius,prev_radius)+float(np.linalg.norm(p-prev))/2+move
                        mid=(p+prev)/2
                        if clearance(mid,tri,margin+.001)<margin-1e-6:near.append([i,ident,"swept_clearance",round(margin,5)])
                        if prev_inside is not None and inside is not None and prev_inside!=inside:
                            if caps is None or not len(hits(prev,p,caps)):unknown.append(i)
                            else:transition.append([i-1,i,ident])
                    last[ident]=(p,radius,inside);checked+=1
                    if inside is True:envelope.append(i)
                last_vertices=vertices
            entry={"actor":aid,"component":gid,"surface_crossings":crossings[:12],"clearance_failures":near[:12],"clearance_failure_count":len(near),"envelope_inside_phase_count":len(set(envelope)),"unclassified_phase_count":len(set(unknown)),"geometric_opening_transitions":transition[:12]}
            paths.append(entry)
            if crossings:violations.append(aid+" crosses actual source triangles of "+gid+" at "+str(crossings[:4]))
            if near:violations.append(aid+" lacks surface clearance on "+gid+" at "+str(near[:4]))
            if unknown:violations.append(aid+" has unverified exterior-envelope classification for "+gid)
            if not envelope:violations.append(aid+" never enters the classified exterior envelope of "+gid)
    status="rejected" if violations else ("checked" if checked else "not_applicable")
    return {"status":status,"checked":checked,"violations":violations,"paths":paths,"scope":"Sampled triangle and conservative clearance checks; openings and exterior envelope are geometric only, not anatomical lumen or physical simulation."}
