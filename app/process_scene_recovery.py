"""Independent, explicitly schematic functional construction.

Preserve source bytes and pose; the schematic view is a separate representation,
never a fabricated anatomical insertion or replacement physical solver.
"""
import copy,math
import numpy as np
from app.process_scene import compile_scene,short,evidence_ids,LIBRARY as BASE_LIBRARY,GUIDE as BASE_GUIDE
from app.illustrative_motion import vector
from app.biological_motion import number
from app.process_geometry import audit_scene

LIBRARY={**BASE_LIBRARY,
 "independent_schematic":{"operation":"compose a separate labeled functional model when source geometry lacks the necessary topology; original reference remains accessible","limits":"No anatomical registration or quantitative simulation claim."},
 "conduit":{"operation":"construct a named, bounded transparent passage from authored 3D polyline points with explicit radius; material follows its arc length","limits":"Conceptual passage, not an inferred anatomical lumen. No fluid dynamics."},
 "conduit_pulse":{"operation":"stage-bound travelling local narrowing of the constructed passage; validate material size against minimum radius","limits":"Illustrative timing, not mechanically coupled transport."}
}
GUIDE=BASE_GUIDE+(
 " Distinguish actual source-bound motion from an independent functional schematic. If the requested mechanism is missing from the retrieved mesh, "
 " first consider alternate compatible reference geometry. If unavailable, prefer a useful clearly labeled independent schematic before giving up on supported qualitative process explanation. "
 " Use representation='schematic' to compose a separate functional view. In this view original source is retained but hidden until the reference toggle is used. "
 " Use named regions, optional connected conduits with explicitly authored waypoints, material, and evidence-bound stages. "
 " A route-bound actor follows the actual constructed passage, not arbitrary straight keyframes. Use stage-bound local narrowing only if supported. "
 " Do not claim the schematic is retrieved anatomy, physical coupling, or measured behavior. For static structure questions do not force animation. "
 " Native solver requests must retain their existing solver route. No subject-specific presets."
)
def point_on_path(points,u):
    points=np.asarray(points,float)
    lengths=np.linalg.norm(np.diff(points,axis=0),axis=1)
    cum=np.r_[0.,np.cumsum(lengths)]
    at=float(np.clip(u,0,1))*cum[-1]
    i=min(len(lengths)-1,int(np.searchsorted(cum,at,side="right")-1))
    return points[i]+(points[i+1]-points[i])*((at-cum[i])/lengths[i])

def actor_radius(a,scale):
    size=np.asarray(a["size"],float)*scale
    if a["shape"]=="box":return float(np.linalg.norm(size)/2)
    if a["shape"]=="capsule":return float(np.linalg.norm(size*np.array([.5,1,.5])))
    return float(size.max()/2)

