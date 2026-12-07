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

def test_repeat_features_and_preserve_hole_volume():
    # Four off-axis cutters generated from one feature, not four AI-authored meshes.
    d={"features":[{"id":"block","op":"box","size":[8,8,2]},{"id":"cutter","op":"cylinder","radius":.4,"height":3},{"id":"offset","op":"translate","input":"cutter","offset":[2,0,0]},{"id":"pattern","op":"circular_pattern","input":"offset","center":[0,0,0],"axis":"z","count":4,"sweep_degrees":360},{"id":"solid","op":"subtract","inputs":["block","pattern"]}],"roots":["solid"]}
    result=compile_tree(d)
    m=result["roots"]["solid"]
    assert m["closed_edge_incidence"] and abs(m["volume"]-(128-4*2*math.pi*.4**2))<.03
    assert len(m["triangles"])>100
    d["features"][3]["count"]=33
    with pytest.raises(ValueError):compile_tree(d)
def test_rotated_feature_and_linear_repeat():
    d={"features":[{"id":"box","op":"box","size":[2,1,1]},{"id":"rot","op":"rotate","input":"box","degrees_xyz":[0,0,90]},{"id":"pattern","op":"linear_pattern","input":"rot","step":[3,0,0],"count":3}],"roots":["pattern"]}
    m=compile_tree(d)["roots"]["pattern"]
    assert m["volume"]==pytest.approx(6)
    assert m["bounds"]==pytest.approx([-.5,-1,-.5,6.5,1,.5])


def test_nonintersecting_cutter_is_not_claimed_as_real_hole():
    d=fixture()
    d["features"].insert(2,{"id":"outside","op":"translate","input":"tool","offset":[10,0,0]})
    d["features"][-1]["inputs"]=["block","outside"]
    result=compile_tree(d)
    row=next(x for x in result["receipts"] if x["id"]=="bore")
    assert row["boolean_effect"]["status"]=="no_measurable_volume_change"
    assert result["roots"]["bore"]["volume"]==pytest.approx(32)
    actual=next(x for x in compile_tree(fixture())["receipts"] if x["id"]=="bore")
    assert actual["boolean_effect"]["signed_volume_change"]<0


def test_cad_tree_exports_existing_worker_mesh_calls():
    from app.cad_feature_tree import compile_cad_parts
    import json
    raw={"parts":[{"id":"p","parent_id":None,"local_offset":[0,0,0],"cad_tree":{"features":[{"id":"b","op":"box","size":[2,3,4]}],"roots":["b"],"color":"#123456"}}]}
    d,receipts=compile_cad_parts(raw)
    code=d["parts"][0]["module_code"]
    assert code.startswith("api.indexedMesh(") and code.endswith(");")
    vertices,faces,color=json.loads("["+code[len("api.indexedMesh("):-2]+"]")
    assert color=="#123456" and len(faces)==12
    assert max(v[1] for v in vertices)==2
    assert "cad_tree" in raw["parts"][0] and "cad_tree" not in d["parts"][0]
    assert receipts[0]["feature_receipts"][0]["volume"]==pytest.approx(24)
    raw["parts"][0]["shapes"]=[{"kind":"box"}]
    with pytest.raises(ValueError):compile_cad_parts(raw)

def test_surface_topology_distinguishes_through_hole_and_disconnected_shells():
    r=compile_tree(fixture())["roots"]["bore"]["topology"]
    assert r["surface_component_count"]==1
    assert r["components"][0]["genus_if_closed_orientable_manifold"]==1
    d={"features":[{"id":"a","op":"box","size":[1,1,1]},{"id":"b","op":"translate","input":"a","offset":[3,0,0]},{"id":"c","op":"union","inputs":["a","b"]}],"roots":["c"]}
    r=compile_tree(d)["roots"]["c"]["topology"]
    assert r["surface_component_count"]==2
    assert all(c["euler_characteristic"]==2 for c in r["components"])


def test_curved_solids_preserve_declared_radii_and_taper():
    d={"features":[{"id":"e","op":"ellipsoid","radii":[1,2,3],"segments":32},{"id":"f","op":"frustum","radius_bottom":2,"radius_top":1,"height":3,"segments":48}],"roots":["e","f"]}
    r=compile_tree(d)["roots"]
    assert r["e"]["bounds"]==pytest.approx([-1,-2,-3,1,2,3],abs=1e-6)
    assert r["e"]["volume"]==pytest.approx(8*math.pi,rel=.04)
    assert r["f"]["volume"]==pytest.approx(7*math.pi,rel=.01)
    assert all(v["topology"]["surface_component_count"]==1 for v in r.values())

def test_mesh_orientation_detects_single_reversed_face():
    from app.cad_feature_tree import mesh_orientation_receipt
    m=compile_tree(fixture())["roots"]["bore"]
    assert m["orientation"]["status"]=="consistent_positive_winding"
    f=[list(t) for t in m["triangles"]];f[0].reverse()
    assert mesh_orientation_receipt(m["vertices"],f,m["volume"])["inconsistent_directed_edges"]==3


def test_explicit_cad_scaling_composes_with_boolean_features():
    d={"features":[{"id":"unit","op":"box","size":[1,1,1]},{"id":"scaled","op":"scale","input":"unit","factors":[2,3,4]}],"roots":["scaled"]}
    m=compile_tree(d)["roots"]["scaled"]
    assert m["volume"]==pytest.approx(24)
    assert m["bounds"]==pytest.approx([-1,-1.5,-2,1,1.5,2])
    assert m["orientation"]["status"]=="consistent_positive_winding"
    d["features"][1]["factors"]=[2,0,4]
    with pytest.raises(ValueError):compile_tree(d)


