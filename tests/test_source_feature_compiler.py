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


def test_source_hole_is_explicit_and_not_inferred_from_nested_strokes():
    e=evidence()
    def ring(i,pts):return {"id":i,"closed":True,"commands":[["l",a,b] for a,b in zip(pts,pts[1:]+pts[:1])]}
    e[0]["paths"].append(ring("hole",[[5,5],[10,5],[10,10],[5,10]]))
    f={"page":4,"path_id":"v1","operator":"extrude","origin":[0,0],"scale":.1,"depth":.4,"dimension_basis":"illustrative","hole_path_ids":["hole"]}
    raw={"parts":[{"id":"a","parent_id":None,"local_offset":[0,0,0],"shapes":[],"source_features":[f]}],"steps":[{"title":"test","narration":"test shape"}]}
    data,r=compile_source_features(raw,e)
    assert len(Graph.model_validate(data).parts[0].shapes[0].holes)==1
    assert r[0]["hole_path_ids"]==["hole"]
    e[0]["paths"][-1]=ring("hole",[[29,5],[35,5],[35,10],[29,10]])
    with pytest.raises(ValueError,match="strictly inside"):compile_source_features(raw,e)

def test_path_identity_and_physical_dimension_receipts():
    e=evidence();f={"page":4,"path_id":"v1","operator":"extrude","origin":[0,0],"scale":.1,"depth":.4,"dimension_basis":"source_dimension"}
    raw={"parts":[{"id":"a","source_features":[f]}]}
    assert compile_source_features(raw,e)[1][0]["physical_dimension_verification"]=="unverified_planner_claim"
    f["depth"]=-1
    with pytest.raises(ValueError,match="positive depth"):compile_source_features(raw,e)
    f["depth"]=.4;e[0]["paths"].append(e[0]["paths"][0])
    with pytest.raises(ValueError,match="Ambiguous"):compile_source_features(raw,e)


def test_calibrated_multiview_recovers_depth_and_reports_conflict():
    from app.source_feature_compiler import reconstruct_affine_landmarks
    views=[{"id":"front","projection":[[1,0,0],[0,1,0]],"offset":[10,20]},{"id":"side","projection":[[0,0,1],[0,1,0]],"offset":[30,40]}]
    obs=[{"landmark":"a","view":"front","point":[12,23]},{"landmark":"a","view":"side","point":[34,43]}]
    assert reconstruct_affine_landmarks(views,obs)["landmarks"][0]["point"]==pytest.approx([2,3,4])
    assert reconstruct_affine_landmarks(views,obs[:1])["landmarks"][0]["status"]=="unresolved_depth"
    obs[1]["point"][1]=45
    assert reconstruct_affine_landmarks(views,obs)["landmarks"][0]["point"] is None

def test_third_view_is_not_confused_with_fitting_evidence():
    from app.source_feature_compiler import reconstruct_affine_landmarks,audit_heldout_reprojection
    views=[{"id":"a","projection":[[1,0,0],[0,1,0]],"offset":[0,0]},{"id":"b","projection":[[0,0,1],[0,1,0]],"offset":[0,0]},{"id":"c","projection":[[1,0,0],[0,0,1]],"offset":[0,0]}]
    obs=[{"landmark":"p","view":"a","point":[2,3]},{"landmark":"p","view":"b","point":[4,3]}]
    r=reconstruct_affine_landmarks(views[:2],obs)
    proof=audit_heldout_reprojection(r,views,obs[:1]+[{"landmark":"p","view":"c","point":[2,4]}])
    assert [x["status"] for x in proof["rows"]]==["not_independent_fit_view","matches_heldout_projection"]
    assert audit_heldout_reprojection(r,views,[{"landmark":"p","view":"c","point":[3,4]}])["rows"][0]["status"]=="heldout_projection_mismatch"


def test_source_ring_rejects_adjacent_edge_retracing():
    import pytest
    from app.source_feature_compiler import validate_polygon_rings
    with pytest.raises(ValueError,match="Overlapping adjacent"):
        validate_polygon_rings([(0,0),(3,0),(1,0),(1,2),(0,2)],[])
    validate_polygon_rings([(0,0),(1,0),(3,0),(3,2),(0,2)],[])


def test_affine_view_calibration_recovers_explicit_projection_and_refuses_coplanar_depth():
    from app.source_feature_compiler import calibrate_affine_view
    points=[[0,0,0],[1,0,0],[0,1,0],[0,0,1],[1,1,1]]
    refs=[{"id":str(i),"world":p,"point":[2*p[0]+p[2]+10,3*p[1]-p[2]+20]} for i,p in enumerate(points)]
    r=calibrate_affine_view("v",refs)
    assert r["status"]=="calibrated_from_explicit_references"
    assert r["view"]["projection"][0]==pytest.approx([2,0,1])
    refs[-1]["point"][0]+=1
    assert calibrate_affine_view("v",refs)["view"] is None
    for ref in refs:ref["world"][2]=0
    assert calibrate_affine_view("v",refs)["status"]=="underdetermined_calibration"


def test_metric_scale_uses_explicit_dimensions_and_exposes_conflict():
    from app.source_feature_compiler import calibrate_metric_scale
    refs=[{"id":"a","a":[0,0],"b":[50,0],"distance_m":.1,"evidence":"Explicit reference A"},{"id":"b","a":[0,0],"b":[0,25],"distance_m":.05,"evidence":"Explicit reference B"}]
    assert calibrate_metric_scale(refs)["metres_per_page_point"]==pytest.approx(.002)
    refs[1]["distance_m"]=.08
    assert calibrate_metric_scale(refs)["metres_per_page_point"] is None


def test_contour_simplification_keeps_turns_and_reports_budget():
    from app.source_feature_compiler import simplify_sampled_contour
    p=[(i/100,0) for i in range(101)]+[(1,i/100) for i in range(1,101)]
    r=simplify_sampled_contour(p,.001)
    assert r["points"]==[(0,0),(1,0),(1,1)] and r["max_sample_deviation"]<.001
    assert simplify_sampled_contour(p,.001,2)["points"] is None


def test_explicit_approximation_connects_to_contour_compiler():
    p={"commands":[["l",[i,0],[i+1,0]] for i in range(80)]}
    with pytest.raises(ValueError):contour(p)
    assert contour(p,approximation_tolerance=.01)==[(0,0),(80,0)]


def test_pdf_rectangle_and_quadrilateral_are_closed_contours():
    from app.source_feature_compiler import contour
    assert contour({"commands":[["re",[0,0,2,1],1]]})==[(0,0),(2,0),(2,1),(0,1),(0,0)]
    assert contour({"commands":[["qu",[[0,0],[2,0],[.2,1],[1.8,1]]]]})==[(0,0),(2,0),(1.8,1),(.2,1),(0,0)]


def test_projected_extent_matches_explicit_calibration_and_detects_wrong_scale():
    from app.source_feature_compiler import audit_projected_landmark_extent
    v=[[0,0,0],[2,0,1],[2,3,1],[0,3,0]];view={"projection":[[2,0,0],[0,3,0]],"offset":[10,20]}
    assert audit_projected_landmark_extent(v,view,[10,20,14,29],1e-6)["status"]=="bounds_match"
    assert audit_projected_landmark_extent(v,view,[10,20,12,29],1e-6)["max_bound_error"]==2
