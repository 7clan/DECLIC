"""Frozen evidence fixture: source-backed rigid assembly, no new AI.

The role/endpoint mapping is manual and intentionally confined to this fixture.
The solver/validator/runtime do not contain any subject-specific code.
"""
import copy,hashlib,json,math,sys
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from scipy.spatial.transform import Rotation
from app.declarative_rigid import solve_rigid_sequence,local_pose_tracks,pose
from app.rigid_assembly_validation import validate_spans,connection_errors,match_measured_span

ARCHIVES={
 "fourbar":("4d0eca51b75d83f61cc52fb1bba6ffc8aded08440c9d77757a029cbccdb52665","corrected-fresh/results.json","corrected-fresh/structural-lesson-trimmed.mp4"),
 "grey-arm":("0d54d41426e3c2b137dbb023fb2512f0c0c4e20218a0498fdea5b25e4095f748","results.json","structural-lesson-trimmed.mp4"),
 "pendulum":("78a1fed6ff3461581fc0b8b676ab54888806a3ed3cac9651fbf6a1aacd9e0465","results.json","structural-lesson-trimmed.mp4")}
def dump(path,obj):path.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False))
def load_archive(kind,path,out):
    sha,rp,vp=ARCHIVES[kind]
    assert hashlib.sha256(path.read_bytes()).hexdigest()==sha
    with ZipFile(path) as z:
        r=json.loads(z.read(rp))
        dump(out/"original-report.json",r)
        (out/"original-video.mp4").write_bytes(z.read(vp))
    return r
def body(p,q=None):return {"position":list(p),"quaternion":[0,0,0,1] if q is None else list(q)}
def rot(angle):return Rotation.from_rotvec([0,0,angle]).as_quat().tolist()
def join(id,a,b,pa,pb):return {"id":id,"kind":"coincident","a":a,"b":b,"local_a":pa,"local_b":pb}
def axis(id,a,b):return {"id":id,"kind":"axis_alignment","a":a,"b":b,"axis_a":[0,0,1],"axis_b":[0,0,1]}
def rest_poses(report):
    result={}
    for x in report["scene_phase_samples"][0]["graph"]["rest_frames"]:
        m=np.array(x["matrix_world"]).reshape(4,4,order="F")
        assert np.max(abs(m[:3,:3].T@m[:3,:3]-np.eye(3)))<1e-7
        result[x["id"]]=body(m[:3,3],Rotation.from_matrix(m[:3,:3]).as_quat())
    return result
def code_of(report):
    codes={s["code3d"] for s in report["steps"] if s.get("code3d")}
    assert len(codes)==1
    return codes.pop()
def decode(code):
    prefix="return api.assembleGraph("
    assert code.startswith(prefix) and code.endswith(");")
    return json.loads(code[len(prefix):-2])
