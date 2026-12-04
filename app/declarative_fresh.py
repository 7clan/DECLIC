"""Opt-in direct declarative equation bridge. No subject templates or generated motion code."""
import json
import numpy as np
from scipy.spatial.transform import Rotation
from .declarative_rigid import solve_rigid_sequence,local_pose_tracks,pose
from .structural_scene3d import assemble_payload

def compile_direct(blueprint,graph,measured,proposal,sources):
    if set(proposal)!={"mode","reason","fixed","relations"} or proposal["mode"]!="rigid" or not isinstance(proposal["reason"],str):
        raise ValueError("Expected rigid equation proposal")
    if measured.get("status")!="measured":raise ValueError("Measured rest geometry required")
    rest={}
    for r in measured["rest_frames"]:
        m=np.asarray(r["matrix_world"],float).reshape(4,4,order="F")
        if not np.isfinite(m).all() or np.max(abs(m[:3,:3].T@m[:3,:3]-np.eye(3)))>1e-7 or np.linalg.det(m[:3,:3])<0:raise ValueError("Nonrigid rest transform")
        rest[r["id"]]={"position":m[:3,3].tolist(),"quaternion":Rotation.from_matrix(m[:3,:3]).as_quat().tolist()}
    lesson=assemble_payload(blueprint,graph)
    prefix="return api.assembleGraph("
    code=lesson["world_code"]
    if not code.startswith(prefix) or not code.endswith(");"):raise ValueError("Unexpected geometry contract")
    data=json.loads(code[len(prefix):-2]);parts=data["parts"]
    if set(rest)!={p["id"] for p in parts} or not 1<=len(rest)<=16:raise ValueError("Rest inventory mismatch or limit")
    anchors={a["id"]:a for a in measured["anchors"]}
    pages={s["page"]+1 for s in sources if type(s.get("page")) is int}
    def evidence(r):
        if type(r.get("page")) is not int or r["page"] not in pages or not isinstance(r.get("basis"),str) or len(r["basis"].strip())<3:raise ValueError("Source page and basis required")
    def anchor(k):
        a=anchors.get(k)
        if not a or a.get("within_local_aabb") is not True or a["component_id"] not in rest:raise ValueError("Unknown or out-of-bounds anchor: "+str(k))
        return a["component_id"],a["local_point"]
    def unit(v):
        a=np.asarray(v,float)
        if a.shape!=(3,) or not np.isfinite(a).all() or np.linalg.norm(a)<1e-10:raise ValueError("Invalid axis")
        return a/np.linalg.norm(a)
    fixed=proposal["fixed"];relations=proposal["relations"]
    if not isinstance(fixed,list) or not isinstance(relations,list) or not 1<=len(fixed)<=16 or not 1<=len(relations)<=40:raise ValueError("Bounded equation inventory required")
    common=[];drivers=[];seen=set();ground=set();edges={k:set() for k in rest}
    for r in fixed:
        if set(r)!={"body","page","basis"} or r["body"] not in rest or r["body"] in ground:raise ValueError("Invalid fixed body")
        evidence(r);k=r["body"];ground.add(k);common.append({"id":"ground:"+k,"kind":"fixed","body":k,"pose":rest[k]})
    for r in relations:
        evidence(r);k=r.get("id");kind=r.get("kind")
        if not isinstance(k,str) or not k or k.startswith("ground:") or k in seen:raise ValueError("Duplicate or reserved relation ID")
        seen.add(k)
        base={"id","kind","page","basis"}
        if kind=="coincident" and set(r)==base|{"anchor_a","anchor_b"}:
            a,pa=anchor(r["anchor_a"]);b,pb=anchor(r["anchor_b"])
            item={"id":k,"kind":kind,"a":a,"b":b,"local_a":pa,"local_b":pb}
        elif kind in ("axis_alignment","rest_rotation","driven_rotation"):
            fields={"a","b"}|({"axis_a","axis_b"} if kind=="axis_alignment" else {"axis_a","keys"} if kind=="driven_rotation" else set())
            if set(r)!=base|fields:raise ValueError("Malformed orientation equation")
            a,b=r["a"],r["b"]
            if a not in rest or b not in rest:raise ValueError("Unknown body")
            _,qa=pose(rest[a]);_,qb=pose(rest[b]);relative=qa.inv()*qb
            if kind=="axis_alignment":
                item={"id":k,"kind":kind,"a":a,"b":b,"axis_a":unit(r["axis_a"]).tolist(),"axis_b":unit(r["axis_b"]).tolist()}
            elif kind=="rest_rotation":
                item={"id":k,"kind":"relative_rotation","a":a,"b":b,"quaternion":relative.as_quat().tolist()}
            else:
                keys=np.asarray(r["keys"],float)
                if keys.ndim!=2 or keys.shape[1]!=2 or not 2<=len(keys)<=24 or not np.isfinite(keys).all() or keys[0,0]!=0 or keys[-1,0]!=1 or np.any(np.diff(keys[:,0])<=0) or np.max(abs(keys[:,1]))>30:raise ValueError("Invalid driver keys")
                drivers.append((k,a,b,unit(r["axis_a"]),keys,relative));item=None
        else:raise ValueError("Unknown or malformed equation")
        if a==b:raise ValueError("Self relationship")
        edges[a].add(b);edges[b].add(a)
        if item is not None:common.append(item)
    reachable=set(ground)
    while True:
        expanded=reachable|{b for a in reachable for b in edges[a]}
        if expanded==reachable:break
        reachable=expanded
    if reachable!=set(rest):raise ValueError("Disconnected body inventory")
    if not drivers or not any(np.ptp(k[:,1])>1e-5 for _,_,_,_,k,_ in drivers):raise ValueError("No changing driver")
    frames=[]
    for i in range(81):
        rows=list(common)
        for k,a,b,axis,keys,q0 in drivers:
            angle=float(np.interp(i/80,keys[:,0],keys[:,1]))
            q=Rotation.from_rotvec(axis*angle)*q0
            rows.append({"id":k,"kind":"relative_rotation","a":a,"b":b,"quaternion":q.as_quat().tolist()})
        frames.append(rows)
    solved=solve_rigid_sequence(rest,frames)
    if len(solved)!=81 or not all(r["satisfied"] and not r["locally_underdetermined"] for r in solved):raise ValueError("Infeasible or underdetermined equations")
    tracks=local_pose_tracks(parts,solved,rest)
    if not tracks:raise ValueError("No changed transforms")
    data.pop("behavior",None);data["motion_code"]="";data["motion_mode"]="declarative_rigid_pose_tracks"
    data["declarative_pose_tracks"]={k:[[round(v,8) for v in row] for row in rows] for k,rows in tracks.items()}
    code=prefix+json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False)+");"
    if len(code)>24000:raise ValueError("Scene size limit")
    lesson["world_code"]=code
    return lesson,{"status":"compiled","proposal":proposal,"solved_poses":[r["poses"] for r in solved],"max_residual":max(r["maximum_normalized_residual"] for r in solved),"continuation_recovery_count":sum(r.get("continuation_recovery",{}).get("used",False) for r in solved),"geometry_preserved":True,"source_dimensions_verified":False,"scientific_certification":False,"continuous_branch_certified":False}
