"""Live AI proposes bounded source actuator controls, not animation frames.
The original source model executes them. Task achievement is independently measured."""
import asyncio,json,os
from pathlib import Path
import numpy as np
import httpx
import mujoco
from app.experimental_gemini import complete
def plan_control(model,data,question,out):
    actuators=[]
    for i in range(model.nu):
        if not model.actuator_ctrllimited[i]:continue
        a,b=map(float,model.actuator_ctrlrange[i])
        if b<=a:continue
        actuators.append({"name":mujoco.mj_id2name(model,mujoco.mjtObj.mjOBJ_ACTUATOR,i),"range":[a,b],"initial":float(data.ctrl[i]),"transmission_type":int(model.actuator_trntype[i]),"transmission_id":int(model.actuator_trnid[i,0])})
    joints=[{"name":mujoco.mj_id2name(model,mujoco.mjtObj.mjOBJ_JOINT,i),"type":int(model.jnt_type[i]),"range":model.jnt_range[i].tolist(),"initial":float(data.qpos[model.jnt_qposadr[i]])} for i in range(model.njnt)]
    tendons=[{"id":i,"name":mujoco.mj_id2name(model,mujoco.mjtObj.mjOBJ_TENDON,i)} for i in range(model.ntendon)]
    source={"actuators":actuators,"joints":joints,"tendons":tendons}
    (out/"control-source.json").write_text(json.dumps(source,indent=2))
    prompt="Choose controls for the actual named source actuators to attempt the requested motion. This is a bounded scientific actuator experiment, not a validated locomotion policy. No code. Return JSON with duration (0.5 to 3 seconds), controls [{name, knots:[start,mid1,mid2,end]}] in source actuator units, target_joint (exact name), direction (+1 or -1 for intended motion), reason and limitations. Only activate muscles or actuators required by the task; unlisted controls stay at their actual initial values. Return to initial control when feasible. No direct joint pose override. Task: "+question+" Source model: "+json.dumps(source)
    async def call():
        async with httpx.AsyncClient(timeout=180,trust_env=False) as c:
            return await complete(c,"gemini",os.environ["DECLIC_AUTHOR_MODEL"],os.environ["GEMINI_API_KEY"],prompt,6500)
    cached=os.environ.get("DECLIC_REUSE_CONTROL_PLAN")
    if cached:
        raw=Path(cached).read_text();(out/"control-plan-origin.json").write_text(json.dumps({"mode":"replay actual AI proposal from earlier attempt","sha256":__import__("hashlib").sha256(raw.encode()).hexdigest()}))
    else:raw=asyncio.run(call())
    (out/"control-raw.txt").write_text(raw);p=json.loads(raw)
    if set(p)!={"duration","controls","target_joint","direction","reason","limitations"} or not .5<=float(p["duration"])<=3 or p["direction"] not in (-1,1):raise ValueError("Invalid control plan")
    targets={};byname={r["name"]:r for r in actuators}
    for r in p["controls"]:
        name=r["name"];v=np.asarray(r["knots"],dtype=float)
        if name not in byname or name in targets or v.shape!=(4,) or not np.isfinite(v).all() or np.min(v)<byname[name]["range"][0] or np.max(v)>byname[name]["range"][1]:raise ValueError("Invalid named actuator target")
        targets[name]=v
    if not targets:raise ValueError("No control targets")
    jid=mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_JOINT,p["target_joint"])
    if jid<0 or int(model.jnt_type[jid]) not in (2,3):raise ValueError("Invalid measured scalar joint")
    (out/"control-plan.json").write_text(json.dumps(p,indent=2))
    return p,{mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_ACTUATOR,k):v for k,v in targets.items()},int(model.jnt_qposadr[jid])
