import json,pytest
from app.geometry_contract import normalize_raw_geometry
from app.structural_scene3d import Graph,SceneShape
from app.blueprint_recovery import recover_blueprint
from pydantic import TypeAdapter
def test_raw_dimensions_preserve_explicit_source_data():
    raw={"parts":[{"id":"member","shapes":[{"kind":"cylinder","size":[.2,5,.2]}]},{"id":"keep","shapes":[{"kind":"cylinder","radius":.7,"height":2}]}]}
    new,notes=normalize_raw_geometry(raw)
    assert new["parts"][0]["shapes"][0]["radius"]==.1 and new["parts"][0]["shapes"][0]["height"]==5
    assert len(notes)==1 and new["parts"][1]==raw["parts"][1]
    assert "radius" not in raw["parts"][0]["shapes"][0]
    assert normalize_raw_geometry(new)[1]==[]
@pytest.mark.parametrize("shape",[{"kind":"cylinder","size":[.2,5,.4]},{"kind":"cylinder","size":[.2,5,.2],"radius":.3},{"kind":"hollowCylinder","size":[.2,5,.2]},{"kind":"box"}])
def test_missing_or_ambiguous_dimensions_rejected(shape):
    with pytest.raises(ValueError):normalize_raw_geometry({"parts":[{"id":"p","shapes":[shape]}]})
def test_repair_preserves_every_valid_directed_link():
    raw={"systems":[{"id":"s","name":"S","function":"assembly","parent_system_id":None}],"components":[{"id":i,"name":i,"function":"part","system_id":"s","source_basis":"source","connects_to":links} for i,links in [("a",["b","missing"]),("b",["a","c"]),("c",["a"])]],"missing_if_omitted_critique":["all parts"]}
    p,notes=recover_blueprint(json.dumps(raw),preserve_unresolved=True)
    assert [c.connects_to for c in p.components]==[["b"],["a","c"],["a"]]
    assert len(notes)==1 and "missing" in notes[0]
    with pytest.raises(ValueError):recover_blueprint(json.dumps(raw))
def test_all_rich_shapes_validate_and_legacy_serialization_unchanged():
    a=TypeAdapter(SceneShape)
    from app.structural_scene3d import Shape
    assert a.validate_python({"kind":"box","size":[1,2,3]}).model_dump()==Shape(kind="box",size=(1,2,3)).model_dump()
    shapes=[{"kind":"ellipsoid","radii":[1,2,3]},{"kind":"taperedCylinder","top_radius":.4,"bottom_radius":.8,"height":2},{"kind":"capsule","radius":.5,"length":2},{"kind":"revolvedProfile","profile":[[0,-1],[1,-1],[.7,1],[0,1]]},{"kind":"extrudedProfile","profile":[[0,0],[2,0],[2,2],[0,2]],"depth":.3,"holes":[[[.5,.5],[.5,1],[1,1],[1,.5]]]},{"kind":"variableSweep","points":[[0,0,0],[0,1,0],[1,2,0]],"radii":[[1,.5],[.5,.4],[.2,.2]],"caps":"both"},{"kind":"indexedSurface","vertices":[[0,0,0],[1,0,0],[0,1,0]],"triangles":[[0,1,2]]}]
    for shape in shapes:assert a.validate_python(shape).kind==shape["kind"]
    with pytest.raises(ValueError):a.validate_python({"kind":"variableSweep","points":[[0,0,0],[1,1,1]],"radii":[[1,1]]})
