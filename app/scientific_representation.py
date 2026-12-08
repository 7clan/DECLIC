"""Advisory representation guide. The AI chooses cards from a small index.
No subject-specific drawing, hardcoded classification, or automatic solver gate.
"""
import json
from pathlib import Path
def cards():
    rows=json.loads((Path(__file__).parent/"scientific_representation_cards.json").read_text())
    return {r["id"]:r for r in rows}
def index():
    return [{"id":r["id"],"field":r["field"],"intent":r["intent"]} for r in cards().values()]
def read_cards(ids):
    rows=cards()
    if not isinstance(ids,list) or not 1<=len(ids)<=4 or len(set(ids))!=len(ids) or any(k not in rows for k in ids):raise ValueError("Choose 1–4 existing guide IDs")
    return [rows[k] for k in ids]
def check_contract(p):
    keys={"guide_ids","representation","phenomenon","visible_entities","relationships","behavior","invariants","display_scaling","solver","search_queries","uncertainties","reason"}
    if not isinstance(p,dict) or set(p)!=keys:raise ValueError("Representation plan fields mismatch")
    read_cards(p["guide_ids"])
    for k in ("representation","phenomenon","display_scaling","solver","reason"):
        if not isinstance(p[k],str) or not p[k].strip():raise ValueError("Missing "+k)
    for k in ("visible_entities","relationships","behavior","invariants","search_queries","uncertainties"):
        if not isinstance(p[k],list) or any(not isinstance(v,str) or not v.strip() for v in p[k]):raise ValueError("Invalid "+k)
    return p
