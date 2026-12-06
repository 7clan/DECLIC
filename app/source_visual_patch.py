"""Scoped source-to-render visual repair. Same-model critique is advisory.
A candidate may update only explicitly reviewed part records. The original
blueprint, component IDs, anchors, hierarchy and unreviewed parts are locked.
"""
import copy
from .geometry_contract import normalize_raw_geometry
from .structural_scene3d import Graph,Part
def apply_visual_patch(graph,raw,source_pages):
    if not isinstance(raw,dict) or set(raw)!={"patches","limitations"}:raise ValueError("Expected visual patch contract")
    if not isinstance(raw["patches"],list) or len(raw["patches"])>12:raise ValueError("Patch budget")
    data=graph.model_dump(mode="json");rows={p["id"]:p for p in data["parts"]};seen=set();receipts=[]
    for change in raw["patches"]:
        if not isinstance(change,dict) or set(change)!={"component_id","source_page","feature","render_defect","fields"}:raise ValueError("Invalid patch evidence contract")
        k=change["component_id"];fields=change["fields"]
        if k not in rows or k in seen or rows[k]["helper"]:raise ValueError("Patch owner must be unique existing physical part")
        if type(change["source_page"]) is not int or change["source_page"] not in source_pages:raise ValueError("Patch must cite delivered source page")
        if any(not isinstance(change[f],str) or len(change[f].strip())<8 for f in ("feature","render_defect")):raise ValueError("Missing source and render evidence")
        if not isinstance(fields,dict) or not fields or set(fields)-{"shapes","module_code","local_offset","rotation","attachment","expose"}:raise ValueError("Only reviewed geometry/pose fields are editable")
        old=rows[k];new=copy.deepcopy(old);new.update(fields)
        # Only normalize raw newly authored shapes. Already serialized legacy
        # shapes have explicit defaults, so don't re-interpret them.
        normalized,notes=normalize_raw_geometry({"parts":[new]})
        validated=Part.model_validate(normalized["parts"][0])
        if not validated.shapes and not validated.module_code.strip():raise ValueError("Cannot erase physical geometry")
        idx=next(i for i,p in enumerate(data["parts"]) if p["id"]==k);data["parts"][idx]=validated.model_dump(mode="json")
        seen.add(k);receipts.append({"id":k,"source_page":change["source_page"],"feature":change["feature"],"render_defect":change["render_defect"],"fields":sorted(fields),"normalizations":notes})
    candidate=Graph.model_validate(data)
    before={p.id:p for p in graph.parts};after={p.id:p for p in candidate.parts}
    assert set(before)==set(after)
    for k in before:
        if k not in seen:assert before[k]==after[k]
        else:assert before[k].id==after[k].id and before[k].parent_id==after[k].parent_id and before[k].named_anchors==after[k].named_anchors
    return candidate,receipts

def measured_regressions(before,after):
    """Conservative pairwise gap check, not an automatic contact assumption."""
    def gaps(r):
        return {tuple(x["component_ids"]):x for x in r.get("interfaces",{}).get("functional_connections",[])}
    a,b=gaps(before),gaps(after);reg=[]
    if set(a)!=set(b):reg.append("interface_inventory_changed")
    for k in a.keys()&b.keys():
        if a[k].get("status")=="bounded_interface_candidate" and b[k].get("status")!="bounded_interface_candidate":reg.append({"new_gap_or_unmeasured":k})
    return reg
