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