def compile_recovered(track,bounds,plan,evidence,geometry):
    mode=plan.get("representation","source")
    if mode not in ("source","schematic"):raise ValueError("Choose source or schematic representation")
    if mode=="source":
        if plan.get("conduits") or any(a.get("route") for a in plan.get("actors",[])):
            raise ValueError("Constructed conduits require independent schematic representation")
        out,report=compile_scene(track,bounds,plan,evidence)
        audit=audit_scene(geometry,out,plan)
        report.update(representation="source",geometry_guard=audit)
        return out,report
    if plan.get("decision")!="scene":raise ValueError("Static reference is source representation")
    if plan.get("motion") or plan.get("reveal") or plan.get("wave_windows"):
        raise ValueError("Independent schematic must not move or reveal original reference")
    p=copy.deepcopy(plan)
    regions=p.get("regions",[])
    if not isinstance(regions,list) or not regions:raise ValueError("Schematic requires an authored coordinate region")
    region_ids={r.get("id") for r in regions}
    if len(region_ids)!=len(regions):raise ValueError("Duplicate schematic region")
    region_map={r["id"]:r for r in regions}
    for s in p.get("stages",[]):
        if s.get("components"):raise ValueError("Schematic stages must bind visible schematic actors, not hidden reference")
    conduits=p.get("conduits",[])
    if not isinstance(conduits,list) or len(conduits)>8:raise ValueError("At most eight schematic conduits")
    routes={}
    for c in conduits:
        if not isinstance(c,dict):raise ValueError("Conduit must be object")
        cid=short(c.get("id"),"conduit ID",40)
        if cid in routes or cid in region_ids or cid in bounds:raise ValueError("Duplicate conduit ID")
        points=c.get("points")
        if not isinstance(points,list) or not 2<=len(points)<=12:raise ValueError("Conduit needs 2–12 ordered world points")
        pts=np.asarray([vector(v,-1.5,1.5) for v in points])
        if np.any(np.linalg.norm(np.diff(pts,axis=0),axis=1)<.025):raise ValueError("Conduit segments must be distinct")
        radius=number(c.get("radius"),.025,.25,"conduit radius")
        if np.any(np.abs(pts)+radius>1.8):raise ValueError("Conduit exceeds scene bounds")
        color=c.get("color","#b77977")
        if not isinstance(color,str) or len(color)!=7 or color[0]!="#" or any(x not in "0123456789abcdefABCDEF" for x in color[1:]):raise ValueError("Conduit color must be hex")
        structural=c.get("structural_only",False)
        if type(structural) is not bool:raise ValueError("structural_only must be boolean")
        pulse=c.get("pulse")
        if structural and pulse is not None:raise ValueError("A structural-only conduit cannot claim a dynamic pulse")
        if pulse is not None:
            if not isinstance(pulse,dict):raise ValueError("Pulse must be object")
            stage=pulse.get("stage")
            if type(stage) is not int or not 0<=stage<len(p.get("stages",[])):raise ValueError("Pulse stage must exist")
            start=number(p["stages"][stage]["start"],0,1,"pulse start")
            end=number(p["stages"][stage+1]["start"],0,1,"pulse end") if stage+1<len(p["stages"]) else 1.
            if end-start<.1:raise ValueError("Pulse window too short")
            pulse={"stage":stage,"start":start,"end":end,"strength":number(pulse.get("strength"),.05,.55,"narrowing fraction"),"width":number(pulse.get("width"),.08,.5,"pulse width")}
        routes[cid]={"id":cid,"label":short(c.get("label"),"conduit label",80),"points":pts.tolist(),"radius":radius,"color":color,"pulse":pulse,"structural_only":structural,"evidence_ids":evidence_ids(c.get("evidence_ids"),evidence)}
    route_actors={}
    for a in p.get("actors",[]):
        if a.get("anchor") not in region_ids:raise ValueError("Schematic actor must anchor to schematic region")
        if any(k.get("anchor",a["anchor"]) not in region_ids for k in a.get("keyframes",[])):raise ValueError("Schematic keyframes cannot anchor to hidden source")
        rid=a.get("route")
        if rid is None:continue
        if rid not in routes:raise ValueError("Unknown conduit route")
        if any(k.get("anchor",a["anchor"])!=a["anchor"] for k in a.get("keyframes",[])):raise ValueError("Route actor uses one schematic frame")
        route=routes[rid];keys=a.get("keyframes",[])
        if not isinstance(keys,list) or not 2<=len(keys)<=12:raise ValueError("Route actor needs 2–12 keyframes")
        region=region_map[a["anchor"]]
        center=vector(region.get("center"),-1.5,1.5);extent=vector(region.get("extent"),.05,1.5)
        lo=center-extent/2
        valid=[]
        for k in keys:
            u=number(k.get("progress"),0,1,"route progress")
            k["position"]=((point_on_path(route["points"],u)-lo)/extent).tolist()
            if np.any(np.asarray(k["position"])<-.25) or np.any(np.asarray(k["position"])>1.25):raise ValueError("Route must fit schematic coordinate region")
            if any(k.get("spread",[0,0,0])):raise ValueError("Route-bound actor uses stagger, not free spatial spread")
            scale=number(k.get("scale",1),.1,2,"route scale")
            min_radius=route["radius"]*(1-(route["pulse"] or {}).get("strength",0))
            if actor_radius(a,scale)>min_radius-.002:raise ValueError("Actor does not fit minimum constructed passage clearance")
            valid.append({"phase":number(k.get("phase"),0,1,"route phase"),"progress":u,"scale":scale})
        if max(k["progress"] for k in valid)-min(k["progress"] for k in valid)<.05:raise ValueError("Route actor must visibly advance along passage")
        route_actors[a["id"]]={"route":rid,"keys":valid,"stagger":a.get("stagger",0),"count":a.get("count",1)}
    used_routes={a["route"] for a in route_actors.values()}
    if any(r["structural_only"] and rid in used_routes for rid,r in routes.items()):raise ValueError("A structural-only conduit cannot carry a moving route actor")
    if {rid for rid,r in routes.items() if not r["structural_only"]}-used_routes:raise ValueError("Every nonstructural constructed conduit must carry an authored route actor")
    out,report=compile_scene(track,bounds,p,evidence)
    for phase in out["phases"]:
        for item in phase["process_instances"]:
            a=route_actors.get(item["actor"])
            if not a:continue
            j=int(item["id"].rsplit(":",1)[1])
            t=float(np.clip(phase["progress"]-a["stagger"]*j/max(1,a["count"]-1),0,1))
            progress=float(np.interp(t,[k["phase"] for k in a["keys"]],[k["progress"] for k in a["keys"]]))
            item["position"]=point_on_path(routes[a["route"]]["points"],progress).tolist()
            item["route_progress"]=progress
    # The source geometry is deliberately not displayed in this separate view;
    # constructed passage and actor clearance are checked, not anatomical lumen.
    out["process_scene"].update(representation="schematic",conduits=list(routes.values()),scope="Independent evidence-grounded schematic; original reference retained separately; no verified anatomy or physical solver.")
    # Recompute actual particle separation after replacing path coordinates.
    for aid in route_actors:
        if aid not in report.get("particle_distribution",{}):continue
        stats={"max_rms_spread":0.,"max_spatial_rank":0,"max_pair_separation":0.}
        for phase in out["phases"]:
            v=np.asarray([i["position"] for i in phase["process_instances"] if i["actor"]==aid and i["visible"]])
            if len(v)<2:continue
            centered=v-v.mean(0)
            stats["max_rms_spread"]=max(stats["max_rms_spread"],float(np.sqrt(np.mean(np.sum(centered**2,axis=1)))))
            stats["max_spatial_rank"]=max(stats["max_spatial_rank"],int(np.linalg.matrix_rank(centered,tol=.002)))
            stats["max_pair_separation"]=max(stats["max_pair_separation"],float(np.max(np.linalg.norm(v[:,None]-v[None,:],axis=2))))
        report["particle_distribution"][aid]=stats
    report.update(representation="schematic",conduit_count=len(routes),structural_only_conduits=[rid for rid,r in routes.items() if r["structural_only"]],route_actor_count=len(route_actors),conduit_pulse_count=sum(c["pulse"] is not None for c in routes.values()),geometry_guard={"status":"constructed_route_checked","checked":len(out["phases"])*sum(a["count"] for a in route_actors.values()),"violations":[],"scope":"Analytic constructed-route clearance only; source reference not shown in schematic view."},scope=out["process_scene"]["scope"])
    return out,report

def prefer_revision(initial,old_review,candidate,new_review):
    rank={"insufficient":0,"partial":1,"adequate":2}
    old=rank.get(old_review.get("coverage"),-1);new=rank.get(new_review.get("coverage"),-1)
    if candidate["decision"]=="static" and initial["decision"]=="scene":return False
    if initial["decision"]=="static" and candidate["decision"]=="scene":
        return new>=1 and new>=old
    return candidate["decision"]==initial["decision"] and new>old
