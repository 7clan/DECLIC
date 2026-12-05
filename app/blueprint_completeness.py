"""Conservative source-grounded blueprint review; never removes prior content."""
from .structural_scene3d import Blueprint
def apply_review(original,raw,pages):
    if not isinstance(raw,dict) or set(raw)!={"additions"} or not isinstance(raw["additions"],list):
        raise ValueError("Expected additions only")
    if len(raw["additions"])>12:raise ValueError("Too many additions")
    data=original.model_dump(mode="json")
    known={c["id"] for c in data["components"]}
    receipts=[]
    for row in raw["additions"]:
        if not isinstance(row,dict) or set(row)!={"component","source_page","source_evidence"}:raise ValueError("Invalid review row")
        c=row["component"]
        if not isinstance(c,dict) or c.get("id") in known:raise ValueError("Review cannot overwrite an existing component")
        if type(row["source_page"]) is not int or row["source_page"] not in pages:raise ValueError("Review source page outside provided context")
        if not isinstance(row["source_evidence"],str) or not row["source_evidence"].strip() or len(row["source_evidence"])>500:raise ValueError("Missing source evidence")
        if c.get("kind","physical")!="physical":raise ValueError("Review only adds physical components")
        if not c.get("connects_to") or not set(c["connects_to"]) & known:raise ValueError("Addition must connect to existing declared component")
        # The evidence is asserted by the reviewing model, not independently certified.
        data["components"].append(c)
        known.add(c["id"])
        receipts.append({"id":c["id"],"source_page":row["source_page"],"source_evidence":row["source_evidence"]})
    revised=Blueprint.model_validate(data)
    return revised,receipts
