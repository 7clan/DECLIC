"""Read-only native compiled inventory and actual source render."""
import json,sys,hashlib
from pathlib import Path
import mujoco
from PIL import Image
xml=Path(sys.argv[1]);out=Path(sys.argv[2]);revision=sys.argv[3]
model=mujoco.MjModel.from_xml_path(str(xml));data=mujoco.MjData(model)
if model.nkey:mujoco.mj_resetDataKeyframe(model,data,0)
mujoco.mj_forward(model,data)
def names(kind,n):return [name for i in range(n) if (name:=mujoco.mj_id2name(model,kind,i))]
report={"revision":revision,"xml_sha256":hashlib.sha256(xml.read_bytes()).hexdigest(),"mujoco_version":mujoco.__version__,
"bodies":names(mujoco.mjtObj.mjOBJ_BODY,model.nbody),"joints":names(mujoco.mjtObj.mjOBJ_JOINT,model.njnt),"actuators":names(mujoco.mjtObj.mjOBJ_ACTUATOR,model.nu),"geometries":names(mujoco.mjtObj.mjOBJ_GEOM,model.ngeom),"nq":model.nq,"nv":model.nv,"scope":"Compiled original reference only; no scientific motion or geometry edits"}
(out/"inventory.json").write_text(json.dumps(report,indent=2))
model.vis.global_.offwidth=max(640,model.vis.global_.offwidth);model.vis.global_.offheight=max(480,model.vis.global_.offheight)
with mujoco.Renderer(model,width=640,height=480) as renderer:
    renderer.update_scene(data)
    Image.fromarray(renderer.render()).save(out/"native-preview.png")
