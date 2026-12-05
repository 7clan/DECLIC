"""Extract source-native image regions, with intact page context, no invented geometry."""
import base64,hashlib,io,json,sys,time
from pathlib import Path
import fitz
from PIL import Image,ImageOps,ImageDraw

def digest(b):return hashlib.sha256(b).hexdigest()
def candidates(page):
    box=page.rect;out=[]
    for i,item in enumerate(page.get_image_info()):
        r=fitz.Rect(item["bbox"]) & box
        fraction=r.get_area()/box.get_area()
        if r.width<30 or r.height<30 or not .025<=fraction<=.85:continue
        if min(item["width"],item["height"])<64:continue
        out.append({"image_index":i,"bbox":list(r),"fraction":fraction,"native_pixels":[item["width"],item["height"]]})
    return sorted(out,key=lambda x:(-x["fraction"],x["image_index"]))
def enrich(pdf,images,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    receipt=[];result=[]
    with fitz.open(pdf) as doc:
        for image in images[:3]:
            number=image["page"];page=doc[number-1];regions=candidates(page)
            original=base64.b64decode(image["data"]);row={"page":number,"original_sha256":digest(original),"candidates":regions,"applied":False}
            result.append(image)
            if not regions:
                receipt.append(row);continue
            r=fitz.Rect(regions[0]["bbox"])
            # Small padding preserves figure-boundary labels when they are nearby.
            pad=.025*max(page.rect.width,page.rect.height)
            r=fitz.Rect(r.x0-pad,r.y0-pad,r.x1+pad,r.y1+pad)&page.rect
            scale=min(3.,1150/max(r.width,r.height))
            pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=r,alpha=False)
            crop=Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
            full=Image.open(io.BytesIO(original)).convert("RGB")
            full.thumbnail((700,1000));crop.thumbnail((1150,1000))
            combined=Image.new("RGB",(full.width+crop.width+18,max(full.height,crop.height)+30),"white")
            d=ImageDraw.Draw(combined);d.text((5,5),"ORIGINAL PAGE",fill="black");d.text((full.width+18,5),"SAME PAGE: ENLARGED REGION",fill="black")
            combined.paste(full,(0,25));combined.paste(crop,(full.width+18,25))
            combined.thumbnail((1800,1400))
            buf=io.BytesIO();combined.save(buf,format="PNG",optimize=True);data=buf.getvalue()
            if len(data)>1500000:
                receipt.append({**row,"reason":"image byte budget"});continue
            name=f"page-{number}-enlarged.png";(out/name).write_bytes(data)
            result[-1]={**image,"data":base64.b64encode(data).decode("ascii"),"sha256":digest(data)}
            row.update(applied=True,delivered_sha256=digest(data),crop_bbox=list(r),artifact=name,interpretation="same source pixels; 2D, not object segmentation")
            receipt.append(row)
    return result,receipt

def local_report(pdf,pages,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);images=[]
    start=time.perf_counter()
    with fitz.open(pdf) as doc:
        for n in pages[:3]:
            if not 1<=n<=len(doc):continue
            p=doc[n-1];s=min(2.,1400/max(p.rect.width,p.rect.height))
            data=p.get_pixmap(matrix=fitz.Matrix(s,s),alpha=False).tobytes("png")
            images.append({"page":n,"data":base64.b64encode(data).decode("ascii"),"sha256":digest(data)})
    _,rows=enrich(pdf,images,out)
    result={"pages":rows,"seconds":time.perf_counter()-start,"scope":"source region extraction, not autonomous 3D reconstruction","scientific_certification":False}
    (out/"region-report.json").write_text(json.dumps(result,indent=2));print(json.dumps(result))
if __name__=="__main__":local_report(sys.argv[1],[int(x) for x in sys.argv[2].split(",")],sys.argv[3])
