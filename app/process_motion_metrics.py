"""Bounded qualitative particle variation and compiled-scene diagnostics.

No subject templates, diffusion coefficient, physics or anatomical claims.
Wandering particles are explicitly illustrative and available only in a
separate constructed region, not an actual source envelope or conduit.
"""
import hashlib
import numpy as np
from app.process_scene_recovery import actor_radius

def vary_particles(out,plan,report):
    if report.get("decision")!="scene":return
    spec=out["process_scene"];regions={r["id"]:r for r in spec.get("regions",[])}
    definitions={a["id"]:a for a in spec["actors"]}
    used=[]
    for a in plan.get("actors",[]):
        if "wander" not in a:continue
        if spec.get("representation")!="schematic" or a.get("route"):
            raise ValueError("wander is available only for free actors in an independent schematic region")
        region=regions.get(a.get("anchor"))
        if not region or region["style"]!="box" or any(k.get("anchor",a["anchor"])!=a["anchor"] for k in a["keyframes"]):
            raise ValueError("wander requires a single explicit box region")
        strength=a["wander"]
        if isinstance(strength,bool) or not isinstance(strength,(float,int)) or not .01<=strength<=.12:
            raise ValueError("wander must be a normalized distance between .01 and .12")
        center=np.asarray(region["center"]);extent=np.asarray(region["extent"]);lo=center-extent/2;hi=center+extent/2
        seed=int.from_bytes(hashlib.sha256(a["id"].encode()).digest()[:8],"big")
        rng=np.random.default_rng(seed)
        # Per-particle continuous, bounded, deterministic irregular motion.
        # This is a visual perturbation, not Brownian dynamics or a calibrated random walk.
        waves=rng.uniform(.6,2.2,(a["count"],3,3))
        phase=rng.uniform(0,2*np.pi,(a["count"],3,3))
        for f in out["phases"]:
            t=f["progress"]
            for item in f["process_instances"]:
                if item["actor"]!=a["id"]:continue
                j=int(item["id"].rsplit(":",1)[1]);p=np.asarray(item["position"],float)
                radius=actor_radius(definitions[a["id"]],item["scale"])
                lower=lo+radius;upper=hi-radius
                if np.any(upper<=lower):raise ValueError("Particle does not fit authored schematic box")
                if np.any(p<lower-1e-6) or np.any(p>upper+1e-6):
                    raise ValueError("Authored particle path does not fit box before wander; adjust position/spread/size")
                offset=strength*np.sin(np.pi*t)*np.sin(2*np.pi*t*waves[j]+phase[j]).mean(axis=1)
                q=p+offset;span=upper-lower
                q=lower+span-np.abs(np.mod(q-lower,2*span)-span)
                item["position"]=q.tolist()
        used.append(a["id"])
    report["illustrative_wander_actors"]=used
    if spec.get("representation")=="schematic" and not spec.get("conduits"):
        report["geometry_guard"]={"status":"separate_schematic_no_source_route","checked":0,"violations":[],"scope":"Independent schematic; no anatomical route or physical collision solver."}
    # Measurements describe the compiled track, not the scientific validity.
    metrics={}
    for aid,a in definitions.items():
        paths={};peak_overlap=0.;maxrank=0;max_rms=0.;maxsep=0.;max_visible=0
        for f in out["phases"]:
            items=[x for x in f["process_instances"] if x["actor"]==aid and x["visible"]]
            max_visible=max(max_visible,len(items))
            for x in items:paths.setdefault(x["id"],[]).append(np.asarray(x["position"],float))
            if len(items)<2:continue
            pts=np.asarray([x["position"] for x in items]);centered=pts-pts.mean(0)
            dist=np.linalg.norm(pts[:,None]-pts[None,:],axis=2)
            rad=np.asarray([actor_radius(a,x["scale"]) for x in items])
            upper=np.triu_indices(len(items),1)
            overlap=dist[upper]<(rad[:,None]+rad[None,:])[upper]-1e-6
            peak_overlap=max(peak_overlap,float(overlap.mean()))
            maxrank=max(maxrank,int(np.linalg.matrix_rank(centered,tol=.002)))
            max_rms=max(max_rms,float(np.sqrt(np.mean(np.sum(centered**2,axis=1)))))
            maxsep=max(maxsep,float(dist.max()))
        lengths=[float(np.linalg.norm(np.diff(v,axis=0),axis=1).sum()) for v in paths.values() if len(v)>1]
        metrics[aid]={"max_visible_instances":max_visible,"max_spatial_rank":maxrank,"max_rms_spread":max_rms,"max_pair_separation":maxsep,"peak_bounding_sphere_overlap_fraction":peak_overlap,"max_visible_sample_path_length":max(lengths,default=0.)}
        if a["count"]>1:report.setdefault("particle_distribution",{})[aid]={k:metrics[aid][k] for k in ("max_spatial_rank","max_rms_spread","max_pair_separation")}
    report["compiled_actor_metrics"]=metrics
    # Distinguish source component pose changes from movement of added overlays.
    # A nonzero wave command is not proof that mesh vertices actually deformed.
    phases=out["phases"];base=phases[0]["world_transforms"]
    source_metrics={}
    for gid,mat in base.items():
        initial=np.asarray(mat,float)
        matrix_delta=max(float(np.max(np.abs(np.asarray(f["world_transforms"][gid],float)-initial))) for f in phases)
        translation=max(float(np.linalg.norm(np.asarray(f["world_transforms"][gid],float)[:3,3]-initial[:3,3])) for f in phases)
        source_metrics[gid]={"max_matrix_delta":matrix_delta,"max_origin_displacement":translation}
    wave_ids=sorted({gid for f in phases for w in f.get("wave_fields",[]) if abs(w["strength"])>1e-8 for gid in w["components"]})
    report["source_motion_metrics"]={"components":source_metrics,"pose_changed_components":[gid for gid,v in source_metrics.items() if v["max_matrix_delta"]>1e-8],"wave_command_components":wave_ids,"scope":"Compiled transforms and wave commands, not rendered deformation or verified physical behavior."}
    report["particle_overlap_warning_actors"]=[aid for aid,v in metrics.items() if v["peak_bounding_sphere_overlap_fraction"]>.25]
