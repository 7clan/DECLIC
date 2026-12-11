"""General data-only process composition over inspected source geometry.
Illustrative actors and paths are not anatomical structures or solver results.
No subject presets; source registration is explicit and bounded.
"""
import copy,math
import numpy as np
from app.illustrative_motion import compile_motion as affine_compile,vector
from app.biological_motion import compile_motion as motion_compile,number

LIBRARY={
 "reference":{"operation":"reuse existing compatible inspected geometry","limits":"Only loaded IDs; use existing specialist common-frame composition. Independent source frames cannot be fused automatically."},
 "primitive":{"shapes":["sphere","ellipsoid","box","capsule"],"max_actors":12,"max_instances":128,"limits":"Constructed schematic material or object, not retrieved anatomy."},
 "path":{"operation":"keyframe positions in one component's bounding-box coordinates","limits":"No verified lumen, contact, collision, conservation or fluid solver. Explicit schematic path label."},
 "transport":{"operation":"repeat bounded instances along authored keyframes with staggered phase offsets","limits":"Illustrative movement only; no velocity or flow-rate inference."},
 "state":{"operation":"change size and visibility with keyframes","limits":"Schematic transformation; no chemical reaction or mass conservation claim."},
 "reveal":{"operation":"transparent or clipped reference component","limits":"Existing geometry only; not an invented interior or sealed cut."},
 "motion":{"operation":"existing affine, rotation, radial-wave and activation compiler","limits":"Optional independent illustration; existing native physics is not replaced."},
 "environment":{"operation":"authored bounded schematic box or ellipsoid frame independent of source mesh scale","limits":"Not verified anatomical or physical enclosure."},
 "distribution":{"operation":"independent deterministic instance offsets with varying spread at each keyframe","limits":"Schematic dispersion, not a solver."},
 "multi_anchor":{"operation":"keyframes may reference distinct loaded components or schematic region frames","limits":"Interpolation does not prove connectivity."},
 "geometry_guard":{"operation":"inspect exact mesh triangles, geometric boundary loops, sampled envelope waypoints, and reject actual internal actor paths crossing surfaces or lacking clearance","limits":"Openings are not automatically identified anatomical ports; exterior envelope is not a verified lumen; sampled conservative guard, not physical contact solver."},
 "timeline":{"operation":"ordered labeled evidence-bound stages and optional wave timing windows","limits":"Normalized illustrative time, not real physiological or physical time."}
}
GUIDE=(
 "Create a process scene rather than merely moving the main object. Identify the requested observable events, participants, and needed internal visibility from the evidence. "
 "Choose actual loaded component IDs for references, schematic primitives for supplementary material, and evidence-grounded ordered events. "
 "Use the smallest useful scene, not every tool. A process involving transported material may need visible actors on a schematic path and a reveal mode; "
 "if a process cannot be represented, report it as omitted rather than pretending it is shown. "
 "A path within a bounding box does not prove it is inside a lumen or a collision-free route. Never invent verified anatomy, physical forces, fluid rates, reaction chemistry or exact geometry. "
 "Actual mechanical and physical solver tasks still use the existing native MuJoCo route; this is only an illustrative adjunct. "
 "Separate what the scene actually shows from what is explained in text. Describe constructed objects as schematic. "
 "Internal transport requires actual source geometry clearance validation. If source passage geometry is insufficient, use an independently placed labeled schematic or explicitly report an omitted mechanism. Choose a frame with meaningful extent; avoid dragging actors on a tiny unrelated source component. When appropriate use independent dispersion, multiple anchored waypoints, localized deformation, and distinct effects. No subject-specific presets. "
)
def short(v,name,maximum=160):
    if not isinstance(v,str) or not 1<=len(v.strip())<=maximum:raise ValueError("Invalid "+name)
    return v.strip()
def evidence_ids(ids,evidence):
    if not isinstance(ids,list) or not 1<=len(ids)<=6 or any(not isinstance(x,str) or x not in evidence for x in ids) or len(set(ids))!=len(ids):raise ValueError("Use exact source evidence IDs")
    return ids
