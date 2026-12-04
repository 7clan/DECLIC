"""Evidence-only harness. Identical response comparisons; no subject fixes."""
import hashlib,json,math,sys
from pathlib import Path
def read(path):
    return json.loads(path.read_text()) if path.exists() else {}
def dump(path,x):
    path.write_text(json.dumps(x,indent=2,ensure_ascii=False))
def digest(x):
    return hashlib.sha256(x.encode()).hexdigest()
def extract(report,target):
    r=read(report);a=r.get("full_response") or {}
    codes={s.get("code3d") for s in a.get("steps",[]) if s.get("code3d")}
    if a.get("mode")!="live_ai" or a.get("visual_mode")!="custom3d" or len(codes)!=1:return False
    code=next(iter(codes));prefix="return api.assembleGraph("
    if not code.startswith(prefix) or not code.endswith(");"):return False
    payload=json.loads(code[len(prefix):-2])
    if payload.get("motion_mode")!="ai_authored_transform_only" or not payload.get("parts") or not payload.get("motion_code"):return False
    if (a.get("scientific_library") or {}).get("pipeline")!="structural_library_ai_motion_v1":return False
    dump(target,a);return True
def metrics(folder):
    r=read(folder/"results.json");samples=r.get("scene_phase_samples") or []
    vis=[s.get("visual",{}) for s in samples]
    code={digest(s["code3d"]) for s in r.get("steps",[]) if s.get("code3d")}
    def txt(name):
        p=folder/name
        return p.read_text().strip() if p.exists() else None
    def max_known(field):
        v=[x[field] for x in vis if field in x]
        return max(v) if v else None
    return {"runtime_commit":txt("runtime-commit.txt"),"recording_mode":txt("recording-mode.txt"),"recording_exit":txt("recording-exit.txt"),"audit_exit":txt("audit-exit.txt"),"generation":r.get("generation"),"error":r.get("error"),"source_sha256":r.get("source_sha256"),"world_sha256s":sorted(code),"phase_count":len(samples),"automatic_cutaway_phases":sum(bool(x.get("automatic_cutaway")) for x in vis),"max_local_clipped_meshes":max_known("local_clipped_mesh_count"),"max_camera_facing_exposures":max_known("camera_facing_exposure_count"),"max_temporary_faded_meshes":max_known("temporary_faded_mesh_count"),"shell_candidates":vis[0].get("shells",[]) if vis else [],"visible_motion":bool(r.get("checks",{}).get("visible_3d_motion")),"video_present":(folder/"structural-lesson-trimmed.mp4").exists(),"pinned_generation_log_entries":sum("PINNED_MODEL {" in l for l in (folder/"server.log").read_text().splitlines()) if (folder/"server.log").exists() else None}
def compare(out):
    runs={p.name:metrics(p) for p in sorted(out.iterdir()) if p.is_dir()}
    pairs=[("baseline-fresh","corrected-replay"),("baseline-replay","corrected-fresh")]
    report={"runs":runs,"matched_pair":None,"scientific_certification":False,"visual_review_pending":True}
    for a,b in pairs:
        if a not in runs or b not in runs:continue
        x,y=runs[a],runs[b]
        replay=y if b.endswith("replay") else x
        same=bool(x["world_sha256s"]) and x["world_sha256s"]==y["world_sha256s"] and x["source_sha256"]==y["source_sha256"]
        report["matched_pair"]={"baseline":a,"corrected":b,"identical_world_and_source":same,"replay_generation_log_entries":replay["pinned_generation_log_entries"]}
        if not same or x["phase_count"]!=81 or y["phase_count"]!=81:break
        old=read(out/a/"results.json")["scene_phase_samples"];new=read(out/b/"results.json")["scene_phase_samples"]
        maxima={};geometry=True;flags=True;phases=True;identity=True
        for u,v in zip(old,new):
            phases=phases and abs(u["progress"]-v["progress"])<1e-8
            g,h=u["graph"],v["graph"]
            geometry=geometry and all(g.get(k)==h.get(k) for k in ("inventory","rest_frames","geometry_capabilities","motion_mode"))
            aa={t["id"]:t for t in g.get("transforms",[])};bb={t["id"]:t for t in h.get("transforms",[])}
            identity=identity and bool(aa) and set(aa)==set(bb)
            for k in aa.keys()&bb.keys():
                flags=flags and aa[k]["visible"]==bb[k]["visible"]
                for field in ("position","quaternion","scale"):
                    p,q=aa[k][field],bb[k][field]
                    e=max(abs(c-d) for c,d in zip(p,q))
                    if field=="quaternion":e=min(e,max(abs(c+d) for c,d in zip(p,q)))
                    maxima[field]=max(maxima.get(field,0),e)
        report["matched_pair"].update({"phase_count":81,"phases_match":phases,"geometry_and_rest_frames_identical":geometry,"transform_ids_identical":identity,"visibility_flags_identical":flags,"max_transform_differences":maxima,"automatic_fading_eliminated":y["automatic_cutaway_phases"]==0,"execution_comparison_complete":bool(geometry and identity and phases and flags and maxima and max(maxima.values())<1e-7 and replay["pinned_generation_log_entries"]==0 and x["video_present"] and y["video_present"] and x["recording_exit"]=="0" and y["recording_exit"]=="0")})
        break
    dump(out/"paired-comparison.json",report);print(json.dumps(report))
    return bool((report["matched_pair"] or {}).get("execution_comparison_complete"))
if __name__=="__main__":
    if sys.argv[1]=="extract":raise SystemExit(0 if extract(Path(sys.argv[2]),Path(sys.argv[3])) else 1)
    raise SystemExit(0 if compare(Path(sys.argv[1])) else 1)
