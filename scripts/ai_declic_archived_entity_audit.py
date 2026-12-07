"""Compare the actual prior local model's chosen entities against independent
lexical evidence on exactly the same source candidates. No filtered rerender,
no false claim that lexical agreement is ground truth."""
import json,sys,zipfile
from pathlib import Path
import spacy
from nltk.corpus import wordnet as wn
from app.ai_declic_lexical_roles import lexical_roles
out=Path("local-entity-audit");out.mkdir(exist_ok=True)
with zipfile.ZipFile(sys.argv[1]) as z:
    prior=json.loads(z.read("report.json"))
nlp=spacy.load("en_core_web_sm",disable=["ner"])
rows={}
for k,case in prior["cases"].items():
    candidates=list(case["candidate_inventory"].values())
    roles=lexical_roles(nlp,wn,candidates)
    selected=set(case["selected_candidate_ids"])
    picked=[r for r in roles if r["id"] in selected]
    assert len(picked)==len(selected)
    rows[k]={"selected":picked,"all_candidates":roles,"source_sha256":case["source_sha256"],"local_model_identity":prior["model"],"scope":"Exact archived candidate set; independent lexical evidence is advisory and not a verified object classifier"}
(out/"report.json").write_text(json.dumps({"cases":rows,"scientific_certification":False},indent=2))
