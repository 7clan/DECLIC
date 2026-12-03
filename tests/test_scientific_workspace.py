import math
from app.scientific_workspace import execute,bind
def test_expression_and_missing():
    w=execute({"parameters":[{"id":"r","value":2,"unit":"m","provenance":"illustrative"}],"operations":[{"id":"angle","kind":"expression","expression":"2*pi*p"},{"id":"x","kind":"expression","expression":"r*cos(angle)"},{"id":"bad","kind":"expression","expression":"missing+1"}]})
    assert abs(w["tracks"]["x"][40]+2)<1e-9
    assert w["receipts"][-1]["status"]=="unresolved"
    assert "science=" in bind("return p=>{};",w)
def test_ode():
    w=execute({"operations":[{"id":"decay","kind":"ode","state":"y","rhs":"-y","initial":1,"duration_seconds":2}]})
    assert abs(w["tracks"]["decay"][-1]-math.exp(-2))<1e-6
def test_unsafe():
    w=execute({"operations":[{"id":"bad","kind":"expression","expression":"__import__('os')"}]})
    assert not w["tracks"]
def test_fk():
    w=execute({"operations":[{"id":"q","kind":"expression","expression":"pi*p"},{"id":"tip","kind":"serial_fk","links":[{"offset":[0,0,0],"axis":[0,0,1],"angle_track":"q"}],"tip_offset":[1,0,0]}]})
    assert abs(w["tracks"]["tip_x"][-1]+1)<1e-8

def test_tolerant_workspace_parse():
    from app.scientific_workspace import parse
    p=parse('Here is the plan: {"parameters":[],"operations":[{"id":"x","kind":"expression","expression":"p"}]}')
    assert p["_parse_receipt"]["extraction"]=="embedded_json"
    assert execute(p)["tracks"]["x"][-1]==1
def test_parse_diagnostic():
    from app.scientific_workspace import parse
    import pytest
    with pytest.raises(ValueError,match="Workspace JSON extraction failed"):parse('{"operations":')
def test_one_use_ticket():
    from app.custom_scene3d import issue_repair_ticket,consume_repair_ticket
    ticket=issue_repair_ticket("a",{"scientific_workspace":{"tracks":{"x":[1,2]}}},"cloud")
    assert consume_repair_ticket(ticket,"b") is None
    assert consume_repair_ticket(ticket,"a")["lesson"]["scientific_workspace"]["tracks"]["x"]==[1,2]
    assert consume_repair_ticket(ticket,"a") is None

def test_checkpoint_roundtrip_and_parent(tmp_path):
    from app.scientific_workspace import Checkpoints
    cp=Checkpoints(tmp_path,"a"*64)
    a=cp.write("extraction","complete",{"sources":[1]})
    cp.write("workspace","complete",{"tracks":{"x":[1,2]}},parent=a["payload_sha256"])
    assert cp.read("workspace",parent=a["payload_sha256"])["payload"]["tracks"]["x"]==[1,2]
    assert cp.read("workspace",parent="wrong") is None
    cp.path("workspace").write_text('{"invalid":true}')
    assert cp.read("workspace",parent=a["payload_sha256"]) is None
def test_checkpoint_partial_not_reused(tmp_path):
    from app.scientific_workspace import Checkpoints
    cp=Checkpoints(tmp_path,"b"*64)
    cp.write("workspace","partial",{"tracks":{}})
    assert cp.read("workspace") is None
    assert cp.read("workspace",statuses=("partial",)) is not None
def test_checkpoint_key_changes_on_source_or_scope():
    from app.scientific_workspace import checkpoint_key
    k=checkpoint_key(b"one",{"page":1},"model","gemini")
    assert k!=checkpoint_key(b"two",{"page":1},"model","gemini")
    assert k!=checkpoint_key(b"one",{"page":2},"model","gemini")
def test_visual_provenance_not_certification():
    from app.custom_scene3d import visual_provenance
    v=visual_provenance([{"workspace_body":"science('a',p);science('missing',p)"}],{"tracks":{"a":[1],"b":[2]}})
    assert v["referenced_track_ids"]==["a"] and v["unresolved_references"]==["missing"] and not v["scientific_certification"]

