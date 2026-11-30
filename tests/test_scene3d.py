import json
import pytest
from app.scene3d import geometry,normalize,TOOLS

@pytest.mark.parametrize("obj",[
 {"kind":"box","size":[2,3,4]},
 {"kind":"ellipsoid","size":[1,2,3]},
 {"kind":"tube","points":[[0,0,0],[1,1,2],[2,1,0]],"radius":.2},
 {"kind":"extrude","profile":[[0,0],[2,0],[1,1]],"depth":2},
 {"kind":"lathe","profile":[[1,0],[2,1],[1,2]]},
 {"kind":"mesh","vertices":[[0,0,0],[1,0,0],[0,1,0]],"faces":[[0,1,2]]},
 {"kind":"arrow","from":[0,0,0],"to":[0,1,0]},
 {"kind":"points","points":[[0,0,0],[1,2,3]]},
])
def test_reusable_spatial_tools(obj):
    clean=geometry({**obj,"animation":{"to_position":[1,2,3],"end":.8},"onclick":"unsafe"})
    assert clean["kind"] in TOOLS and clean["animation"]["to_position"]==[1,2,3]
    assert "onclick" not in clean

def test_invalid_object_does_not_reject_lesson():
    raw={"steps":[{"title":"Model","narration":"Observe the volume.","objects3d":[{"kind":"sphere","radius":2},{"kind":"script","code":"alert(1)"}]}]}
    steps,notes,visual=normalize(json.dumps(raw))
    assert visual=="generated3d" and len(steps[0]["objects3d"])==1 and notes

def test_text_preserved_without_renderable_geometry():
    steps,notes,visual=normalize(json.dumps({"steps":[{"narration":"Explain the concept","objects3d":[{"kind":"mesh","vertices":[],"faces":[]}]}]}))
    assert visual=="text" and steps[0]["narration"]=="Explain the concept"

@pytest.mark.parametrize("obj",[
 {"kind":"capsule","radius":.5,"height":2},
 {"kind":"helix","radius":2,"height":4,"turns":3,"tube_radius":.1},
 {"kind":"arc","radius":2,"start_angle":0,"end_angle":90,"tube_radius":.1}
])
def test_procedural_geometry_tools(obj):
    assert geometry(obj)["kind"]==obj["kind"]


@pytest.mark.parametrize("presentation",["2d","3d","auto","custom3d"])
def test_studio_request_accepts_each_supported_presentation(presentation):
    from app.main import StudioRequest
    assert StudioRequest(question="Explain a concept",presentation=presentation).presentation==presentation

def test_studio_request_default_preserves_existing_2d_client():
    from app.main import StudioRequest
    assert StudioRequest(question="Explain a concept").presentation=="2d"
