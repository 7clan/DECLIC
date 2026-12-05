import base64,io
from PIL import Image
import fitz
from scripts.pdf_figure_regions import enrich,digest
def test_source_crop_and_original_integrity(tmp_path):
    b=io.BytesIO();Image.new("RGB",(200,180),"blue").save(b,format="PNG")
    p=tmp_path/"source.pdf"
    with fitz.open() as doc:
        page=doc.new_page(width=400,height=400)
        page.insert_image(fitz.Rect(40,60,300,280),stream=b.getvalue())
        doc.save(p)
    with fitz.open(p) as doc:raw=doc[0].get_pixmap().tobytes("png")
    source={"page":1,"sha256":digest(raw),"data":base64.b64encode(raw).decode("ascii")}
    images,rows=enrich(p,[source],tmp_path/"proof")
    assert rows[0]["applied"] and images[0]["page"]==1
    assert rows[0]["original_sha256"]==source["sha256"]
    assert images[0]["sha256"]!=source["sha256"]
    assert (tmp_path/"proof"/rows[0]["artifact"]).exists()
    assert digest(base64.b64decode(images[0]["data"]))==rows[0]["delivered_sha256"]
