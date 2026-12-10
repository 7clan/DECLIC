"""Question-directed multi-actuator control and independent kinematic measurements.
Source geometry, inertias, actuator laws and constraints remain unchanged.
No hardcoded robot identifiers, target poses or scripted joint trajectories."""
import asyncio,json,os,math
import httpx,mujoco,numpy as np
from app.experimental_gemini import complete
from app.scientific_response_recovery import single_plan
def name(model,kind,i):return mujoco.mj_id2name(model,kind,i)
def save(path,obj):path.write_text(json.dumps(obj,indent=2,allow_nan=False))
def plan_control(model,data,question,out):
    joints=[]
    for i in range(model.njnt):
        jname=name(model,mujoco.mjtObj.mjOBJ_JOINT,i)
        if not jname or int(model.jnt_type[i]) not in (2,3):continue
        joints.append({"name":jname,"id":i,"type":int(model.jnt_type[i]),"owner":name(model,mujoco.mjtObj.mjOBJ_BODY,int(model.jnt_bodyid[i])),"axis":model.jnt_axis[i].tolist(),"limited":bool(model.jnt_limited[i]),"range":model.jnt_range[i].tolist(),"initial":float(data.qpos[model.jnt_qposadr[i]])})
    actuators=[]
    for i in range(model.nu):
        aname=name(model,mujoco.mjtObj.mjOBJ_ACTUATOR,i);lo,hi=map(float,model.actuator_ctrlrange[i])
        if not aname or not model.actuator_ctrllimited[i] or not np.isfinite([lo,hi]).all() or lo>=hi:continue
        actuators.append({"name":aname,"id":i,"range":[lo,hi],"initial":float(data.ctrl[i]),"transmission_type":int(model.actuator_trntype[i]),"transmission_ids":model.actuator_trnid[i].tolist(),"gain_type":int(model.actuator_gaintype[i]),"bias_type":int(model.actuator_biastype[i]),"gain":model.actuator_gainprm[i,:3].tolist(),"bias":model.actuator_biasprm[i,:3].tolist(),"gear":model.actuator_gear[i].tolist()})
    bodies=[{"name":name(model,mujoco.mjtObj.mjOBJ_BODY,i),"id":i,"parent":int(model.body_parentid[i]),"world_position":data.xpos[i].tolist()} for i in range(model.nbody)]
    sites=[{"name":name(model,mujoco.mjtObj.mjOBJ_SITE,i),"body_id":int(model.site_bodyid[i]),"world_position":data.site_xpos[i].tolist()} for i in range(model.nsite)]
    source={"actuators":actuators,"scalar_joints":joints,"bodies":bodies,"sites":sites,"starting_keyframe":0 if model.nkey else None}
    save(out/"control-source.json",source)
    prompt=("Read the task and actual compiled actuator laws, joint ranges and body hierarchy. Choose a coordinated bounded actuator experiment, not hand-authored poses. Return JSON only: {duration:number, controls:[{name:string,knots:[number,number,number,number,number,number]}], target_joint:exact scalar joint name or integer joint ID, direction:1 or -1, reason:string, limitations:string, observation:{endpoint_kind:'site' or 'body',endpoint:string,base_body:string,expected_moving_joints:[string]}}. Duration 3–8 s. Six equally spaced control knots including the initial value at knot 0, intermediate reach, and last two knots holding the initial control for settling if the task is return-to-start. Use the correct source actuator units (position or force as applicable), never directly set qpos. Unlisted controls retain initial values. Use exact existing names. Distinguish actuator identifiers from scalar joint identifiers; direct actuator-to-joint mappings are listed in transmission_ids. Pick a genuine end-effector site when available, otherwise distal body origin and disclose limitation. If the question concerns multiple independently moving limbs or endpoints, include additional_observations as an array of the same observation objects, one per other relevant endpoint, with distinct names and corresponding moving joints. For synchronized movement use overlapping motion intervals and independent actuators for each limb. Include all source joints you intend to coordinate, not arbitrary unrelated joints. Choose meaningful moderate excursions, avoid contact tasks unless asked. Do not claim that proposed controls guarantee endpoint success. Task: "+question+"\nCompiled source: "+json.dumps(source))
    async def call():
        async with httpx.AsyncClient(timeout=180,trust_env=False) as c:
            diagnostic="";previous=None
            for attempt in range(4):
                try:
                    raw=await complete(c,"gemini",os.environ["DECLIC_AUTHOR_MODEL"],os.environ["GEMINI_API_KEY"],prompt+diagnostic,6500)
                    (out/f"control-attempt-{attempt}.txt").write_text(raw)
                    previous=single_plan(raw);p=bind_plan(json.loads(json.dumps(previous)),actuators,joints);chosen,qa=validate(model,p,actuators,joints)
                    return p,chosen,qa
                except httpx.HTTPStatusError as e:
                    if e.response.status_code not in (429,500,502,503,504) or attempt==3:raise
                    await asyncio.sleep(10*2**attempt)
                except (ValueError,KeyError,TypeError) as e:
                    diagnostic="\nRepair these tool-call errors in the next complete JSON response: "+str(e)+"\nPrevious attempted plan: "+json.dumps(previous,ensure_ascii=False)+"\nPreserve valid actuator controls and knots when repairing only a reference. Use the compiled transmission and scalar joint table above."
                    print("Control plan diagnostic:",str(e),flush=True)
                    if attempt==3:raise
    p,chosen,qa=asyncio.run(call());save(out/"control-plan.json",p);return p,chosen,qa
