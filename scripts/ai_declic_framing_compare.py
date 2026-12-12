"""Exact-candidate camera comparison; not scientific or educational acceptance."""
import json,sys,statistics,zipfile
from pathlib import Path
from scripts.ai_declic_archive import member

def compare(old,new):
    assert old["source_sha256"]==new["source_sha256"]
    assert old["library_replay_sha256"]==new["library_replay_sha256"]
    a=old["scene_phase_samples"];b=new["scene_phase_samples"]
    assert len(a)==len(b)==81
    for x,y in zip(a,b):
        assert abs(x["progress"]-y["progress"])<1e-8
        assert x["visual"]["physical_bounds"]==y["visual"]["physical_bounds"]
    distances_before=[x["visual"]["camera_distance"] for x in a]
    distances_after=[x["visual"]["camera_distance"] for x in b]
    labels_before=[x["visual"]["visible_labels"] for x in a]
    labels_after=[x["visual"]["visible_labels"] for x in b]
    before=statistics.mean(distances_before);after=statistics.mean(distances_after)
    assert before>0 and after>0
    return {"status":"improved" if after<before and min(labels_after)>=min(labels_before) and sum(labels_after)>=sum(labels_before) else "rejected",
            "same_candidate":True,"phases":81,"mean_camera_distance_before":before,"mean_camera_distance_after":after,
            "camera_distance_reduction_fraction":1-after/before,"minimum_labels_before":min(labels_before),"minimum_labels_after":min(labels_after),
            "mean_labels_before":statistics.mean(labels_before),"mean_labels_after":statistics.mean(labels_after),
            "scope":"Camera distance and visible-label counts only; inspect rendered frames for actual legibility and clipping."}

if __name__=="__main__":
    with zipfile.ZipFile(sys.argv[1]) as z:old=json.loads(member(z,"revised-studio-proof/results.json"))
    path=Path(sys.argv[2]);result=compare(old,json.loads(path.read_text()))
    (path.parent/"framing-comparison.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
    if result["status"]!="improved":raise SystemExit(1)
