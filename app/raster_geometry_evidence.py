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


def line_topology_candidates(lines,*,tolerance_px=3):
    """Preserve raw strokes and suggest junctions without declaring physical contact.
    Only endpoint-near-endpoint and endpoint-near-interior candidates are
    proposed. Crossing interiors remain explicitly ambiguous.
    """
    import itertools
    if not 0<tolerance_px<=12 or len(lines)>64:raise ValueError("Topology budget")
    def project(p,a,b):
        d=[b[i]-a[i] for i in range(2)];q=sum(x*x for x in d)
        if not q:return None
        t=sum((p[i]-a[i])*d[i] for i in range(2))/q
        v=[a[i]+t*d[i] for i in range(2)]
        return t,math.dist(v,p),v
    hits=[];seen=set()
    for l,r in itertools.combinations(lines,2):
        a,b=l["points"];c,d=r["points"]
        if not math.dist(a,b) or not math.dist(c,d):continue
        for i,p in enumerate((a,b)):
            for j,q in enumerate((c,d)):
                distance=math.dist(p,q)
                if distance<=tolerance_px:
                    hits.append({"kind":"endpoint_pair","line_a":l["id"],"endpoint_a":i,"line_b":r["id"],"endpoint_b":j,"distance_px":distance,"location_px":[(p[k]+q[k])/2 for k in range(2)],"physical_connection":"unverified"})
        for src,dst in ((l,r),(r,l)):
            for i,p in enumerate(src["points"]):
                t,dist,point=project(p,*dst["points"])
                if .02<t<.98 and dist<=tolerance_px:
                    hits.append({"kind":"endpoint_near_interior","line_a":src["id"],"endpoint_a":i,"line_b":dst["id"],"distance_px":dist,"location_px":point,"physical_connection":"unverified"})
        u=[b[i]-a[i] for i in range(2)];v=[d[i]-c[i] for i in range(2)];w=[c[i]-a[i] for i in range(2)]
        det=u[0]*v[1]-u[1]*v[0]
        if abs(det)>1e-8:
            f=(w[0]*v[1]-w[1]*v[0])/det;g=(w[0]*u[1]-w[1]*u[0])/det
            if .02<f<.98 and .02<g<.98:
                hits.append({"kind":"interior_crossing","line_a":l["id"],"line_b":r["id"],"location_px":[a[i]+f*u[i] for i in range(2)],"physical_connection":"unverified"})
    return {"candidates":hits[:512],"total_candidates":len(hits),"omitted_count":max(0,len(hits)-512),"tolerance_px":tolerance_px,"semantic_connections_verified":False}