def prepare(kind,archive,out):
    out.mkdir(parents=True,exist_ok=True)
    r=load_archive(kind,archive,out);answer=copy.deepcopy(r["full_response"])
    answer["provider"]="archive-replay"
    original=code_of(r);data=decode(original)
    dump(out/"reference-response.json",answer)
    if kind!="fourbar":return
    # These spans are read from the exact archived cylinder calls, not the
    # inaccurate AI anchor declarations. Confirm them against real worker mesh
    # endpoint receipts in compare(). No guessed endpoints enter production.
    base,crank,coupler,follower="link_1_base","link_2_crank","link_3_coupler","link_4_follower"
    spans={base:[[-4,0,0],[4,0,0]],crank:[[0,0,0],[2.5,4.33,0]],coupler:[[0,0,0],[8,0,0]],follower:[[0,0,0],[-1.5,5.2,0]]}
    expected={base:8,crank:5,coupler:8,follower:6}
    parts={p["id"]:p for p in data["parts"]};assert set(parts)==set(spans)
    for k,a,b in [(base,"[-4, 0, 0]","[4, 0, 0]"),(crank,"[0, 0, 0]","[2.5, 4.33, 0]"),(coupler,"[0, 0, 0]","[8, 0, 0]"),(follower,"[0, 0, 0]","[-1.5, 5.2, 0]")]:
        assert ("api.cylinder("+a+", "+b+",") in parts[k]["module_code"]
    audit=validate_spans(spans,expected);assert not audit["all_source_lengths_match"]
    dump(out/"source-length-validation.json",audit)
    for variant in ("as-drawn","source-dimensions"):
        candidate=copy.deepcopy(data);local=copy.deepcopy(spans);changes=[]
        if variant=="source-dimensions":
            # Bounded fixture-only length correction; retain direction, radius,
            # material, all other mesh code and hierarchy. No silent scaling.
            for k,old in [(crank,"[2.5, 4.33, 0]"),(follower,"[-1.5, 5.2, 0]")]:
                before=np.array(local[k][1]);after=before/np.linalg.norm(before)*expected[k]
                local[k][1]=after.tolist()
                p=next(p for p in candidate["parts"] if p["id"]==k)
                # Replace every exact endpoint literal, including matching pin
                # position in crank (which uses set rather than array syntax).
                text=p["module_code"];new=json.dumps(after.tolist())
                assert text.count(old)==1
                text=text.replace(old,new)
                if k==crank:
                    assert text.count("joint.position.set(2.5, 4.33, 0)")==1
                    text=text.replace("joint.position.set(2.5, 4.33, 0)","joint.position.set("+", ".join(map(str,after))+")")
                p["module_code"]=text
                changes.append({"body":k,"old_endpoint":before.tolist(),"new_endpoint":after.tolist(),"source_length":expected[k]})
        length_a=float(np.linalg.norm(local[crank][1]));length_b=float(np.linalg.norm(local[coupler][1]));length_c=float(np.linalg.norm(local[follower][1]))
        a0=math.atan2(local[crank][1][1],local[crank][1][0]);c0=math.atan2(local[follower][1][1],local[follower][1][0])
        # Seed branch using a rough upper configuration, not analytic motion.
        # The simultaneous solver determines every dependent pose.
        seed={base:body([0,0,0]),crank:body([-4,0,0],rot(-a0)),coupler:body([-4+length_a,0,0],rot(.65)),follower:body([4,0,0],rot(.9-c0))}
        joints=[join("ground-input",base,crank,local[base][0],local[crank][0]),join("input-coupler",crank,coupler,local[crank][1],local[coupler][0]),join("coupler-output",coupler,follower,local[coupler][1],local[follower][1]),join("output-ground",follower,base,local[follower][0],local[base][1])]
        common=[{"id":"fixed","kind":"fixed","body":base,"pose":seed[base]},*joints,axis("axis1",base,crank),axis("axis2",crank,coupler),axis("axis3",coupler,follower),axis("axis4",follower,base)]
        frames=[common+[{"id":"driver","kind":"relative_rotation","a":base,"b":crank,"quaternion":rot(2*math.pi*i/80-a0)}] for i in range(81)]
        rows=solve_rigid_sequence(seed,frames)
        assert len(rows)==81 and all(x["satisfied"] for x in rows)
        assert not any(x["locally_underdetermined"] for x in rows)
        # Independent circle intersection checks assembly branch, dimensions,
        # and trajectory; this oracle is never used to produce solver poses.
        errors=[]
        for i,x in enumerate(rows):
            theta=2*math.pi*i/80;A=np.array([-4+length_a*math.cos(theta),length_a*math.sin(theta)])
            delta=np.array([4,0])-A;d=np.linalg.norm(delta);u=delta/d
            along=(length_b**2-length_c**2+d*d)/(2*d);h=math.sqrt(length_b**2-along**2)
            B=A+along*u+h*np.array([-u[1],u[0]])
            p,q=pose(x["poses"][coupler])
            errors.append(float(max(np.linalg.norm(p-np.r_[A,0]),np.linalg.norm(p+q.apply(local[coupler][1])-np.r_[B,0]))))
        assert max(errors)<1e-6
        tracks=local_pose_tracks(candidate["parts"],rows,rest_poses(r))
        candidate.pop("behavior",None);candidate["motion_code"]="";candidate["motion_mode"]="declarative_rigid_pose_tracks";candidate["declarative_pose_tracks"]={k:[[round(v,8) for v in row] for row in track] for k,track in tracks.items()}
        code="return api.assembleGraph("+json.dumps(candidate,separators=(",",":"),ensure_ascii=False,allow_nan=False)+");"
        # No change to geometry in the first candidate, no other changes to
        # the geometry/assembly definitions in the source-sized candidate.
        if variant=="as-drawn":assert candidate["parts"]==data["parts"]
        assert len(code)<=24000,len(code)
        a=copy.deepcopy(answer)
        for step in a["steps"]:
            if step.get("code3d"):step["code3d"]=code
        # The unchanged narration describes nominal source lengths. Label
        # as-drawn discrepancy explicitly instead of treating it as correct.
        if variant=="as-drawn":a["steps"][0]["narration"]="Experimental geometry-preserving replay. The drawn follower is shorter than the source dimension; this is a connection test, not a source-accurate model. "+a["steps"][0]["narration"]
        a["notice"]="Experimental deterministic rigid assembly replay; manually mapped source roles; not scientifically certified"
        d=out/variant;d.mkdir(exist_ok=True)
        dump(d/"response.json",a);dump(d/"solved-poses.json",rows)
        dump(d/"contract.json",{"spans":local,"expected_source_lengths":expected,"connections":joints,"geometry_changes":changes,"geometry_definitions_unchanged":candidate["parts"]==data["parts"],"source_validation":validate_spans(local,expected),"max_reference_error":max(errors),"track_ids":list(tracks),"manual_role_mapping":True})
