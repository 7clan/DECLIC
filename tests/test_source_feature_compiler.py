import pytest,math
from app.source_feature_compiler import contour,compile_source_features
from app.structural_scene3d import Graph
def evidence():
    return [{"page":4,"paths":[{"id":"v1","closed":True,"commands":[["l",[0,0],[30,0]],["l",[30,0],[30,20]],["l",[30,20],[0,20]],["l",[0,20],[0,0]]]},{"id":"v2","closed":False,"commands":[["c",[0,0],[0,10],[10,10],[10,20]]]}]}]
def test_exact_contour_extrusion():
    f={"page":4,"path_id":"v1","operator":"extrude","origin":[0,0],"scale":.1,"depth":.4,"dimension_basis":"illustrative"}
    raw={"parts":[{"id":"a","parent_id":None,"local_offset":[0,0,0],"shapes":[],"source_features":[f]}],"steps":[{"title":"test","narration":"test shape"}]}
    data,receipts=compile_source_features(raw,evidence())
    assert data["parts"][0]["shapes"][0]["profile"]==[[0,0],[3,0],[3,-2],[0,-2]]
    assert Graph.model_validate(data).parts[0].shapes[0].depth==.4
    assert raw["parts"][0]["shapes"]==[] and receipts[0]["path_id"]=="v1"
def test_cubic_preserves_endpoints_and_midpoint():
    p=contour(evidence()[0]["paths"][1])
    assert p[0]==(0,0) and p[-1]==(10,20) and p[4]==(5,10)
def test_no_invented_paths_or_discontinuous_contours():
    with pytest.raises(ValueError):contour({"commands":[["l",[0,0],[1,0]],["l",[2,0],[3,0]]]})
    with pytest.raises(ValueError):compile_source_features({"parts":[{"id":"x","source_features":[{"page":4,"path_id":"absent"}]}]},evidence())
