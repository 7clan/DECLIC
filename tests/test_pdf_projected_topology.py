import fitz
from scripts.pdf_projected_topology import topology,compact
def test_endpoint_topology_and_disconnected_stroke():
    doc=fitz.open();p=doc.new_page(width=200,height=100)
    p.draw_line((10,10),(50,10));p.draw_line((50.1,10),(50,40));p.draw_line((150,60),(180,60))
    p.insert_text((50,8),"near joint",fontsize=6)
    r=topology(p)
    assert len(r["edges"])==3
    assert sorted(g["edge_count"] for g in r["groups"])==[1,2]
    assert len(r["points"])==5
    assert len(compact([r]))==2
def test_blank_page_has_no_invented_geometry():
    doc=fitz.open();p=doc.new_page()
    assert topology(p)["groups"]==[]
