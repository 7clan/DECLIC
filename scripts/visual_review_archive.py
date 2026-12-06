import json,zipfile,sys
from pathlib import Path
from app.structural_scene3d import Blueprint,Graph
from app.geometry_visual_review import geometry_review,recorded_motion_review
out=Path("visual-review-proof");out.mkdir(exist_ok=True)
cases={"historical_arm":15821305768,"historical_heart":15884247475,"historical_pump":15988227963,"historical_nephron":15988019900,"current_arm":16002938609,"current_heart":16002489771,"current_pump":16002892597,"current_nephron":16002174981}
report={}
for label,aid in cases.items():
    with zipfile.ZipFile(Path(sys.argv[1])/(str(aid)+".zip")) as z:
        d=json.loads(z.read(next(n for n in z.namelist() if n.endswith("results.json"))))
    lib=d["scientific_library"];samples=d["scene_phase_samples"]
    review=geometry_review(Blueprint.model_validate(lib["blueprint"]),Graph.model_validate(lib["graph"]),samples[0]["graph"]["rest_frames"])
    report[label]={"artifact":aid,"geometry":review,"motion":recorded_motion_review(samples),"source_images":lib["source_images"]}
assert sum(x["code"]=="unit_box_with_custom_geometry" for x in report["current_heart"]["geometry"]["findings"])==8
assert any(x["code"]=="coincident_volume_review" for x in report["current_heart"]["geometry"]["findings"])
assert report["current_pump"]["motion"]["status"]=="no_probe_pixel_change"
assert any(x["code"]=="primitive_profile_review" for x in report["current_nephron"]["geometry"]["findings"])
assert report["historical_pump"]["motion"]["status"]=="pixel_change_observed"
(out/"archive-visual-review.json").write_text(json.dumps(report,indent=2))
print(json.dumps({k:{"findings":len(v["geometry"]["findings"]),"motion":v["motion"]["status"]} for k,v in report.items()},indent=2))
