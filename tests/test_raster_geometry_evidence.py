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