def compile_scene(track,bounds,plan,evidence):
    if not isinstance(plan,dict) or plan.get("decision") not in ("scene","static"):raise ValueError("Choose scene or static")
    reason=short(plan.get("reason"),"reason",1200)
    limits=plan.get("limitations")
    if not isinstance(limits,list) or not 1<=len(limits)<=12:raise ValueError("State limitations")
    limits=[short(x,"limitation",500) for x in limits]
    base=track["phases"][0]["world_transforms"]
    if len(track["phases"])!=1 or set(base)!=set(bounds):raise ValueError("Expected inspected immutable source bounds")
    ids=evidence_ids(plan.get("evidence_ids"),evidence)
    actors=plan.get("actors",[]);stages=plan.get("stages",[]);reveal=plan.get("reveal",[])
    if not isinstance(actors,list) or len(actors)>12 or not isinstance(stages,list) or len(stages)>8 or not isinstance(reveal,list) or len(reveal)>12:raise ValueError("Scene budget exceeded")
    if plan["decision"]=="static":
        if actors or reveal or stages or plan.get("motion") or plan.get("regions") or plan.get("wave_windows"):raise ValueError("Static decision cannot include effects")
        return copy.deepcopy(track),dict(decision="static",reason=reason,limitations=limits,evidence=[evidence[x] for x in ids],solver_executed=False)
    duration=number(plan.get("duration"),2,12,"duration")
    motion=plan.get("motion")
    if motion is not None:
        if not isinstance(motion,dict):raise ValueError("Motion must be object")
        motion=dict(motion,decision="animate",duration=duration,reason=reason,limitations=limits,evidence_ids=ids)
        out,report=motion_compile(track,motion,evidence)
    else:
        out,report=affine_compile(track,dict(decision="static",reason=reason,limitations=limits,evidence_ids=ids,groups=[]),evidence)
        out["phases"]=[dict(progress=i/80,time=i/80*duration,world_transforms=copy.deepcopy(base)) for i in range(81)]
        report.update(decision="animate",phase_count=81,duration_illustrative_seconds=duration,max_transform_change=0.)
    reveals={}
    for r in reveal:
        if not isinstance(r,dict) or r.get("component") not in base or r.get("mode") not in ("transparent","section"):raise ValueError("Use exact component and supported reveal mode")
        gid=r["component"]
        if gid in reveals:raise ValueError("Duplicate reveal")
        mode=r["mode"]
        if mode=="transparent":reveals[gid]={"mode":mode,"opacity":number(r.get("opacity",.18),.08,.45,"opacity")}
        else:reveals[gid]={"mode":mode,"axis":r.get("axis","x"),"position":number(r.get("position",.5),.1,.9,"section position")}
        if mode=="section" and reveals[gid]["axis"] not in ("x","y","z"):raise ValueError("Invalid section axis")
    frames={}
    regions=plan.get("regions",[])
    if not isinstance(regions,list) or len(regions)>6:raise ValueError("At most six schematic regions")
    for region in regions:
        if not isinstance(region,dict):raise ValueError("Region must be object")
        rid=short(region.get("id"),"region ID",40)
        if rid in base or rid in frames:raise ValueError("Duplicate region ID")
        center=vector(region.get("center"),-1.5,1.5)
        extent=vector(region.get("extent"),.05,1.5)
        if np.any(np.abs(center)+extent/2>1.8):raise ValueError("Region exceeds scene bounds")
        style=region.get("style","box")
        if style not in ("box","ellipsoid","hidden"):raise ValueError("Invalid region style")
        frames[rid]=dict(id=rid,label=short(region.get("label"),"region label",80),center=center.tolist(),extent=extent.tolist(),style=style,evidence_ids=evidence_ids(region.get("evidence_ids"),evidence))
    coords={**bounds,**{k:{"min":(np.asarray(v["center"])-np.asarray(v["extent"])/2).tolist(),"max":(np.asarray(v["center"])+np.asarray(v["extent"])/2).tolist()} for k,v in frames.items()}}
    from app.illustrative_motion import shared_groups
    for group in shared_groups(track):
        choices=[reveals[x] for x in group if x in reveals]
        if choices:
            if any(x!=choices[0] for x in choices):raise ValueError("Shared surfaces need identical reveal")
            for x in group:reveals[x]=copy.deepcopy(choices[0])
    definitions=[];names=set();total=0
    for a in actors:
        if not isinstance(a,dict):raise ValueError("Actor must be object")
        aid=short(a.get("id"),"actor ID",40)
        if aid in names or aid in coords:raise ValueError("Duplicate actor ID")
        names.add(aid)
        gid=a.get("anchor")
        if gid not in coords:raise ValueError("Actor anchor must be loaded component or schematic region")
        shape=a.get("shape")
        if shape not in LIBRARY["primitive"]["shapes"]:raise ValueError("Unsupported schematic primitive")
        count=a.get("count",1)
        if type(count) is not int or not 1<=count<=32:raise ValueError("Invalid instance count")
        total+=count
        if total>128:raise ValueError("Too many instances")
        size=vector(a.get("size"),.008,.18).tolist()
        color=a.get("color")
        if not isinstance(color,str) or len(color)!=7 or color[0]!="#" or any(c not in "0123456789abcdefABCDEF" for c in color[1:]):raise ValueError("Use hex color")
        if gid in base and gid not in reveals and a.get("internal") is True:raise ValueError("Internal actor requires reference reveal")
        keys=a.get("keyframes")
        if not isinstance(keys,list) or not 2<=len(keys)<=12:raise ValueError("Require 2–12 actor keyframes")
        valid=[]
        for k in keys:
            if not isinstance(k,dict):raise ValueError("Invalid keyframe")
            t=number(k.get("phase"),0,1,"phase")
            if valid and t<=valid[-1]["phase"]:raise ValueError("Keyframes must increase")
            p=vector(k.get("position"),-.25,1.25).tolist()
            scale=number(k.get("scale",1),.1,2,"actor scale")
            visible=k.get("visible",True)
            if type(visible) is not bool:raise ValueError("Visibility must be boolean")
            anchor=k.get("anchor",gid)
            if anchor not in coords:raise ValueError("Keyframe anchor must exist")
            if anchor in base and a.get("internal") is True and anchor not in reveals:raise ValueError("Internal keyframe anchor requires reveal")
            spread=vector(k.get("spread",[0,0,0]),0,.65).tolist()
            valid.append(dict(phase=t,position=p,scale=scale,visible=visible,anchor=anchor,spread=spread))
        if valid[0]["phase"]!=0 or valid[-1]["phase"]!=1:raise ValueError("Require endpoints at 0 and 1")
        follow=a.get("follow_deformation",False)
        if type(follow) is not bool:raise ValueError("follow_deformation must be boolean")
        if follow and (gid not in base or any(k["anchor"]!=gid for k in valid) or not any(gid in w["components"] for f in out["phases"] for w in f.get("wave_fields",[]) if abs(w["strength"])>1e-8)):
            raise ValueError("follow_deformation requires one exact source anchor with an actual active deformation field")
        if not follow and not any(np.linalg.norm(np.asarray(k["position"])-np.asarray(valid[0]["position"]))>.015 or k["scale"]!=valid[0]["scale"] or k["visible"]!=valid[0]["visible"] or k["anchor"]!=valid[0]["anchor"] or k["spread"]!=valid[0]["spread"] for k in valid[1:]):raise ValueError("Actor has no observable change")
        definitions.append(dict(follow_deformation=follow,id=aid,label=short(a.get("label"),"actor label",80),anchor=gid,shape=shape,count=count,size=size,color=color,keyframes=valid,internal=a.get("internal") is True,stagger=number(a.get("stagger",0),0,.6,"stagger"),evidence_ids=evidence_ids(a.get("evidence_ids"),evidence)))
    if not definitions and not motion:raise ValueError("A process scene requires actual motion or schematic actors")
    events=[];prior=-1
    for s in stages:
        if not isinstance(s,dict):raise ValueError("Invalid stage")
        start=number(s.get("start"),0,1,"stage start")
        if start<=prior:raise ValueError("Stage starts must increase")
        prior=start
        refs=s.get("actors",[])
        components=s.get("components",[])
        if not isinstance(refs,list) or not set(refs)<=names or not isinstance(components,list) or not set(components)<=set(base) or not (refs or components):raise ValueError("Stage must bind actual visual participants")
        events.append(dict(start=start,label=short(s.get("label"),"stage label",120),actors=refs,components=components,evidence_ids=evidence_ids(s.get("evidence_ids"),evidence)))
    if not events or events[0]["start"]!=0:raise ValueError("Require evidence-bound stage starting at 0")
    if names-set(x for s in events for x in s["actors"]):raise ValueError("Every actor must participate in an explained stage")
    # Timing dependencies are authored choreography, not a causal solver.
    windows=plan.get("wave_windows",[])
    if not isinstance(windows,list) or len(windows)>4:raise ValueError("At most four wave windows")
    used=set()
    for window in windows:
        if not isinstance(window,dict):raise ValueError("Invalid wave window")
        wi=window.get("wave");si=window.get("stage")
        if type(wi) is not int or wi in used or not 0<=wi<len((motion or {}).get("waves",[])):raise ValueError("Window must reference an authored wave")
        if type(si) is not int or not 0<=si<len(events):raise ValueError("Window must reference an authored stage index")
        used.add(wi);start=events[si]["start"];end=events[si+1]["start"] if si+1<len(events) else 1.
        if end-start<.1:raise ValueError("Wave window must span at least 0.1 of the timeline")
        if not set(motion["waves"][wi]["components"])<=set(events[si]["components"]):raise ValueError("Wave window stage must name its affected components")
        field=motion["waves"][wi]
        for phase in out["phases"]:
            u=max(0.,min(1.,(phase["progress"]-start)/(end-start)))
            wave=phase["wave_fields"][wi]
            wave["center"]=field["start"]+(field["end"]-field["start"])*u
            wave["strength"]=0. if u in (0.,1.) else field["strength"]*math.sin(math.pi*u)**2
    # Compile in source coordinates, with explicit bounding-box registration.
    # This is not validated intraluminal or contact geometry.
    for phase in out["phases"]:
        t=phase["progress"];instances=[]
        for a in definitions:
            keys=a["keyframes"]
            for j in range(a["count"]):
                u=max(0.,min(1.,t-a["stagger"]*j/max(1,a["count"]-1)))
                k=next(i for i in range(len(keys)-1) if u<=keys[i+1]["phase"])
                left,right=keys[k],keys[k+1];w=(u-left["phase"])/(right["phase"]-left["phase"])
                offset=np.array([((j+.5)*v)%1-.5 for v in (.754877666,.569840291,.438447187)])*2 if a["count"]>1 else np.zeros(3)
                def endpoint(key):
                    anchor=key["anchor"];lo=np.asarray(coords[anchor]["min"]);hi=np.asarray(coords[anchor]["max"])
                    f=np.asarray(key["position"])+offset*np.asarray(key["spread"])
                    if np.any(f<-.25) or np.any(f>1.25):raise ValueError("Instance dispersion exceeds authored frame")
                    p=lo+(hi-lo)*f
                    if anchor in base and not a["follow_deformation"]:
                        transform=np.asarray(phase["world_transforms"][anchor])@np.linalg.inv(np.asarray(base[anchor]))
                        p=(transform@np.r_[p,1])[:3]
                    return p
                position=endpoint(left)*(1-w)+endpoint(right)*w
                if a["follow_deformation"]:
                    # Map the interpolated rest-world point through the same
                    # field and affine pose as the actual source triangles.
                    from app.process_geometry import deform_world,apply
                    anchor=a["anchor"]
                    transform=np.asarray(phase["world_transforms"][anchor])@np.linalg.inv(np.asarray(base[anchor]))
                    position=apply(deform_world(position[None,:],anchor,phase),transform)[0]
                instances.append(dict(id=a["id"]+":"+str(j),actor=a["id"],position=position.tolist(),scale=(left["scale"]*(1-w)+right["scale"]*w),visible=left["visible"] if w<1 else right["visible"]))
        phase["process_instances"]=instances
        phase["process_stage"]=max(i for i,s in enumerate(events) if t>=s["start"])
    out["process_scene"]={"regions":list(frames.values()),"actors":[{k:v for k,v in a.items() if k!="keyframes"} for a in definitions],"reveal":reveals,"stages":events,"scope":"Schematic constructed actors and source-bounded paths, not verified interior routes or a physical solver."}
    out["illustrative_motion"]=True
    diversity={}
    for a in definitions:
        if a["count"]<2:continue
        maxspread=0.;maxrank=0;maxseparation=0.
        for phase in out["phases"]:
            pts=np.asarray([v["position"] for v in phase["process_instances"] if v["actor"]==a["id"] and v["visible"]])
            if len(pts)<2:continue
            centered=pts-pts.mean(0);maxspread=max(maxspread,float(np.sqrt(np.mean(np.sum(centered**2,axis=1)))))
            maxrank=max(maxrank,int(np.linalg.matrix_rank(centered,tol=.002)))
            maxseparation=max(maxseparation,float(np.max(np.linalg.norm(pts[:,None]-pts[None,:],axis=2))))
        diversity[a["id"]]={"max_rms_spread":maxspread,"max_spatial_rank":maxrank,"max_pair_separation":maxseparation}
    report["deformation_bound_actors"]=[a["id"] for a in definitions if a["follow_deformation"]]
    report.update(timed_wave_count=len(windows),region_count=len(frames),particle_distribution=diversity,anchor_transition_count=sum(sum(k["anchor"]!=p["anchor"] for p,k in zip(a["keyframes"],a["keyframes"][1:])) for a in definitions))
    report.update(decision="scene",reason=reason,limitations=limits,actor_count=len(definitions),instance_count=total,stage_count=len(events),phase_count=81,solver_executed=False,duration_illustrative_seconds=duration,scope=out["process_scene"]["scope"])
    return out,report