def test_mirror_about_positioned_plane_preserves_volume_and_winding():
    d={"features":[{"id":"box","op":"box","size":[2,3,4]},{"id":"offset","op":"translate","input":"box","offset":[4,0,0]},{"id":"mirror","op":"mirror","input":"offset","normal":[2,0,0],"point":[1,0,0]}],"roots":["mirror"]}
    m=compile_tree(d)["roots"]["mirror"]
    assert m["volume"]==pytest.approx(24)
    assert m["bounds"]==pytest.approx([-3,-1.5,-2,-1,1.5,2])
    assert m["orientation"]["status"]=="consistent_positive_winding"
    d["features"][-1]["normal"]=[0,0,0]
    with pytest.raises(ValueError,match="nonzero"):compile_tree(d)


def test_concave_profile_extrusion_preserves_area_and_height():
    profile=[[0,0],[2,0],[2,1],[1,1],[1,2],[0,2]]
    d={"features":[{"id":"p","op":"extrude_profile","profile":profile,"height":3}],"roots":["p"]}
    m=compile_tree(d)["roots"]["p"]
    assert m["volume"]==pytest.approx(9)
    assert m["bounds"]==pytest.approx([0,0,-1.5,2,2,1.5])
    assert m["orientation"]["status"]=="consistent_positive_winding"
    d["features"][0]["profile"]=[[0,0],[2,2],[0,2],[2,0]]
    with pytest.raises(ValueError):compile_tree(d)


def test_tapered_profile_constructs_closed_positive_solid():
    d={"features":[{"id":"p","op":"twisted_profile","profile":[[-1,-1],[1,-1],[1,1],[-1,1]],"height":3,"twist_degrees":0,"divisions":4,"scale_top":[.5,.5]}],"roots":["p"]}
    m=compile_tree(d)["roots"]["p"]
    assert m["volume"]==pytest.approx(7,rel=1e-5)
    assert m["orientation"]["status"]=="consistent_positive_winding"
    d["features"][0]["twist_degrees"]=90
    assert compile_tree(d)["roots"]["p"]["volume"]>0


def test_closed_radial_section_builds_full_and_partial_annular_solid():
    d={"features":[{"id":"ring","op":"revolve_profile","profile":[[1,-1],[2,-1],[2,1],[1,1]],"segments":48,"degrees":360}],"roots":["ring"]}
    m=compile_tree(d)["roots"]["ring"]
    assert m["volume"]==pytest.approx(6*math.pi,rel=.01)
    assert m["topology"]["components"][0]["genus_if_closed_orientable_manifold"]==1
    d["features"][0]["degrees"]=180
    m=compile_tree(d)["roots"]["ring"];assert m["volume"]==pytest.approx(3*math.pi,rel=.02)
    assert m["topology"]["components"][0]["genus_if_closed_orientable_manifold"]==0


def test_resolved_cylinder_preserves_explicit_bounds_and_budget():
    a=compile_tree({"features":[{"id":"a","op":"cylinder_resolved","radius":1,"height":2,"segments":12}],"roots":["a"]})["roots"]["a"]
    assert a["bounds"]==pytest.approx([-1,-1,-1,1,1,1]) and len(a["triangles"])<100
    assert a["volume"]==pytest.approx(6,rel=.01)


def test_loft_sections_constructs_varying_cross_sections():
    p=[[-1,-1],[1,-1],[1,1],[-1,1]]
    raw={"features":[{"id":"loft","op":"loft_sections","sections":[{"z":0,"profile":p},{"z":3,"profile":[[x*.5,y*.5] for x,y in p]}]}],"roots":["loft"]}
    r=compile_tree(raw)["roots"]["loft"];assert r["volume"]==pytest.approx(7);assert r["orientation"]["status"]=="consistent_positive_winding"


def test_elliptic_loft_export_preserves_detail_without_triangle_serialization():
    from app.cad_feature_tree import compile_cad_parts,elliptic_loft_arrays
    t={"features":[{"id":"body","op":"elliptic_loft","sections":[[-1,0,0,.3,.4],[0,.2,-.1,1,.8],[1,.3,0,.4,.3]],"segments":64,"subdivisions":8}],"roots":["body"]}
    m=compile_tree(t)["roots"]["body"]
    assert len(m["triangles"])>2000 and m["orientation"]["status"]=="consistent_positive_winding"
    p,r=compile_cad_parts({"parts":[{"id":"body","cad_tree":t}]})
    assert p["parts"][0]["module_code"].startswith("api.ellipticLoft(") and len(p["parts"][0]["module_code"])<250
    assert r[0]["root_mesh_receipts"][0]["root"]=="body"


def test_smooth_elliptic_loft_preserves_all_explicit_sections_and_positive_volume():
    from app.cad_feature_tree import elliptic_loft_arrays
    s=[[-1,0,0,.35,.45],[-.4,-.15,.1,.9,.6],[.3,.1,.2,1,.7],[1,.4,-.1,.35,.3]]
    a,af=elliptic_loft_arrays(s,64,6);b,bf=elliptic_loft_arrays(s,64,6,True)
    assert af==bf and a!=b
    for i in range(len(s)):
        j=i*6*64
        assert all(x==pytest.approx(y) for x,y in zip(a[j:j+64],b[j:j+64]))
    t={"features":[{"id":"body","op":"elliptic_loft_smooth","sections":s,"segments":64,"subdivisions":6}],"roots":["body"]}
    assert compile_tree(t)["roots"]["body"]["orientation"]["status"]=="consistent_positive_winding"
