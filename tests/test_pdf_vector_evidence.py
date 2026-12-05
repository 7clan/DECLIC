import fitz
from scripts.pdf_vector_evidence import extract,compact
def test_native_paths_and_normalization(tmp_path):
    f=tmp_path/"fixture.pdf"
    with fitz.open() as d:
        p=d.new_page(width=200,height=100)
        p.draw_rect(fitz.Rect(20,20,80,60),color=(0,0,0))
        p.insert_text((25,15),"Body")
        d.save(f)
    r=extract(f,[0,0,99])
    assert len(r["pages"])==1
    rows=r["pages"][0]["paths"]
    assert rows and rows[0]["bbox"]==[.1,.2,.4,.6]
    assert any(x["text"]=="Body" for x in rows[0]["nearby_text_candidates"])
    assert compact(r)[0]["page"]==1