def test_run5_exact_archived_response():
    import hashlib
    from pathlib import Path
    from app.scientific_workspace import parse
    raw=(Path(__file__).parent/"fixtures/scientific_workspace/run5_raw.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest()=="6ec0ae6b5ab90707ee24fb1c2269d400b0e38506846121cd9631325cf48d2652"
    w=execute(parse(raw.decode()))
    assert set(w["tracks"])=={"crank_angle","crank_x","crank_y"}
    assert len(w["tracks"]["crank_angle"])==81
    assert abs(w["tracks"]["crank_angle"][-1]-10)<1e-9
    assert abs(w["tracks"]["crank_x"][0]-.05)<1e-9
    r={x["id"]:x for x in w["receipts"]}
    assert r["pi"]["status"]=="normalized"
    assert r["crank_angle"]["time_provenance"]=="illustrative_default_missing_duration"
    assert r["piston_fk"]["status"]=="unresolved" and "rod_angle" in r["piston_fk"]["reason"]
    assert not w["scientific_certification"]
def test_forward_dependencies_and_declared_time():
    w=execute({"duration_seconds":"2.5","parameters":[{"id":"e","value":"2.71828"},{"id":"tau","value":"6.283185"}],"operations":[{"id":"x","kind":"expression","expression":"2*q"},{"id":"q","kind":"expression","expression":"t+pi"},{"id":"bad","kind":"expression","expression":"unknown+1"}]})
    assert abs(w["tracks"]["x"][-1]-2*(2.5+math.pi))<1e-9
    assert "bad" not in w["tracks"]
def test_symbolic_fk_fixed_offsets():
    w=execute({"parameters":[{"id":"L","value":"2.0","provenance":"illustrative"}],"operations":[{"id":"tip","kind":"serial_fk","links":[{"offset":[0,"L/2",0],"axis":[0,0,"1"],"angle_track":"q"}],"tip_offset":["L",0,0]},{"id":"q","kind":"expression","expression":"pi*p"}]})
    assert abs(w["tracks"]["tip_x"][-1]+2)<1e-8
    assert abs(w["tracks"]["tip_y"][-1]-1)<1e-8
def test_symbolic_fk_rejects_moving_local_offset():
    w=execute({"operations":[{"id":"q","kind":"expression","expression":"p"},{"id":"tip","kind":"serial_fk","links":[{"offset":["q",0,0],"axis":[0,0,1],"angle_track":"q"}],"tip_offset":[1,0,0]}]})
    assert "tip_x" not in w["tracks"]
    assert "fixed local offsets" in w["receipts"][-1]["reason"]
def test_numeric_string_ode_and_sampled_dependency():
    w=execute({"operations":[{"id":"double_decay","kind":"expression","expression":"2*decay"},{"id":"decay","kind":"ode","state":"y","rhs":"-y","initial":"1","duration_seconds":"2"}]})
    assert abs(w["tracks"]["double_decay"][-1]-2*math.exp(-2))<1e-6

def test_caret_exponent():
    w=execute({"operations":[{"id":"q","kind":"expression","expression":"2*p^2"}]})
    assert abs(w["tracks"]["q"][40]-.5)<1e-9
def test_hybrid_graph_bindings():
    import json
    from app.hybrid_scene3d import normalize_hybrid
    d={"blueprint":{"systems":[{"id":"system","name":"system","function":"test","parent_system_id":None}],"components":[{"id":"part","name":"Part","function":"moves","system_id":"system","source_basis":"test"}],"missing_if_omitted_critique":["part"]},"graph":{"parts":[{"id":"part","parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"box"}]}],"steps":[{"title":"Move","narration":"A test movement"}]},"bindings":[{"component_id":"part","property":"position.x","value":{"track":"x","scale":2},"provenance":"computed_track"}]}
    w=execute({"operations":[{"id":"x","kind":"expression","expression":"p"}]})
    steps,_,_=normalize_hybrid(json.dumps(d),w)
    assert steps[0]["hybrid_provenance"]["referenced_track_ids"]==["x"]
    assert "return api.assembleGraph(" in steps[0]["code3d"]
    d["bindings"]=[]
    import pytest
    with pytest.raises(ValueError,match="No computed workspace track"):normalize_hybrid(json.dumps(d),w)
