import sys,hashlib,json,fitz,numpy as np
from pathlib import Path
from PIL import Image
from app.raster_geometry_evidence import raster_candidates,annotate,line_topology_candidates,raster_paths_in_pdf
from app.source_feature_compiler import compile_source_features
path=Path(sys.argv[1]);digest=hashlib.sha256(path.read_bytes()).hexdigest()
assert digest=="191b2242def87be08624c29d787c9dadd410bc97894bae974ea684f2f13f5c83"
out=Path("raster-evidence-proof");out.mkdir(exist_ok=True)
rows=[]
with fitz.open(path) as doc:
    for i in range(7,13):
        p=doc[i]
        for j,region in enumerate(p.get_image_info()[:8]):
            box=fitz.Rect(region["bbox"]) & p.rect
            if box.is_empty or min(box.width,box.height)<12:continue
            scale=min(2,1000/max(box.width,box.height))
            pix=p.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=box,colorspace=fitz.csRGB,alpha=False)
            rgb=np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width,3)
            if min(rgb.shape[:2])<16:continue
            d=raster_candidates(rgb)
            d["topology_candidates"]=line_topology_candidates(d["lines"])
            key=f"page-{i+1}-region-{j}"
            # Exact source-candidate selection in a controlled test, not an AI
            # semantic reconstruction: take the first returned open line only.
            paths=raster_paths_in_pdf(d,"r"+str(j),(pix.x,pix.y),scale)
            line=next((x for x in paths if not x["closed"]),None)
            compiled=None
            if line:
                a=line["commands"][0][1]
                f={"page":i+1,"path_id":line["id"],"operator":"sweep","origin":a,"scale":.01,"radius":.02,"dimension_basis":"illustrative"}
                compiled,receipts=compile_source_features({"parts":[{"id":"fixture","source_features":[f]}]},[{"page":i+1,"paths":paths}])
                assert receipts[0]["path_id"]==line["id"]
                assert compiled["parts"][0]["shapes"][0]["points"][0]==[0,0,0]
                compiled={"result":compiled,"receipts":receipts,"scope":"controlled selected line; no semantic interpretation"}

            Image.fromarray(rgb).save(out/(key+"-source.png"))
            Image.fromarray(annotate(rgb,d)).save(out/(key+"-candidates.png"))
            rows.append({"page":i+1,"region":j,"pdf_crop_bounds":list(box),"actual_pixmap_origin":[pix.x,pix.y],"render_scale":scale,"source_file":key+"-source.png","overlay_file":key+"-candidates.png","candidates":d,"selectable_paths":paths,"compiled_line_fixture":compiled})
(out/"report.json").write_text(json.dumps({"source_sha256":digest,"regions":rows,"scientific_certification":False},indent=2))
assert rows
print([(r["page"],len(r["candidates"]["lines"]),len(r["candidates"]["contours"])) for r in rows])
