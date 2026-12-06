import fitz,pytest
from app.pdf_geometry_evidence import page_geometry,compact_schema
from app.source_visual_patch import apply_visual_patch,measured_regressions
from test_library_structural import fixture
def test_vector_extraction_preserves_source_line_coordinates():
    doc=fitz.open();p=doc.new_page(width=300,height=400)
    p.draw_line((20,30),(200,130),color=(0,0,0))
    d=page_geometry(p)
    assert d["page"]==1 and d["paths_returned"]==1
    assert d["paths"][0]["commands"][0]==["l",[20.,30.],[200.,130.]]
    assert d["coordinate_space"]=="PDF_page_points_y_down"
def test_compact_schema_preserves_required_and_discriminators():
    from app.structural_scene3d import Graph
    old=Graph.model_json_schema();new=compact_schema(old)
    assert old["required"]==new["required"]
    assert old["$defs"]["Part"]["properties"]["shapes"]["items"]["discriminator"]==new["$defs"]["Part"]["properties"]["shapes"]["items"]["discriminator"]
    assert len(str(new))<len(str(old))
def test_visual_patch_scope_and_preservation():
    _,g,_,_=fixture()
    raw={"patches":[{"component_id":"object","source_page":1,"feature":"Source shape profile","render_defect":"Rendered missing contour","fields":{"shapes":[{"kind":"box","size":[1,2,3]}],"module_code":""}}],"limitations":[]}
    patched,r=apply_visual_patch(g,raw,{1})
    assert patched.parts[0].shapes[0].size==(1,2,3) and patched.steps==g.steps
    assert patched.parts[0].named_anchors==g.parts[0].named_anchors
    raw["patches"][0]["fields"]["parent_id"]="unknown"
    with pytest.raises(ValueError):apply_visual_patch(g,raw,{1})
def test_regression_does_not_confuse_functional_links_with_verified_contact():
    a={"interfaces":{"functional_connections":[{"component_ids":["a","b"],"status":"bounded_interface_candidate"}]}}
    b={"interfaces":{"functional_connections":[{"component_ids":["a","b"],"status":"gap_review"}]}}
    assert measured_regressions(a,b)
    assert not measured_regressions(a,a)
