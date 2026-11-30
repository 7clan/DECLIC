import json
from app.custom_scene3d import normalize_code

def test_code_is_preserved_as_inert_data():
    code="for(let i=0;i<6;i++){scene.add(new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshBasicMaterial()));}"
    steps,notes,visual=normalize_code(json.dumps({"steps":[{"title":"Procedural","narration":"Observe the arrangement.","code":code}]}))
    assert visual=="custom3d" and steps[0]["code3d"]==code and not notes

def test_invalid_code_keeps_narration():
    steps,notes,visual=normalize_code(json.dumps({"steps":[{"narration":"Explanation remains available.","code":"x"*24001}]}))
    assert visual=="text" and notes and "code3d" not in steps[0]


def test_shared_world_covers_all_chapters_without_rewriting_code():
    code="scene.add(new THREE.Group());return p=>{};"
    raw={"world_code":code,"visual_plan":["Complete system","Relative motion"],"steps":[{"narration":"Structure"},{"narration":"Motion"},{"narration":"Outcome"}]}
    steps,notes,visual=normalize_code(json.dumps(raw))
    assert visual=="custom3d" and not notes
    assert all(s["code3d"]==code and s["shared_world3d"] for s in steps)
    assert steps[0]["phase3d"]==[0,1/3]
    assert steps[1]["phase3d"]==[1/3,2/3]
    assert steps[2]["phase3d"]==[2/3,1]
    assert steps[0]["visual_plan3d"]==raw["visual_plan"]

def test_shared_world_supports_separate_detail_view_and_partial_data():
    steps,notes,visual=normalize_code(json.dumps({"world_code":"shared()","steps":[{"narration":"First"},{"narration":""},{"narration":"Detail","code":"detail()"},{"narration":"Last"}]}))
    assert len(steps)==3 and visual=="custom3d"
    assert steps[1]["code3d"]=="detail()" and "shared_world3d" not in steps[1]
    assert steps[2]["phase3d"]==[2/3,1]
