"""Generic closed-loop proof and source-backed archived pendulum experiment."""
import copy,hashlib,json,math,sys
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from scipy.spatial.transform import Rotation
from app.declarative_rigid import solve_rigid,solve_rigid_sequence,local_pose_tracks,pose
ARCHIVE="bbc6d53f966e35de57b78778ec2599aff426bf9b716ec043de4ee83bc71db992"
def dump(path,x):path.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False))
def body(p,q=None):return {"position":list(p),"quaternion":[0,0,0,1] if q is None else list(q)}
def rot(z):return Rotation.from_rotvec([0,0,z]).as_quat().tolist()
def fixed(k,p):return {"id":"fixed_"+k,"kind":"fixed","body":k,"pose":p}
def join(id,a,b,pa,pb):return {"id":id,"kind":"coincident","a":a,"b":b,"local_a":pa,"local_b":pb}
def relative(id,a,b,q):return {"id":id,"kind":"relative_rotation","a":a,"b":b,"quaternion":q}
def hinge(id,a,b):return {"id":id,"kind":"axis_alignment","a":a,"b":b,"axis_a":[0,0,1],"axis_b":[0,0,1]}
def closed_loop():
    # Source-like four-bar lengths are independent test inputs; no subject code
    # in the solver. Analytic circle intersection is ONLY the reference oracle.
    d,a,b,c=8.,5.,8.,6.
    def expected(theta):
        A=np.array([a*math.cos(theta),a*math.sin(theta)])
        delta=np.array([d,0])-A;s=np.linalg.norm(delta);u=delta/s
        x=(b*b-c*c+s*s)/(2*s);h=math.sqrt(b*b-x*x)
        B=A+x*u+h*np.array([-u[1],u[0]])
        return A,B
    A,B=expected(0)
    angle=lambda p:math.atan2(p[1],p[0])
    bodies={"ground":body([0,0,0]),"input":body([0,0,0]),"coupler":body([*A,0],rot(angle(B-A))),"output":body([d,0,0],rot(angle(B-np.array([d,0]))))}
    common=[fixed("ground",bodies["ground"]),join("A","ground","input",[0,0,0],[0,0,0]),join("B","input","coupler",[a,0,0],[0,0,0]),join("C","coupler","output",[b,0,0],[c,0,0]),join("D","ground","output",[d,0,0],[0,0,0]),hinge("Baxis","input","coupler"),hinge("Caxis","coupler","output"),hinge("Daxis","ground","output")]
    rows=solve_rigid_sequence(bodies,[common+[relative("driver","ground","input",rot(2*math.pi*i/80))] for i in range(81)])
    assert len(rows)==81 and all(r["satisfied"] for r in rows)
    error=[]
    for i,r in enumerate(rows):
        A,B=expected(2*math.pi*i/80);p,q=pose(r["poses"]["coupler"])
        error.append(max(np.linalg.norm(p-np.r_[A,0]),np.linalg.norm(p+q.apply([b,0,0])-np.r_[B,0])))
    # Deliberate incompatible closed-loop constraint must not pass.
    bad=solve_rigid(bodies,common+[relative("driver","ground","input",rot(0)),join("impossible","ground","input",[100,0,0],[0,0,0])])
    assert not bad["satisfied"] and max(error)<1e-6
    return {"phases":len(rows),"maximum_reference_error":float(max(error)),"max_normalized_residual":max(r["maximum_normalized_residual"] for r in rows),"impossible_rejected":not bad["satisfied"],"maximum_underdetermined_dofs":max(r["free_dofs"]-r["jacobian_rank"] for r in rows),"scientific_certification":False}
