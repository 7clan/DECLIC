"""Render native proof after interactive lesson delivery, from verified archived states."""
import hashlib,json,os,subprocess,time
from pathlib import Path
import mujoco
import numpy as np
from PIL import Image

def replay(folder):
    motion=folder/"motion"
    report=json.loads((motion/"reference-motion-report.json").read_text())
    if report.get("static_reference") is True:
        (motion/"deferred-native-proof.json").write_text(json.dumps({"status":"not_applicable","reason":"Static source geometry; no native solver states exist."}))
        print("Native replay not applicable to static reference:",folder.name,flush=True)
        return
    track=json.loads((motion/"source-pose-track.json").read_text())
    d=json.loads((folder/"discovery"/"result.json").read_text())
    receipt=json.loads((folder/"discovery"/f"loaded-{d['loaded'].index(d['decision']['id'])}"/"package-receipt.json").read_text())
    xml=Path(receipt["xml_path"])
    for name,digest in report["source_files"].items():
        assert hashlib.sha256((xml.parent/name).read_bytes()).hexdigest()==digest,name
    model=mujoco.MjModel.from_xml_path(str(xml));data=mujoco.MjData(model)
    assert mujoco.__version__==report["mujoco_version"]
    if model.nkey:mujoco.mj_resetDataKeyframe(model,data,0)
    camera=mujoco.MjvCamera();camera.type=mujoco.mjtCamera.mjCAMERA_FREE
    camera.azimuth=report["native_camera"]["azimuth"];camera.elevation=report["native_camera"]["elevation"]
    option=mujoco.MjvOption()
    focus=[]
    for key in report["focus_geoms"]:
        row=track["meshes"][key];idx=row["mesh_index"]
        a=int(model.mesh_vertadr[idx]);n=int(model.mesh_vertnum[idx])
        focus.append((row["geom_index"],np.asarray(model.mesh_vert[a:a+n],dtype=np.float64)))
    assert focus
    model.vis.global_.offwidth=max(800,model.vis.global_.offwidth);model.vis.global_.offheight=max(600,model.vis.global_.offheight)
    start=time.perf_counter();maximum=0.
    with mujoco.Renderer(model,height=600,width=800) as renderer:
        for k,p in enumerate(track["phases"]):
            data.qpos[:]=p["qpos"];data.ctrl[:]=p["ctrl"];data.time=p["time"]
            mujoco.mj_forward(model,data)
            for key,row in track["meshes"].items():
                i=row["geom_index"];mat=np.eye(4);mat[:3,:3]=data.geom_xmat[i].reshape(3,3);mat[:3,3]=data.geom_xpos[i]
                maximum=max(maximum,float(np.max(np.abs(mat-np.asarray(p["world_transforms"][key])))))
            assert maximum<1e-8,maximum
            v=np.concatenate([v@data.geom_xmat[i].reshape(3,3).T+data.geom_xpos[i] for i,v in focus])
            camera.lookat=(v.min(0)+v.max(0))/2;camera.distance=max(.03,float(np.linalg.norm(v.max(0)-v.min(0)))*report["native_camera"]["distance_factor"])
            renderer.update_scene(data,camera=camera,scene_option=option)
            Image.fromarray(renderer.render()).save(motion/f"frame-{k:03d}.png")
    subprocess.run(["ffmpeg","-y","-loglevel","error","-framerate","20","-i",str(motion/"frame-%03d.png"),"-c:v","libx264","-pix_fmt","yuv420p",str(motion/"reference-actuator-sweep.mp4")],check=True)
    (motion/"deferred-native-proof.json").write_text(json.dumps({"phases":len(track["phases"]),"max_source_pose_error":maximum,"elapsed_seconds":time.perf_counter()-start,"scope":"Native renderer replay of verified original solver states, after user-facing generation; no new trajectory"},indent=2))
if __name__=="__main__":
    for f in sorted(Path(os.environ["DECLIC_PDF_REFERENCE_DIR"]).glob("*/*/motion/reference-motion-report.json")):
        replay(f.parent.parent)
