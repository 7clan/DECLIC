import json,copy
from app.library_frozen_integration import integrate,decode,PREFIX

def lesson(mode="normalized_domain"):
    data={"parts":[{"id":"body","module_code":"group.add(new THREE.Mesh());","rotation":[0,0,0]}],"motion_code":"","behavior":{"clock_mode":mode,"state_variables":[{"id":"coordinate","domain":[-2,3],"unit":"m"}],"constraints":[{"id":"move","type":"custom_expression"}],"events":[]}}
    return {"world_code":PREFIX+json.dumps(data)+");","steps":[{"title":"Original","narration":"Original lesson."}]}

def test_affine_binding_preserves_exact_geometry_and_behavior():
    original=lesson();before=copy.deepcopy(original)
    new,audit=integrate(original)
    assert original==before and audit["status"]=="bound"
    payload=decode(new["world_code"])
    samples=payload["behavior"].pop("library_state_tracks")["coordinate"]
    assert samples[0]==-2 and samples[-1]==3 and len(samples)==81
    assert payload==decode(original["world_code"]) and new["steps"]==original["steps"]

def test_unsupported_clock_not_silently_replaced():
    original=lesson("physical_time")
    new,audit=integrate(original)
    assert new==original and audit["status"]=="unsupported_clock_mode"