def prepare(archive,out):
    out.mkdir(parents=True,exist_ok=True)
    dump(out/"closed-loop-proof.json",closed_loop())
    with ZipFile(archive) as z:
        raw=z.read("results.json");assert hashlib.sha256(raw).hexdigest()==ARCHIVE
        (out/"historical-report.json").write_bytes(raw)
        (out/"original-video.mp4").write_bytes(z.read("structural-lesson-trimmed.mp4"))
    report=json.loads(raw);answer=copy.deepcopy(report["full_response"])
    code=report["steps"][0]["code3d"];prefix="return api.assembleGraph("
    assert code.startswith(prefix) and code.endswith(");") and all(s["code3d"]==code for s in report["steps"])
    payload=json.loads(code[len(prefix):-2]);parts=payload["parts"];original=copy.deepcopy(parts)
    graph=answer["scientific_library"]["graph"];inventory={p["id"]:p for p in graph["parts"]}
    anchors={a["id"]:(p["id"],a["local_point"]) for p in graph["parts"] for a in p["named_anchors"]}
    assert set(inventory)=={"fixed_pivot","string","bob","restoring_force_vector"}
    def anchorjoin(id,a,b):
        owner_a,pa=anchors[a];owner_b,pb=anchors[b];return join(id,owner_a,owner_b,pa,pb)
    rest={}
    for r in report["scene_phase_samples"][0]["graph"]["rest_frames"]:
        m=np.array(r["matrix_world"]).reshape(4,4,order="F")
        assert np.max(np.abs(m[:3,:3].T@m[:3,:3]-np.eye(3)))<1e-7
        rest[r["id"]]=body(m[:3,3],Rotation.from_matrix(m[:3,:3]).as_quat())
    # Manually mapped source relationships for this test fixture only:
    # fixed pivot, rigid string, bob attached at string's end. The chosen
    # 0.3 rad amplitude is illustrative and inherited from archived behavior.
    # Force vector stays an inherited visual annotation, not a solved force.
    bodies={k:rest[k] for k in ["fixed_pivot","string","bob"]}
    common=[fixed("fixed_pivot",rest["fixed_pivot"]),anchorjoin("pivot_connection","pivot_anchor","string_top"),anchorjoin("bob_connection","string_bottom","bob_center"),relative("bob_orientation","string","bob",[0,0,0,1])]
    rows=solve_rigid_sequence(bodies,[common+[relative("illustrative_small_angle_driver","fixed_pivot","string",rot(.3*math.sin(2*math.pi*i/80)))] for i in range(81)])
    tracks=local_pose_tracks(parts,rows,rest)
    assert tracks and set(tracks)=={"string"}
    payload.pop("behavior",None);payload["motion_code"]="";payload["declarative_pose_tracks"]=tracks
    assert payload["parts"]==original
    new_code=prefix+json.dumps(payload,ensure_ascii=False,separators=(",",":"),allow_nan=False)+");"
    assert len(new_code)<=24000
    for s in answer["steps"]:
        if s.get("code3d"):s["code3d"]=new_code
    answer["provider"]="archive-replay"
    answer["notice"]="Experimental simultaneous rigid-pose replay of archived geometry. Illustrative small-angle cycle; force arrow retained as an annotation, not verified dynamics."
    answer["scientific_library"]["declarative_pose_replay"]={"manual_source_role_mapping":True,"original_report_sha256":ARCHIVE,"scientific_certification":False}
    dump(out/"solved-response.json",answer)
    dump(out/"solved-poses.json",rows)
    dump(out/"geometry-proof.json",{"geometry_payload_identical":True,"parts":len(parts),"track_ids":list(tracks),"max_normalized_residual":max(r["maximum_normalized_residual"] for r in rows),"source_sha256":report["source_sha256"],"source_url":report["source_url"],"original_code_sha256":hashlib.sha256(code.encode()).hexdigest(),"solved_code_sha256":hashlib.sha256(new_code.encode()).hexdigest(),"limitations":["manually mapped source roles","no AI generation","one illustrative small-angle cycle; original narration not retimed","force annotation not dynamically solved","interpolation is not a general continuous closed-loop solver"]})
    print((out/"closed-loop-proof.json").read_text(),(out/"geometry-proof.json").read_text())
def compare(out):
    old=json.loads((out/"historical-report.json").read_text());new=json.loads((out/"solved/results.json").read_text())
    samples=new.get("scene_phase_samples") or [];assert len(samples)==81
    assert old["scene_phase_samples"][0]["graph"]["inventory"]==samples[0]["graph"]["inventory"]
    assert old["scene_phase_samples"][0]["graph"]["rest_frames"]==samples[0]["graph"]["rest_frames"]
    source=json.loads((out/"solved-poses.json").read_text())
    maximum=0.;angle=0.;length=0.;base=0.;positions=[]
    for i,(sample,target) in enumerate(zip(samples,source)):
        assert abs(sample["progress"]-i/80)<1e-8
        actual={t["id"]:t for t in sample["graph"]["transforms"]}
        for k,t in target["poses"].items():
            p,q=pose(actual[k]);a,b=pose(t)
            maximum=max(maximum,float(np.linalg.norm(p-a)));angle=max(angle,float((q.inv()*b).magnitude()))
            assert np.max(np.abs(np.asarray(actual[k]["scale"])-1))<1e-7
        p,q=pose(actual["string"]);a,_=pose(actual["bob"]);pivot,_=pose(actual["fixed_pivot"])
        length=max(length,abs(np.linalg.norm(a-pivot)-3),np.linalg.norm(p+q.apply([0,-3,0])-a))
        base=max(base,float(np.linalg.norm(pivot-[0,3,0])))
        positions.append(a)
    travel=max(float(np.linalg.norm(p-positions[0])) for p in positions)
    r={"worker_phases":81,"geometry_inventory_identical":True,"rest_frames_identical":True,"max_position_error":maximum,"max_rotation_error_rad":angle,"max_link_or_joint_error_scene_units":float(length),"max_base_displacement":base,"bob_max_displacement":travel,"visible_motion":bool(new["checks"].get("visible_3d_motion")),"scientific_certification":False}
    dump(out/"worker-equivalence.json",r);print(json.dumps(r))
    assert max(maximum,angle,length,base)<1e-7 and travel>.1 and r["visible_motion"]
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]),Path(sys.argv[3]))
    else:compare(Path(sys.argv[2]))
