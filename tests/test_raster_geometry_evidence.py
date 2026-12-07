import cv2,numpy as np
from app.raster_geometry_evidence import raster_candidates
def test_detect_lines_and_nested_contours_without_semantic_guess():
    im=np.full((320,400,3),255,np.uint8)
    cv2.rectangle(im,(30,40),(220,250),(0,0,0),-1)
    cv2.rectangle(im,(80,90),(170,180),(255,255,255),-1)
    cv2.line(im,(270,35),(360,280),(0,0,0),4)
    d=raster_candidates(im)
    assert d["lines"] and any(c["parent_id"] is not None for c in d["contours"])
    assert any(r["length_px"]>200 for r in d["lines"])
    assert d==raster_candidates(im)
    assert all(0<=x<400 and 0<=y<320 for c in d["contours"] for x,y in c["points"])


def test_junction_candidates_distinguish_t_and_crossing():
    from app.raster_geometry_evidence import line_topology_candidates
    lines=[{"id":"a","points":[[0,5],[20,5]]},{"id":"b","points":[[10,0],[10,5]]},{"id":"c","points":[[15,0],[15,10]]},{"id":"d","points":[[20,5],[30,5]]}]
    r=line_topology_candidates(lines,tolerance_px=1)
    assert any(x["kind"]=="endpoint_near_interior" and x["line_a"]=="b" for x in r["candidates"])
    assert any(x["kind"]=="interior_crossing" and {x["line_a"],x["line_b"]}=={"a","c"} for x in r["candidates"])
    assert any(x["kind"]=="endpoint_pair" and {x["line_a"],x["line_b"]}=={"a","d"} for x in r["candidates"])
    assert all(x["physical_connection"]=="unverified" for x in r["candidates"])


def test_raster_coordinate_transform_preserves_origin_and_scale():
    from app.raster_geometry_evidence import raster_paths_in_pdf
    d={"lines":[{"id":"line0","points":[[0,0],[20,40]]}],"contours":[]}
    path=raster_paths_in_pdf(d,"r2",(100,200),2)[0]
    assert path["id"]=="r2_line0"
    assert path["commands"]==[["l",[50.,100.],[60.,120.]]]
    assert path["source_kind"]=="raster_line_candidate"


def test_evidence_budget_distributes_across_pages_and_preserves_raster_alternative():
    from app.pdf_geometry_evidence import bounded_evidence
    def p(i,k):return {"id":str(i),"source_kind":k,"commands":[["l",[0,0],[2,3]]]}
    items=[{"page":1,"vector_path_count":8,"raster_path_count":2,"paths":[p(i,"vector") for i in range(8)]+[p(8,"raster_line_candidate"),p(9,"raster_contour_candidate")]},{"page":2,"vector_path_count":1,"paths":[p(0,"vector")]}]
    result=bounded_evidence(items,budget=600)
    assert len(result)==2 and result[1]["paths"]
    assert any(x["source_kind"].startswith("raster_") for x in result[0]["paths"])
    assert sum(r["paths_returned"]+r["omitted_path_count"] for r in result)==11


def test_spatial_label_selection_keeps_late_annotation_near_diagram():
    import fitz
    from app.pdf_geometry_evidence import page_geometry
    d=fitz.open();p=d.new_page(width=600,height=800)
    for i in range(60):p.insert_text((20,20+i*8),"Prose "+str(i),fontsize=5)
    p.draw_rect(fitz.Rect(400,650,500,730));p.insert_text((405,680),"Diagram annotation",fontsize=8)
    r=page_geometry(p);assert r["total_text_span_candidates"]>48
    assert any(t["text"]=="Diagram annotation" for t in r["text_span_candidates"])
    assert r["text_spans_omitted_before_packing"]>0
    d.close()
