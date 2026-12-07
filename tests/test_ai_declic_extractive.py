import pytest
from app.ai_declic_extractive import select_ids,extract_candidates
def test_numbered_selection_cannot_invent_or_duplicate():
    rows=[{"id":2,"name":"sleeve","page":1,"evidence":"A sleeve contains a bore."}]
    assert select_ids({"ids":[2]},rows)==[{"name":"sleeve","page":1,"evidence":"A sleeve contains a bore."}]
    for raw in ({"ids":[3]},{"ids":[2,2]},{"ids":[True]},{"ids":["2"]},{"ids":[],"invented":"object"}):
        with pytest.raises(ValueError):select_ids(raw,rows)
def test_generic_noun_candidates_are_source_spans():
    import spacy
    nlp=spacy.load("en_core_web_sm",disable=["ner"])
    text="The collar supports the cylindrical shaft. The lever rotates around a pin."
    rows=extract_candidates([{"page":4,"text":text,"score":2}],[nlp(text)])
    assert any("shaft" in r["name"].lower() for r in rows)
    assert all(r["name"] in r["evidence"] and r["evidence"] in text and r["page"]==4 for r in rows)


def test_relation_candidates_preserve_negation_direction_and_source_sentence():
    import spacy
    from app.ai_declic_extractive import extract_relation_candidates
    nlp=spacy.load("en_core_web_sm",disable=["ner"])
    text="The collar supports the shaft. The lever does not touch the pin."
    rows=extract_relation_candidates([{"page":4,"text":text}],[nlp(text)])
    assert any(r["subject"]=="collar" and r["object"]=="shaft" and not r["negated"] for r in rows)
    assert any(r["subject"]=="lever" and r["object"]=="pin" and r["negated"] for r in rows)
    assert all(r["evidence"] in text and r["status"]=="unverified_grammatical_candidate" for r in rows)


def test_relation_ranking_retains_original_and_prefers_clean_structural_evidence():
    from app.ai_declic_extractive import rank_relation_candidates
    a={"subject":"x=4","predicate":"calculate","object":"y=3","evidence":"x=4 calculates y=3"};b={"subject":"collar","predicate":"support","object":"shaft","evidence":"The collar supports the shaft."}
    rows=[a,b];assert rank_relation_candidates(rows,1)[0]["subject"]=="collar" and len(rows)==2


def test_integrity_ranking_penalizes_private_use_glyph_without_deleting_source():
    from app.ai_declic_extractive import rank_relations_text_integrity
    rows=[{"subject":"shaft\ue000","predicate":"support","object":"bearing","evidence":"shaft\ue000 supports bearing"},{"subject":"collar","predicate":"support","object":"shaft","evidence":"The collar supports the shaft."}]
    r=rank_relations_text_integrity(rows,2)
    assert r[0]["subject"]=="collar" and r[1]["endpoint_glyph_flags"]==1 and len(rows)==2


def test_block_relations_keep_pdf_spatial_provenance(tmp_path):
    import fitz,spacy
    from app.ai_declic_extractive import extract_block_relations
    path=tmp_path/"blocks.pdf";d=fitz.open();p=d.new_page();p.insert_text((50,70),"The collar supports the shaft.");p.insert_text((50,150),"The valve controls the flow.");d.save(path);d.close()
    nlp=spacy.load("en_core_web_sm",disable=["ner"]);r=extract_block_relations(nlp,path,[{"page":1}])
    assert len(r)>=2 and len({x["block_number"] for x in r})>=2
    assert all(len(x["bounds_pdf_points"])==4 for x in r)


def test_equation_candidate_preserves_text_and_location(tmp_path):
    import fitz
    from app.ai_declic_extractive import extract_equation_candidates
    p=tmp_path/"equations.pdf";d=fitz.open();page=d.new_page();page.insert_text((50,70),"F = m * a");page.insert_text((50,120),"The support holds the shaft.");d.save(p);d.close()
    r=extract_equation_candidates(p,[{"page":1}]);assert len(r)==1 and r[0]["text"]=="F = m * a" and r[0]["page"]==1 and len(r[0]["bounds_pdf_points"])==4


def test_diagram_text_candidates_preserve_location(tmp_path):
    import fitz
    from app.ai_declic_extractive import diagram_text_candidates
    pix=fitz.Pixmap(fitz.csRGB,fitz.IRect(0,0,100,100),False);pix.clear_with(255);d=fitz.open();p=d.new_page();p.insert_image(fitz.Rect(50,50,150,150),pixmap=pix);p.insert_text((50,163),"shaft");p.insert_text((50,400),"unrelated");path=tmp_path/"diagram.pdf";d.save(path);d.close()
    r=diagram_text_candidates(path,[{"page":1}]);assert [x["text"] for x in r]==["shaft"] and r[0]["image_region"]==0


def test_relation_roles_preserve_negation_and_do_not_certify_object_identity():
    from app.ai_declic_extractive import relation_supported_candidate_roles
    rows=relation_supported_candidate_roles([{"id":1,"name":"pressure","page":1},{"id":2,"name":"shaft","page":1}],[{"subject":"pressure","object":"valve","predicate":"open","page":1,"evidence":"Pressure does not open the valve.","negated":True}])
    assert rows[0]["relations"][0]["negated"] and rows[0]["physical_identity_verified"] is False
    assert rows[1]["status"]=="no_exact_relation_endpoint"
