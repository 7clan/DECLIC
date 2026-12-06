"""Raster evidence extraction: image coordinates, not semantic reconstruction.
Extract bounded candidate lines and contours, including nested contours.
Never infer units, depth, component identities or physical connections.
"""
import math
def raster_candidates(rgb,*,max_lines=64,max_contours=32):
    import cv2,numpy as np
    if rgb.ndim!=3 or rgb.shape[2]!=3 or rgb.dtype!=np.uint8:raise ValueError("Expected RGB uint8 image")
    h,w=rgb.shape[:2]
    if min(h,w)<16 or max(h,w)>1800:raise ValueError("Raster size outside analysis budget")
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    # Fixed seed for reproducible candidate ordering within one OpenCV build.
    cv2.setRNGSeed(0)
    _,mask=cv2.threshold(gray,0,255,cv2.THRESH_BINARY_INV|cv2.THRESH_OTSU)
    edge=cv2.Canny(gray,50,150)
    raw=cv2.HoughLinesP(edge,1,math.pi/180,threshold=max(16,int(min(h,w)*.045)),minLineLength=max(12,int(min(h,w)*.07)),maxLineGap=max(3,int(min(h,w)*.012)))
    lines=[]
    for row in ([] if raw is None else raw.reshape(-1,4).tolist()):
        a,b=sorted([row[:2],row[2:]])
        lines.append({"points":[a,b],"length_px":math.dist(a,b)})
    lines.sort(key=lambda r:(-r["length_px"],r["points"]))
    lines=[dict(id="line"+str(i),**r) for i,r in enumerate(lines[:max_lines])]
    cs,hierarchy=cv2.findContours(mask,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
    contours=[];candidates=[]
    for i,c in enumerate(cs):
        area=abs(cv2.contourArea(c))
        if area<max(12,w*h*.0002) or area>w*h*.95:continue
        length=cv2.arcLength(c,True)
        p=cv2.approxPolyDP(c,max(.75,.006*length),True).reshape(-1,2).tolist()
        if not 3<=len(p)<=64:continue
        candidates.append((area,i,p))
    candidates.sort(key=lambda x:(-x[0],x[1]))
    for area,i,p in candidates[:max_contours]:
        parent=int(hierarchy[0,i,3]) if hierarchy is not None else -1
        contours.append({"id":"contour"+str(i),"points":p,"closed":True,"area_px2":area,"parent_id":"contour"+str(parent) if parent>=0 else None})
    return {"pixel_size":[w,h],"coordinate_space":"crop_pixels_y_down","lines":lines,"contours":contours,"raw_line_count":0 if raw is None else len(raw),"raw_contour_count":len(cs),"omitted_line_count":(0 if raw is None else len(raw))-len(lines),"omitted_contour_count":len(cs)-len(contours),"limitations":["Stroke edges may be duplicated. Text, labels and arrows may be returned as candidates.","Contour parent references can point to omitted paths. No physical geometry or semantic identities inferred."]}

def annotate(rgb,report):
    import cv2,numpy as np
    out=rgb.copy()
    for c in report["contours"]:
        cv2.polylines(out,[np.array(c["points"],dtype=np.int32)],True,(0,180,210),1,cv2.LINE_AA)
    for line in report["lines"]:
        a,b=line["points"];cv2.line(out,tuple(a),tuple(b),(220,40,50),1,cv2.LINE_AA)
    return out
