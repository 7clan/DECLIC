import pytest,math
from app.cad_feature_tree import compile_tree
def fixture():
    return {"features":[{"id":"block","op":"box","size":[4,4,2]},{"id":"tool","op":"cylinder","radius":.7,"height":3},{"id":"bore","op":"subtract","inputs":["block","tool"]}],"roots":["bore"]}
def test_actual_boolean_hole():
    r=compile_tree(fixture());m=r["roots"]["bore"]
    assert m["closed_edge_incidence"] and len(m["triangles"])>12
    assert abs(m["volume"]-(32-2*math.pi*.7**2))<.02
    assert m["bounds"]==[-2,-2,-1,2,2,1]
def test_union_intersection():
    d={"features":[{"id":"a","op":"box","size":[2,2,2]},{"id":"b","op":"translate","input":"a","offset":[1,0,0]},{"id":"u","op":"union","inputs":["a","b"]},{"id":"i","op":"intersect","inputs":["a","b"]}],"roots":["u","i"]}
    r=compile_tree(d)["roots"];assert abs(r["u"]["volume"]-12)<1e-9 and abs(r["i"]["volume"]-4)<1e-9
def test_cycle_unknown_and_unconsumed():
    for rows in ([{"id":"x","op":"translate","input":"x","offset":[0,0,0]}],[{"id":"x","op":"translate","input":"missing","offset":[0,0,0]}],[{"id":"x","op":"box","size":[1,1,1]},{"id":"unused","op":"box","size":[1,1,1]}]):
        with pytest.raises(ValueError):compile_tree({"features":rows,"roots":["x"]})