def resolve_joint(value,actuators,joints):
    # Names and numeric IDs come from the compiled inventory. An actuator name
    # may bind to its unique scalar joint only when its actual transmission is
    # a direct joint transmission (not tendon, site, body or slider-crank).
    byname={j["name"]:j for j in joints};byid={j["id"]:j for j in joints}
    if isinstance(value,str) and value in byname:return value
    if type(value) is int and value in byid:return byid[value]["name"]
    matches=[a for a in actuators if a["name"]==value and a["transmission_type"] in (0,1)]
    if len(matches)==1 and matches[0]["transmission_ids"][0] in byid:
        return byid[matches[0]["transmission_ids"][0]]["name"]
    raise ValueError(f"Unbound joint reference {value!r}; choose exact scalar joint name or integer ID from {list(byname)}")

def bind_plan(p,actuators,joints):
    # Normalize references only; never change the selected controls or knots.
    p["target_joint"]=resolve_joint(p["target_joint"],actuators,joints)
    for observation in [p["observation"],*p.get("additional_observations",[])]:
        if not isinstance(observation["expected_moving_joints"],list):raise ValueError("Expected moving joints must be a list")
        observation["expected_moving_joints"]=list(dict.fromkeys(resolve_joint(j,actuators,joints) for j in observation["expected_moving_joints"]))
    return p

