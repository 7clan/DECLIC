"""Local visual evidence, without subject-specific classification or cloud calls."""
import math,os,shutil,subprocess
import fitz
from .ocr import corrupt_text,ocr_language

def pt(p):return [round(float(p.x),2),round(float(p.y),2)]
def box(r):return [round(float(x),2) for x in r]
def segment(a,b):
    return {"a":a,"b":b,"length_pt":round(math.dist(a,b),2),"angle_deg":round(math.degrees(math.atan2(b[1]-a[1],b[0]-a[0])),1)}

def inspect_page(data,page):
    with fitz.open(stream=data,filetype="pdf") as pdf:
        p=pdf[page];w,h=p.rect.width,p.rect.height
        paths=p.get_drawings();images=p.get_image_info();words=p.get_text("words");damaged=corrupt_text(p.get_text());words=[] if damaged else words
        lines=[];shapes=[]
        for path in paths[:600]:
            for item in path["items"][:100]:
                if item[0]=="l":
                    x=segment(pt(item[1]),pt(item[2]))
                    if x["length_pt"]>=4:lines.append(x)
                elif item[0] in ("re","qu","c") and len(shapes)<40:
                    shapes.append({"type":{"re":"rectangle","qu":"quadrilateral","c":"curve"}[item[0]],"bounds":box(path["rect"])})
        lines.sort(key=lambda x:-x["length_pt"])
        scale=min(2.5,1800/max(w,h))
        raw=p.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csGRAY,alpha=False).tobytes("png")
        result={"engine":"local_cv","page":page+1,"coordinates":"PDF points, top-left origin, y down; not physical units","size_pt":[round(w,2),round(h,2)],"native_words":len(words),"vector_paths":len(paths),"embedded_images":len(images),"image_boxes":[box(x["bbox"]) for x in images[:12]],"native_lines":lines[:24],"native_shapes":shapes[:16],"labels":[{"text":str(x[4])[:80],"box":box(x[:4])} for x in words[:70]],"raster_lines":[],"contours":[],"ocr_text":"","ocr_status":"not_needed","opencv_status":"unavailable","limitations":"Geometry and OCR are observations, not semantic identities. Do not assume physical scale or mathematical meaning."}
        try:
            import cv2,numpy as np
            img=cv2.imdecode(np.frombuffer(raw,dtype=np.uint8),cv2.IMREAD_GRAYSCALE)
            edges=cv2.Canny(img,50,150)
            hough=cv2.HoughLinesP(edges,1,np.pi/180,45,minLineLength=max(25,int(20*scale)),maxLineGap=max(3,int(4*scale)))
            if hough is not None:
                detected=[segment([round(int(a)/scale,2),round(int(b)/scale,2)],[round(int(c)/scale,2),round(int(d)/scale,2)]) for a,b,c,d in hough.reshape(-1,4)[:1000]]
                result["raster_lines"]=sorted(detected,key=lambda x:-x["length_pt"])[:20]
            _,bw=cv2.threshold(img,0,255,cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)
            contours,_=cv2.findContours(bw,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
            candidates=[]
            for c in contours:
                x,y,cw,ch=cv2.boundingRect(c)
                if cw*ch<max(100,scale*scale*50):continue
                poly=cv2.approxPolyDP(c,.025*cv2.arcLength(c,True),True)
                candidates.append({"box":[round(v/scale,2) for v in (x,y,x+cw,y+ch)],"vertices":len(poly),"area_pt2":round(float(cv2.contourArea(c))/scale**2,2)})
            result["contours"]=sorted(candidates,key=lambda x:-x["area_pt2"])[:15]
            result["opencv_status"]="ok"
        except (ImportError,ValueError,RuntimeError) as e:result["opencv_status"]="unavailable_or_failed: "+type(e).__name__
        if damaged or images or len(words)<8:
            exe=shutil.which("tesseract")
            if exe:
                try:
                    r=subprocess.run([exe,"stdin","stdout","-l",ocr_language(exe),"--psm","11"],input=raw,capture_output=True,timeout=9,check=False)
                    result["ocr_text"]=r.stdout.decode("utf-8",errors="replace").strip()[:2400] if r.returncode==0 else ""
                    result["ocr_status"]="ok" if result["ocr_text"] else "no_text_or_failed"
                except (OSError,subprocess.TimeoutExpired):result["ocr_status"]="failed_or_timed_out"
            else:result["ocr_status"]="unavailable"
        if (damaged or images or len(words)<8) and os.getenv("DECLIC_RAPIDOCR")=="1":
            try:
                from .rapid_ocr import recognize
                text, lines_ocr = recognize(raw)
                result["rapidocr_lines"] = lines_ocr
                result["rapidocr_coordinates"] = "rendered PNG pixels, top-left origin"
                if text:
                    result["ocr_text"] = text
                    result["ocr_status"] = "rapidocr_ok"
            except (ImportError, OSError, ValueError, RuntimeError, TypeError) as exc:
                result["rapidocr_status"] = "failed: " + type(exc).__name__
        hits=[]
        for i,u in enumerate(lines[:20]):
            ax,ay=u["a"];bx,by=u["b"]
            for v in lines[i+1:20]:
                cx,cy=v["a"];dx,dy=v["b"]
                rx,ry=bx-ax,by-ay;sx,sy=dx-cx,dy-cy;den=rx*sy-ry*sx
                if abs(den)<1e-8:continue
                t=((cx-ax)*sy-(cy-ay)*sx)/den;q=((cx-ax)*ry-(cy-ay)*rx)/den
                if 0<=t<=1 and 0<=q<=1:
                    point=[round(ax+t*rx,2),round(ay+t*ry,2)]
                    if point not in hits and len(hits)<20:hits.append(point)
        result["intersections"]=hits
        return result

def needs_cloud(evidence,question):
    import re
    if evidence["embedded_images"]:return True,"raster_or_mixed_page"
    if evidence["vector_paths"]>35:return True,"many_vector_paths"
    if re.search(r"\b(?:diagram|figure|image|picture|graph|plot|handwrit\w*|equation|schema|schéma|dessin|courbe|illustration)\b",question,re.I):
        return True,"explicit_visual_interpretation"
    if evidence["native_words"]<8:return True,"little_native_text"
    return False,"native_text_and_geometry_available"
