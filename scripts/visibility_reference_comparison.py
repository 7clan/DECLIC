"""Compare frozen reference to a renderer-only change, without regenerating geometry."""
import hashlib,json,math,sys
from pathlib import Path
from zipfile import ZipFile
ARCHIVE_SHA="4af7ad4ad2d2be9e162ad314d3cd4c1e7259b06116235beaa0813e39027f86d1"
WORLD_SHA="74bf3fa0038cd01226e528c0bb5385b0ede00d2822ab1732c87ab13c5ff27eef"
def main():
    source,out=Path(sys.argv[1]),Path(sys.argv[2]);out.mkdir(exist_ok=True)
    assert hashlib.sha256(source.read_bytes()).hexdigest()==ARCHIVE_SHA
    with ZipFile(source) as z:
        old=json.loads(z.read("results.json"))
        (out/"reference-original-video.mp4").write_bytes(z.read("structural-lesson-trimmed.mp4"))
    new=json.loads((out/"results.json").read_text())
    assert new["library_response_replay"] and not new["checks"]["live_english_pdf_grounded_generation"]
    for r in (old,new):
        assert r["steps"] and all(hashlib.sha256(s["code3d"].encode()).hexdigest()==WORLD_SHA for s in r["steps"])
    a,b=old["scene_phase_samples"],new["scene_phase_samples"]
    assert len(a)==len(b)==81
    maxima={};all_visible=True
    for x,y in zip(a,b):
        assert abs(x["progress"]-y["progress"])<1e-9
        for key in ("inventory","rest_frames","geometry_capabilities","motion_mode"):
            assert x["graph"][key]==y["graph"][key],key
        before={t["id"]:t for t in x["graph"]["transforms"]}
        after={t["id"]:t for t in y["graph"]["transforms"]}
        assert set(before)==set(after)
        for k,p in before.items():
            q=after[k];assert p["visible"]==q["visible"]
            all_visible=all_visible and q["visible"]
            for field in ("position","quaternion","scale"):
                u,v=p[field],q[field]
                error=max(abs(c-d) for c,d in zip(u,v))
                if field=="quaternion":error=min(error,max(abs(c+d) for c,d in zip(u,v)))
                maxima[field]=max(maxima.get(field,0),error)
    report={"geometry_and_motion_code_identical":True,"phase_count":81,"max_transform_differences":maxima,"all_component_visibility_flags_true":all_visible,"old_auto_faded_phases":sum(s["visual"]["automatic_cutaway"] for s in a),"new_auto_faded_phases":sum(s["visual"]["automatic_cutaway"] for s in b),"new_temporary_faded_meshes_max":max(s["visual"]["temporary_faded_mesh_count"] for s in b),"manual_opt_in_all_phases":all(s["visual"]["inspection_policy"]=="manual_opt_in" for s in b),"new_local_clipped_meshes_max":max(s["visual"]["local_clipped_mesh_count"] for s in b),"new_camera_facing_exposures_max":max(s["visual"]["camera_facing_exposure_count"] for s in b),"scientific_certification":False,"visual_review_pending":True}
    (out/"visibility-comparison.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
    assert max(maxima.values())<1e-7 and all_visible and report["old_auto_faded_phases"]==81 and report["new_auto_faded_phases"]==0 and report["new_temporary_faded_meshes_max"]==0 and report["manual_opt_in_all_phases"] and report["new_local_clipped_meshes_max"]==0 and report["new_camera_facing_exposures_max"]==0
if __name__=="__main__":main()