def compare(kind,out):
    old=json.loads((out/"original-report.json").read_text());report={"subject":kind,"scientific_certification":False,"visual_review_pending":True}
    if kind=="fourbar":
        report["variants"]={}
        for variant in ("as-drawn","source-dimensions"):
            d=out/variant;c=json.loads((d/"contract.json").read_text());r=json.loads((d/"results.json").read_text());samples=r["scene_phase_samples"];assert len(samples)==81
            target=json.loads((d/"solved-poses.json").read_text());maxima={};pose_error=0.;scale_error=0.;span_error=0.
            for i,s in enumerate(samples):
                assert abs(s["progress"]-i/80)<1e-8
                g=s["graph"];assert g["motion_mode"]=="declarative_rigid_pose_tracks"
                actual={t["id"]:t for t in g["transforms"]}
                for k,endpoints in c["spans"].items():
                    span_error=max(span_error,match_measured_span(g["measured_spans"],k,endpoints))
                    p,q=pose(actual[k]);a,b=pose(target[i]["poses"][k])
                    pose_error=max(pose_error,float(np.linalg.norm(p-a)),float((q.inv()*b).magnitude()))
                    scale_error=max(scale_error,max(abs(np.array(actual[k]["scale"])-1)))
                for k,v in connection_errors(actual,c["connections"]).items():maxima[k]=max(maxima.get(k,0),v)
            assert max(maxima.values())<1e-6 and pose_error<1e-6 and scale_error<1e-7
            assert r["checks"]["visible_3d_motion"]
            assert samples[0]["graph"]["inventory"]==old["scene_phase_samples"][0]["graph"]["inventory"]
            report["variants"][variant]={"phases":81,"joint_max_separations":maxima,"mesh_endpoint_match_error":span_error,"max_pose_error":pose_error,"max_scale_error":scale_error,"source_validation":c["source_validation"],"geometry_changes":c["geometry_changes"],"geometry_definitions_unchanged":c["geometry_definitions_unchanged"],"max_reference_error":c["max_reference_error"],"continuous_interpolation_certified":False}
    else:
        r=json.loads((out/"reference"/"results.json").read_text());a,b=old["scene_phase_samples"],r["scene_phase_samples"]
        assert len(a)==len(b)==81 and code_of(old)==code_of(r)
        maximum=0.
        for u,v in zip(a,b):
            assert u["graph"]["inventory"]==v["graph"]["inventory"] and u["graph"]["rest_frames"]==v["graph"]["rest_frames"]
            x={t["id"]:t for t in u["graph"]["transforms"]};y={t["id"]:t for t in v["graph"]["transforms"]}
            assert set(x)==set(y)
            for k in x:
                assert x[k]["visible"]==y[k]["visible"]
                for field in ("position","quaternion","scale"):maximum=max(maximum,max(abs(p-q) for p,q in zip(x[k][field],y[k][field])))
        assert maximum<1e-7 and r["checks"]["visible_3d_motion"]
        report.update({"phase_count":81,"original_code_preserved":True,"max_transform_difference":maximum})
    dump(out/"rigid-assembly-results.json",report);print(json.dumps(report))
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(sys.argv[2],Path(sys.argv[3]),Path(sys.argv[4]))
    else:compare(sys.argv[2],Path(sys.argv[3]))
