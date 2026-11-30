import json
from app.custom_scene3d import normalize_code

def test_code_is_preserved_as_inert_data():
    code="for(let i=0;i<6;i++){scene.add(new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshBasicMaterial()));}"
    steps,notes,visual=normalize_code(json.dumps({"steps":[{"title":"Procedural","narration":"Observe the arrangement.","code":code}]}))
    assert visual=="custom3d" and steps[0]["code3d"]==code and not notes

def test_invalid_code_keeps_narration():
    steps,notes,visual=normalize_code(json.dumps({"steps":[{"narration":"Explanation remains available.","code":"x"*24001}]}))
    assert visual=="text" and notes and "code3d" not in steps[0]
