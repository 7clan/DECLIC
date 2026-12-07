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
