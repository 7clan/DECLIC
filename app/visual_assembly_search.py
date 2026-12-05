"""Evidence-driven whole-assembly search with an immutable baseline.
The model reviews source and rendered images. Strict identity and execution
checks prevent a speculative challenger from silently replacing the baseline.
"""
from typing import Literal
from pydantic import Field
from .structural_scene3d import Strict,Blueprint,Component,Graph,Part,assemble_payload,anchor_inventory
from .spatial_compatibility import namespace_anchors

class Feature(Strict):
    component_ids:list[str]=Field(max_length=16)
    source_evidence:str=Field(min_length=1,max_length=800)
    render_observation:str=Field(min_length=1,max_length=600)
    action:str=Field(min_length=1,max_length=800)

class SourceReview(Strict):
    features:list[Feature]=Field(max_length=20)
    additions:list[Component]=Field(default_factory=list,max_length=8)
    limitations:list[str]=Field(default_factory=list,max_length=12)

class Preference(Strict):
    preference:Literal["baseline","challenger","tie","uncertain"]
    source_observations:list[str]=Field(min_length=1,max_length=16)
    limitations:list[str]=Field(default_factory=list,max_length=12)

def review_plan(plan,raw):
    review=SourceReview.model_validate(raw)
    old={c.id for c in plan.components}; additions={c.id for c in review.additions}
    if old&additions or len(additions)!=len(review.additions):raise ValueError("Additions must be unique new identities")
    for c in review.additions:
        if c.kind!="physical" or not c.source_basis.strip() or not c.justification.strip() or not set(c.connects_to)&old:
            raise ValueError("New physical component needs explicit source basis, justification and connection to an existing component")
        if not any(c.id in f.component_ids and f.source_evidence.strip() for f in review.features):
            raise ValueError("New component must be covered by the source feature review")
    if any(set(f.component_ids)-(old|additions) for f in review.features):
        raise ValueError("Unknown feature component")
    data=plan.model_dump(mode="json")
    data["components"].extend(c.model_dump(mode="json") for c in review.additions)
    return Blueprint.model_validate(data),review

class Challenger(Strict):
    parts:list[Part]=Field(min_length=1,max_length=64)

def build_challenger(plan,baseline,raw):
    patch=Challenger.model_validate(raw)
    ids=[p.id for p in patch.parts]
    expected={p.id for p in baseline.parts}|{c.id for c in plan.components}
    if len(set(ids))!=len(ids) or set(ids)!=expected:
        raise ValueError("Challenger must preserve all original part IDs and add exactly the reviewed missing components")
    data=baseline.model_dump(mode="json");data["parts"]=[p.model_dump(mode="json") for p in patch.parts]
    graph,edits=namespace_anchors(Graph.model_validate(data))
    static=assemble_payload(plan,graph)
    anchor_inventory(graph)
    return graph,static,edits

def retained_contacts(before,after):
    # Only already satisfied, explicitly planned point contacts are locked.
    a={x["id"] for x in before.get("interfaces",[]) if x.get("status")=="within_declared_tolerance"}
    b={x["id"] for x in after.get("interfaces",[]) if x.get("status")=="within_declared_tolerance"}
    return {"previously_satisfied":sorted(a),"lost":sorted(a-b),"preserved":a<=b}

def select_challenger(preference,before,after,measured):
    guard=retained_contacts(before,after)
    accept=preference is not None and preference.preference=="challenger" and guard["preserved"] and measured.get("status")=="measured"
    return {"selected":"challenger" if accept else "baseline","contact_guard":guard,"review":preference.model_dump(mode="json") if preference else None,"scientific_certification":False,"note":"Source-image model preference is advisory; the worker checks execution, not scientific fidelity."}