def validate(model,p,actuators,joints):
    if not 3<=float(p["duration"])<=8 or p["direction"] not in (1,-1):raise ValueError("Invalid duration or direction")
    byname={a["name"]:a for a in actuators};chosen={}
    for row in p["controls"]:
        a=byname.get(row["name"]);v=np.asarray(row["knots"],float)
        if a is None or a["id"] in chosen or v.shape!=(6,) or not np.isfinite(v).all():raise ValueError("Use six finite knots per distinct existing actuator")
        if np.min(v)<a["range"][0] or np.max(v)>a["range"][1]:raise ValueError("Knots outside source control range: "+row["name"])
        if abs(v[0]-a["initial"])>1e-6:raise ValueError("First knot must be source initial control: "+row["name"])
        chosen[a["id"]]=v
    if not chosen:raise ValueError("No selected actuators")
    byjoint={j["name"]:j for j in joints}
    if p["target_joint"] not in byjoint:raise ValueError("Unknown target_joint")
    o=p["observation"]
    if o["endpoint_kind"] not in ("site","body"):raise ValueError("Invalid endpoint kind")
    ek=mujoco.mjtObj.mjOBJ_SITE if o["endpoint_kind"]=="site" else mujoco.mjtObj.mjOBJ_BODY
    if mujoco.mj_name2id(model,ek,o["endpoint"])<0 or mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_BODY,o["base_body"])<0:raise ValueError("Unknown endpoint or base")
    j=o["expected_moving_joints"]
    if not isinstance(j,list) or not j or len(set(j))!=len(j) or not set(j)<=set(byjoint):raise ValueError("Unknown expected moving joint")
    extras=p.get("additional_observations",[])
    if not isinstance(extras,list) or len(extras)>7:raise ValueError("Invalid additional observations")
    endpoints={(o["endpoint_kind"],o["endpoint"])}
    for x in extras:
        if x["endpoint_kind"] not in ("site","body"):raise ValueError("Invalid additional endpoint kind")
        ek=mujoco.mjtObj.mjOBJ_SITE if x["endpoint_kind"]=="site" else mujoco.mjtObj.mjOBJ_BODY
        key=(x["endpoint_kind"],x["endpoint"])
        if key in endpoints or mujoco.mj_name2id(model,ek,x["endpoint"])<0 or mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_BODY,x["base_body"])<0:raise ValueError("Unknown or duplicate additional endpoint")
        endpoints.add(key)
        j=x["expected_moving_joints"]
        if not isinstance(j,list) or not j or len(set(j))!=len(j) or not set(j)<=set(byjoint):raise ValueError("Unknown expected moving joint")
    return chosen,int(model.jnt_qposadr[byjoint[p["target_joint"]]["id"]])
def audit_motion(model,observation,observed,qtrack,plan):
    xyz=np.asarray([r["endpoint_relative_to_base"] for r in observed]);base=np.asarray([r["base_world"] for r in observed]);rot=np.asarray([r["base_rotation"] for r in observed])
    excursion=np.linalg.norm(xyz-xyz[0],axis=1);delta=np.diff(xyz,axis=0);path_length=float(np.sum(np.linalg.norm(delta,axis=1)))
    names=set(observation["expected_moving_joints"]);joint_rows=[]
    for i in range(model.njnt):
        kind=int(model.jnt_type[i])
        if kind not in (2,3):continue
        jname=name(model,mujoco.mjtObj.mjOBJ_JOINT,i);q=qtrack[:,int(model.jnt_qposadr[i])]
        unit="rad" if kind==3 else "m"
        peak=float(np.max(abs(q-q[0])));joint_rows.append({"name":jname,"unit":unit,"expected":jname in names,"excursion":peak,"return_error":float(abs(q[-1]-q[0])),"over_observation_threshold":peak>(.035 if kind==3 else .001),"range_violation":float(max(0.,model.jnt_range[i,0]-min(q),max(q)-model.jnt_range[i,1])) if model.jnt_limited[i] else None})
    peak=float(max(excursion));ret=float(excursion[-1])
    return {"observation":observation,"duration":observed[-1]["time"],"endpoint_excursion_m":peak,"endpoint_return_error_m":ret,"return_error_fraction_of_excursion":ret/peak if peak>1e-10 else None,"endpoint_path_length_m":path_length,"base_translation_max_m":float(np.max(np.linalg.norm(base-base[0],axis=1))),"base_rotation_matrix_max_error":float(np.max(abs(rot-rot[0]))),"joints":joint_rows,"expected_joints_with_measured_motion":sum(r["expected"] and r["over_observation_threshold"] for r in joint_rows),"other_joints_with_measured_motion":sum(not r["expected"] and r["over_observation_threshold"] for r in joint_rows),"solver_warning_counts":observed[-1]["warning_counts"],"scope":"Measured native trajectory and scalar joint excursions; 2-degree / 1-mm reporting thresholds are descriptive, not universal scientific validity. No pre-specified Cartesian target, collision-free or grasping claim."}
