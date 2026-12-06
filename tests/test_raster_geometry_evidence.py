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
