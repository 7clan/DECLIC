"""Import an existing physical reference model and execute source actuators.
No subject-specific geometry, authored fallback animation, or PDF reconstruction.
The recorded control sweep is a generic test input, not a lesson trajectory.
MuJoCo owns mesh positions and constraint dynamics. Preserve source XML/license.
"""
import hashlib,json,math,os,subprocess,sys,time
from pathlib import Path
import numpy as np
import mujoco
import trimesh
from PIL import Image

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def write(path,obj):
    path.write_text(json.dumps(obj,indent=2,allow_nan=False))

def run(xml,out):
    xml=Path(xml).resolve();out.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter()
    model=mujoco.MjModel.from_xml_path(str(xml))
    data=mujoco.MjData(model)
    # Use source-authored starting pose when supplied, never an invented pose.
    if model.nkey: mujoco.mj_resetDataKeyframe(model,data,0)
    mujoco.mj_forward(model,data)
    option=mujoco.MjvOption()
    selected=[]
    for i in range(model.ngeom):
        if model.geom_type[i]!=mujoco.mjtGeom.mjGEOM_MESH:continue
        if not option.geomgroup[model.geom_group[i]] or model.geom_rgba[i,3]<=0:continue
        idx=int(model.geom_dataid[i]);va=int(model.mesh_vertadr[idx]);vn=int(model.mesh_vertnum[idx]);fa=int(model.mesh_faceadr[idx]);fn=int(model.mesh_facenum[idx])
        v=np.asarray(model.mesh_vert[va:va+vn],dtype=np.float64).copy();f=np.asarray(model.mesh_face[fa:fa+fn],dtype=np.int64).copy()
        assert len(v)>2 and len(f)>0 and np.isfinite(v).all() and f.min()>=0 and f.max()<len(v)
        selected.append((i,idx,v,f))
    if not selected:raise ValueError("No visible source mesh geometry")
    actuators=[i for i in range(model.nu) if model.actuator_ctrllimited[i] and np.isfinite(model.actuator_ctrlrange[i]).all() and model.actuator_ctrlrange[i,1]>model.actuator_ctrlrange[i,0]]
    if not actuators:raise ValueError("No source-defined bounded actuator range")
    center=np.concatenate([v@data.geom_xmat[i].reshape(3,3).T+data.geom_xpos[i] for i,_,v,_ in selected])
    lo=center.min(0);hi=center.max(0)
    camera=mujoco.MjvCamera()
    camera.type=mujoco.mjtCamera.mjCAMERA_FREE
    camera.lookat=(hi+lo)/2
    camera.distance=max(.05,float(np.linalg.norm(hi-lo))*2.3)
    camera.azimuth=140
    camera.elevation=-20
    # Keep exact original local mesh vertices/faces in a reusable sidecar.
    meshes={}
    scene=trimesh.Scene()
    for i,idx,v,f in selected:
        name=f"geom-{i}"
        mesh=trimesh.Trimesh(vertices=v,faces=f,process=False)
        matrix=np.eye(4);matrix[:3,:3]=data.geom_xmat[i].reshape(3,3);matrix[:3,3]=data.geom_xpos[i]
        rgba=np.clip(model.geom_rgba[i]*255,0,255).astype(np.uint8)
        mesh.visual.vertex_colors=np.tile(rgba.reshape(1,4),(len(v),1))
        scene.add_geometry(mesh,node_name=name,geom_name=name,transform=matrix)
        meshes[name]={"geom_index":i,"body_index":int(model.geom_bodyid[i]),"mesh_index":idx,"vertices":len(v),"triangles":len(f),"source_mesh_name":mujoco.mj_id2name(model,mujoco.mjtObj.mjOBJ_MESH,idx),"source_body_name":mujoco.mj_id2name(model,mujoco.mjtObj.mjOBJ_BODY,int(model.geom_bodyid[i]))}
    glb=out/"reference-rest.glb";glb.write_bytes(scene.export(file_type="glb"))
    reread=trimesh.load(glb,force="scene",process=False)
    assert set(reread.graph.nodes_geometry)==set(meshes)
    for name,m in meshes.items():
        t,g=reread.graph[name];original=scene.geometry[scene.graph[name][1]];rest=scene.graph[name][0]
        assert np.array_equal(original.faces,reread.geometry[g].faces)
        assert np.max(np.abs(original.vertices-reread.geometry[g].vertices))<1e-6
        assert np.max(np.abs(rest-t))<1e-6
    # Generic bounded actuator input sweep. No claims about task/physiology.
    # Source ranges and solver dynamics, not hand-written part trajectories.
    initial=data.ctrl.copy()
    targets=[]
    for i in actuators:
        a,b=model.actuator_ctrlrange[i]
        base=float(np.clip(initial[i],a,b))
        mid=(a+b)/2
        # Use bounded excursions about the actual starting control.
        targets.append((i,base,base+.30*(b-base),base+.30*(a-base)))
    from scripts.directed_control import plan_control
    p,chosen,qa=plan_control(model,data,os.environ["DECLIC_MOTION_TASK"],out)
    duration=float(p["duration"]);targets=[(i,*v) for i,v in []] # source controls below
    initial_q=float(data.qpos[qa]);target_q=[]
    phases=[];warnings=[]
    model.vis.global_.offwidth=max(int(model.vis.global_.offwidth),800)
    model.vis.global_.offheight=max(int(model.vis.global_.offheight),600)
    renderer=mujoco.Renderer(model,height=600,width=800)
    try:
        for k in range(81):
            progress=k/80
            # Return to the starting control; independent input for each actuator.
            segment=progress*3
            q=min(2,int(segment));u=segment-q
            for i,knots in chosen.items():data.ctrl[i]=(1-u)*knots[q]+u*knots[q+1]
            t=duration*progress
            while data.time+1e-12<t:
                mujoco.mj_step(model,data)
            mujoco.mj_forward(model,data)
            if not np.isfinite(data.qpos).all():raise ValueError("Nonfinite solver state")
            target_q.append(float(data.qpos[qa]));transforms={}
            for i,_,_,_ in selected:
                matrix=np.eye(4);matrix[:3,:3]=data.geom_xmat[i].reshape(3,3);matrix[:3,3]=data.geom_xpos[i]
                transforms[f"geom-{i}"]=matrix.tolist()
            equality=[float(data.efc_pos[j]) for j in range(data.nefc) if data.efc_type[j]==mujoco.mjtConstraint.mjCNSTR_EQUALITY]
            phases.append({"progress":progress,"time":float(data.time),"qpos":data.qpos.tolist(),"ctrl":data.ctrl.tolist(),"world_transforms":transforms,"max_equality_residual":max(map(abs,equality),default=0.0),"equality_constraint_rows":len(equality)})
            # Follow the actual visible mesh envelope; this does not alter physics.
            envelope=np.concatenate([v@data.geom_xmat[i].reshape(3,3).T+data.geom_xpos[i] for i,_,v,_ in selected])
            camera.lookat=(envelope.min(0)+envelope.max(0))/2
            renderer.update_scene(data,camera=camera,scene_option=option)
            frame=renderer.render()
            Image.fromarray(frame).save(out/f"frame-{k:03d}.png")
    finally:renderer.close()
    subprocess.run(["ffmpeg","-y","-loglevel","error","-framerate","20","-i",str(out/"frame-%03d.png"),"-c:v","libx264","-pix_fmt","yuv420p",str(out/"reference-actuator-sweep.mp4")],check=True)
    initial_q=np.array(phases[0]["qpos"]);qspan=np.ptp(np.array([p["qpos"] for p in phases]),axis=0)
    assert np.max(qspan)>1e-4,"Source actuators caused no measured generalized-coordinate motion"
    stats={"source_xml":str(xml.name),"source_files":{str(p.relative_to(xml.parent)):sha(p) for p in sorted(xml.parent.rglob("*")) if p.is_file()},"source_model":mujoco.mj_id2name(model,mujoco.mjtObj.mjOBJ_BODY,1),"mujoco_version":mujoco.__version__,"meshes":meshes,"source_mesh_triangles":sum(m["triangles"] for m in meshes.values()),"rest_glb_sha256":sha(glb),"rest_glb_exact_roundtrip":True,"actuators":[{"name":mujoco.mj_id2name(model,mujoco.mjtObj.mjOBJ_ACTUATOR,i),"range":model.actuator_ctrlrange[i].tolist(),"test_knots":[base,high,low,base]} for i,base,high,low in targets],"max_equality_residual":max(p["max_equality_residual"] for p in phases),"joint_coordinate_span":qspan.tolist(),"phases":81,"elapsed_seconds":time.perf_counter()-start,"initialization":"source keyframe 0 when available, otherwise source default","scope":"Existing licensed reference model; generic actuator exercise, not learned locomotion, biological behavior, new AI geometry or scientific certification."}
    stats["directed_control"]={"requested_task":os.environ["DECLIC_MOTION_TASK"],"target_joint":p["target_joint"],"initial":initial_q,"min":min(target_q),"max":max(target_q),"intended_direction_excursion":max(p["direction"]*(v-initial_q) for v in target_q),"controls":len(chosen),"scope":"AI-selected control knots, not validated natural motion; no target success inferred from motion alone"}
    write(out/"reference-motion-report.json",stats)
    write(out/"source-pose-track.json",{"scope":"Authoritative solver world transforms; no production animation substitution","meshes":meshes,"phases":phases})
    print(json.dumps({k:stats[k] for k in ("source_model","source_mesh_triangles","phases","joint_coordinate_span","max_equality_residual","elapsed_seconds")}))
if __name__=="__main__":run(sys.argv[1],Path(sys.argv[2]))
