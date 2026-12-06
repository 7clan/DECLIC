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
    assert "title" in new["$defs"]["Chapter"]["properties"]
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


def test_bounded_evidence_never_truncates_json_or_paths():
    from app.pdf_geometry_evidence import bounded_evidence
    p={"page":1,"vector_path_count":3,"paths":[{"id":"a","commands":[["l",[0,0],[1,1]]]*100},{"id":"b","commands":[["l",[0,0],[1,1]]]}]}
    out=bounded_evidence([p],budget=300)
    assert out[0]["paths_returned"]==1 and out[0]["paths"][0]["id"]=="b"
    assert out[0]["omitted_path_count"]==2


def test_evidence_budget_distributes_across_pages_and_preserves_raster_alternative():
    from app.pdf_geometry_evidence import bounded_evidence
    def p(i,k):return {"id":str(i),"source_kind":k,"commands":[["l",[0,0],[2,3]]]}
    items=[{"page":1,"vector_path_count":8,"raster_path_count":2,"paths":[p(i,"vector") for i in range(8)]+[p(8,"raster_line_candidate"),p(9,"raster_contour_candidate")]},{"page":2,"vector_path_count":1,"paths":[p(0,"vector")]}]
    result=bounded_evidence(items,budget=600)
    assert len(result)==2 and result[1]["paths"]
    assert any(x["source_kind"].startswith("raster_") for x in result[0]["paths"])
    assert sum(r["paths_returned"]+r["omitted_path_count"] for r in result)==11
