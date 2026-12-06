import pytest
from app.ai_declic_layout_selection import selection_consensus,extract_layout_candidates
def test_order_bias_does_not_become_geometry():
    r=selection_consensus([1,2,3],[4,5,6],set(range(1,7)))
    assert r["stable_ids"]==[] and r["jaccard"]==0
    r=selection_consensus([1,3],[3,4],{1,3,4})
    assert r["stable_ids"]==[3]
    with pytest.raises(ValueError):selection_consensus([1,1],[1],{1})
def test_block_extraction_never_crosses_text_regions(tmp_path):
    import fitz,spacy
    path=tmp_path/"regions.pdf";doc=fitz.open();p=doc.new_page()
    p.insert_text((20,40),"Geometric model")
    p.insert_text((20,160),"A rigid shaft rotates.")
    doc.save(path);doc.close()
    nlp=spacy.load("en_core_web_sm")
    rows=extract_layout_candidates(nlp,path,[{"page":1,"score":1}],24)
    assert rows
    assert all(r["name"].lower() in r["source_block_text"].lower() for r in rows)
    assert all(not ("model" in r["source_block_text"] and "shaft" in r["source_block_text"]) for r in rows)
