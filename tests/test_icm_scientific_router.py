import json
from scripts.icm_scientific_router import route,MAX_CHARS
def prompt(q):
    return "Interpret the actual original PDF fake schema text: rotor blade flow strain\nSOURCE DATA "+json.dumps({"question":q,"sources":[{"excerpt":"A rigid member rotates around a hinge."}]})
def test_progressive_loading_and_determinism():
    p=prompt("rigid joint rotation")
    text,r=route(p)
    assert route(p)==(text,r)
    assert r["stage"]=="blueprint"
    assert [x["path"] for x in r["files"]][:2]==["CONTEXT.md","01-source/CONTEXT.md"]
    assert "skills/rigid.md" in [x["path"] for x in r["files"]]
    assert "skills/transport.md" not in [x["path"] for x in r["files"]]
    assert len(text)<=MAX_CHARS
def test_motion_literal_separator():
    p="Animate the already constructed, locked scene\\nLOCKED BLUEPRINT "+json.dumps({"components":[{"name":"hinge","function":"joint"}]})+"\\nSOURCE DATA "+json.dumps({"question":"rigid body"})
    _,r=route(p)
    assert r["stage"]=="motion" and r["source_context_found"]
    assert "skills/rigid.md" in [x["path"] for x in r["files"]]
def test_unrelated_and_recovery():
    assert route("Write narration")[0]==""
    p=prompt("joint")
    assert route(p)==route(p+"\nPREVIOUS RESPONSE: transport flow valve")

def test_geometry_retains_profile_when_transport_and_rotation_dominate():
    p="Construct a detailed, recognizable original model\nBLUEPRINT "+json.dumps({"components":[{"name":"curved profile","function":"flow fluid inlet outlet valve rotation rotating axis blade impeller","silhouette_profile":"curved hollow profile"}]})+"\nSOURCE DATA "+json.dumps({"question":"flow fluid transport inlet outlet valve rotation rotating axis blade impeller curved"})
    _,r=route(p)
    assert "skills/profile.md" in [x["path"] for x in r["files"]]
    assert r["context_chars"]<=MAX_CHARS
