"""Immutable source-feature inventory and construction planning.
Component presence does not prove feature correctness. No subject templates.
"""
import hashlib,json
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field
from .structural_scene3d import Blueprint,Graph,Component

def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)

class Feature(Strict):
    id:str=Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,39}$")
    owners:list[str]=Field(min_length=1,max_length=12)
    kind:Literal["geometry","interface","motion","visibility"]
    requirement:str=Field(min_length=8,max_length=360)
    page:int=Field(ge=1)
    evidence:str=Field(min_length=8,max_length=360)
    basis:Literal["source_depicted","source_text","inferred_illustrative"]
    operation:str=Field(min_length=1,max_length=64)

class AddedComponent(Strict):
    component:Component
    page:int=Field(ge=1)
    evidence:str=Field(min_length=8,max_length=360)

class ScientificFact(Strict):
    id:str=Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,39}$")
    kind:Literal["quantity","equation","material","boundary_condition","initial_condition","coordinate_frame","event","causal_relation","annotation"]
    owners:list[str]=Field(default_factory=list,max_length=12)
    statement:str=Field(min_length=8,max_length=500)
    page:int=Field(ge=1)
    evidence:str=Field(min_length=8,max_length=360)
    basis:Literal["source_depicted","source_text","inferred_illustrative"]
    value:float|None=None
    unit:str|None=Field(default=None,max_length=40)
    expression:str|None=Field(default=None,max_length=240)

class ConstructionPlan(Strict):
    additional_components:list[AddedComponent]=Field(default_factory=list,max_length=12)
    facts:list[ScientificFact]=Field(default_factory=list,max_length=48)
    features:list[Feature]=Field(min_length=1,max_length=72)
    limitations:list[str]=Field(default_factory=list,max_length=12)

class Finding(Strict):
    id:str
    status:Literal["depicted","partial","missing","occluded","incorrect","unverifiable"]
    evidence:str=Field(min_length=8,max_length=360)

class FeatureReview(Strict):
    findings:list[Finding]=Field(max_length=256)
    limitations:list[str]=Field(default_factory=list,max_length=12)

def geometry_tools():
    mapping=Graph.model_json_schema()["$defs"]["Part"]["properties"]["shapes"]["items"]["discriminator"]["mapping"]
    import os
    extra={"cad_tree"} if os.getenv("DECLIC_TYPED_CAD")=="1" else set()
    return sorted(set(mapping)|{"source_extrude","source_sweep","custom_module","unresolved"}|extra)

def base_requirements(plan):
    rows=[]
    physical={c.id for c in plan.components if c.kind=="physical"}
    for c in plan.components:
        if c.id in physical:
            rows.append({"id":"component:"+c.id,"owners":[c.id],"kind":"component","requirement":c.name+": "+c.function,"evidence":c.source_basis,"basis":"blueprint_declaration","operation":"unresolved","page":None})
    pairs=sorted({(c.id,t) for c in plan.components if c.id in physical for t in c.connects_to if t in physical and t!=c.id})
    for a,b in pairs:
        rows.append({"id":"relationship:"+a+":"+b,"owners":[a,b],"kind":"relationship","requirement":"Preserve declared directed functional relationship "+a+" -> "+b,"evidence":"Blueprint relationship; physical contact not assumed","basis":"blueprint_declaration","operation":"unresolved","page":None})
    for i,claim in enumerate(plan.missing_if_omitted_critique):
        rows.append({"id":"omission:"+str(i),"owners":[],"kind":"omission","requirement":claim,"evidence":"Original blueprint omission critique","basis":"blueprint_declaration","operation":"unresolved","page":None})
    return rows

def initial_ledger(plan):
    rows=base_requirements(plan)
    return {"status":"planning_unavailable","requirements":rows,"requirements_sha256":digest(rows),"added_components":[],"owners_without_geometry_feature_plan":[c.id for c in plan.components if c.kind=="physical"]}

def compile_plan(plan,raw,pages):
    proposal=ConstructionPlan.model_validate(raw)
    data=plan.model_dump(mode="json")
    ids={c.id for c in plan.components};added=[]
    for x in proposal.additional_components:
        c=x.component
        if x.page not in pages or c.id in ids or c.kind!="physical":
            raise ValueError("New component needs supplied source page and new physical ID")
        ids.add(c.id);added.append({"component_id":c.id,"page":x.page,"evidence":x.evidence})
        data["components"].append(c.model_dump(mode="json"))
    revised=Blueprint.model_validate(data)
    physical={c.id for c in revised.components if c.kind=="physical"}
    tools=set(geometry_tools());feature_ids=set();features=[]
    for f in proposal.features:
        if f.id in feature_ids or f.page not in pages or not set(f.owners)<=physical or len(set(f.owners))!=len(f.owners):
            raise ValueError("Feature needs unique ID, supplied page and valid physical owners")
        if f.kind=="geometry" and f.operation not in tools:
            raise ValueError("Unavailable geometry operation: "+f.operation)
        if f.kind!="geometry" and f.operation not in ("unresolved","not_applicable"):
            raise ValueError("Nongeometry feature must not advertise a geometry tool")
        feature_ids.add(f.id);row=f.model_dump(mode="json");row["id"]="feature:"+f.id;features.append(row)
    facts=[];seen_facts=set()
    for fact in proposal.facts:
        if fact.id in seen_facts or fact.page not in pages or not set(fact.owners)<=physical or len(set(fact.owners))!=len(fact.owners):raise ValueError("Invalid fact identity, owner or source page")
        seen_facts.add(fact.id)
        row=fact.model_dump(mode="json");row.update(id="fact:"+fact.id,requirement=fact.statement,operation="not_applicable",representation="nongeometry",verification="unverified")
        # Quantities, equations and materials must not become dummy meshes.
        # Inferred values remain illustrative; a citation is not proof of truth.
        facts.append(row)
    original=base_requirements(plan);old_ids={r["id"] for r in original}
    rows=original+[r for r in base_requirements(revised) if r["id"] not in old_ids]+features+facts
    if len(rows)>256:raise ValueError("Feature ledger exceeds review budget; retain original blueprint and report incomplete planning")
    covered={k for f in features if f["kind"]=="geometry" for k in f["owners"]}
    return revised,{"status":"planned","requirements":rows,"requirements_sha256":digest(rows),"added_components":added,"owners_without_geometry_feature_plan":sorted(physical-covered),"limitations":proposal.limitations}

def assert_locked(ledger):
    if digest(ledger["requirements"])!=ledger["requirements_sha256"]:
        raise ValueError("Locked requirement inventory changed")

def measure_progress(ledger,graph,measured=None):
    assert_locked(ledger);parts={p.id:p for p in graph.parts}
    observed={r["id"]:r for r in (measured or {}).get("inventory",[]) if isinstance(r,dict) and "id" in r}
    rows=[];tools=set(geometry_tools())
    for req in ledger["requirements"]:
        owners=req["owners"]
        if req.get("representation")=="nongeometry":
            rows.append({"id":req["id"],"status":"fact_recorded_not_executed","missing_owners":[k for k in owners if k not in parts],"owners_without_geometry":[],"observed_mesh_counts":{},"actual_shape_families":[],"planned_operation":"not_applicable","planned_typed_family_present":None,"feature_correctness":"unverified"})
            continue
        missing=[k for k in owners if k not in parts or parts[k].helper]
        no_geometry=[k for k in owners if k in parts and not(parts[k].shapes or parts[k].module_code.strip())]
        declared=bool(owners) and not missing and not no_geometry
        counts={k:observed[k].get("meshes") for k in owners if k in observed}
        present=declared and len(counts)==len(owners) and all(type(n) is int and n>0 for n in counts.values())
        status="missing_owner" if missing else "missing_geometry" if no_geometry else "owner_meshes_observed" if present else "owner_geometry_declared" if declared else "unresolved"
        op=req["operation"]
        actual=sorted({s.kind for k in owners if k in parts for s in parts[k].shapes}|({"custom_module"} if any(parts[k].module_code.strip() for k in owners if k in parts) else set()))
        rows.append({"id":req["id"],"status":status,"missing_owners":missing,"owners_without_geometry":no_geometry,"observed_mesh_counts":counts,"actual_shape_families":actual,"planned_operation":op,"planned_typed_family_present":op in actual if op in tools and op not in ("source_extrude","source_sweep","unresolved") else None,"feature_correctness":"unverified"})
    return rows

def runtime_evidence_inventory(ledger,bindings,receipts):
    """Join explicit feature-to-check bindings to actual per-phase measurements.
    Advisory only: a declaration or a geometry count is never a runtime pass.
    Unbound requirements and missing phases remain visible.
    """
    import math
    assert_locked(ledger)
    eligible={r["id"]:r for r in ledger["requirements"] if r["kind"] in ("motion","interface","relationship")}
    if not isinstance(bindings,dict) or not set(bindings)<=set(eligible):raise ValueError("Unknown runtime requirement")
    if any(not isinstance(v,str) or not v for v in bindings.values()):raise ValueError("Explicit check identity required")
    by={}
    for r in receipts:
        key=r["check_id"]
        if key in by:raise ValueError("Duplicate runtime check receipt")
        by[key]=r
    rows=[]
    for key in eligible:
        check=bindings.get(key);r=by.get(check);status="unbound_runtime_requirement" if check is None else "missing_runtime_receipt"
        count=0;error=None
        if r is not None:
            samples=r.get("samples",[]);tol=r.get("tolerance")
            valid=isinstance(samples,list) and len(samples)==81 and type(tol) in (float,int) and math.isfinite(tol) and tol>0
            if valid:
                valid=all(isinstance(s,dict) and type(s.get("phase")) in (float,int) and math.isfinite(s["phase"]) and abs(s["phase"]-i/80)<=1e-8 and type(s.get("error")) in (float,int) and math.isfinite(s["error"]) and s["error"]>=0 for i,s in enumerate(samples))
            status="incomplete_runtime_evidence"
            if valid:
                count=len(samples);error=max(s["error"] for s in samples)
                status="measured_declared_check_matches" if error<=tol else "measured_declared_check_mismatch"
        rows.append({"id":key,"check_id":check,"status":status,"observations":count,"max_error":error,"scientific_certification":False})
    return {"rows":rows,"scope":"explicit measurement bindings; source semantics and check implementation remain independently unverified"}

def apply_review(ledger,progress,raw,image_sha256):
    assert_locked(ledger);review=FeatureReview.model_validate(raw)
    ids={r["id"] for r in ledger["requirements"]};by={}
    if {r["id"] for r in progress}!=ids:raise ValueError("Missing progress records")
    for f in review.findings:
        if f.id not in ids or f.id in by:raise ValueError("Unknown or duplicate feature review ID")
        by[f.id]=f
    evidence=[];kinds={r["id"]:r["kind"] for r in ledger["requirements"]}
    for r in progress:
        f=by.get(r["id"]);status=f.status if f else "not_reviewed"
        if status=="depicted" and r["status"] in ("missing_owner","missing_geometry"):
            status="contradicted_by_geometry_inventory"
        if status=="depicted" and r["id"].startswith("fact:"):
            status="unverifiable_from_mesh_presence"
        if status=="depicted" and kinds[r["id"]]=="motion":
            status="unverifiable_static_image"
        evidence.append({**r,"review_status":status,"review_evidence":f.evidence if f else None,"review_image_sha256":image_sha256 if f else None,"feature_correctness":"unverified"})
    return {"status":"advisory_review_completed","rows":evidence,"reviewed_count":len(by),"unreviewed_count":len(ids-set(by)),"limitations":review.limitations,"scientific_certification":False,"independent_reviewer":False}


def recover_plan_records(plan,raw,pages):
    """Recover individually valid requirements; retain rejected records verbatim.
    Wrong tool choices are unresolved, not a reason to erase the requirement.
    The strict compiler still validates the final additive proposal.
    """
    import copy
    from collections import Counter
    if not isinstance(raw,dict):raise ValueError("Expected plan object")
    features=raw.get("features",[])
    additions=raw.get("additional_components",[])
    if not isinstance(features,list) or not isinstance(additions,list) or len(features)>72 or len(additions)>12:
        raise ValueError("Feature plan exceeds bounded record budget")
    rejected=[];repairs=[];accepted_additions=[]
    known={c.id for c in plan.components};systems={s.id for s in plan.systems}
    counts=Counter(a.get("component",{}).get("id") for a in additions if isinstance(a,dict) and isinstance(a.get("component"),dict) and isinstance(a["component"].get("id"),str))
    for i,a in enumerate(additions):
        try:
            x=AddedComponent.model_validate(a);c=x.component
            if x.page not in pages or c.id in known or counts[c.id]!=1 or c.kind!="physical" or c.system_id not in systems:raise ValueError("Invalid additive component identity or evidence")
            accepted_additions.append(x.model_dump(mode="json"))
        except (ValueError,TypeError) as ex:
            rejected.append({"record_type":"component","index":i,"raw":copy.deepcopy(a),"reason":str(ex)[:400]})
    # Remove only invalid new candidates; never edit an original component or
    # guess a reference. Iterate because a rejected addition can be referenced.
    while True:
        available=known|{a["component"]["id"] for a in accepted_additions}
        bad=[a for a in accepted_additions if any(t not in available or t==a["component"]["id"] for t in a["component"]["connects_to"])]
        if not bad:break
        for a in bad:
            accepted_additions.remove(a);rejected.append({"record_type":"component","raw":a,"reason":"Unresolved additive component reference"})
    while len(plan.components)+len(accepted_additions)>48:
        rejected.append({"record_type":"component","raw":accepted_additions.pop(),"reason":"Component budget"})
    owners={c.id for c in plan.components if c.kind=="physical"}|{a["component"]["id"] for a in accepted_additions}
    fcounts=Counter(f.get("id") for f in features if isinstance(f,dict) and isinstance(f.get("id"),str))
    accepted=[]
    for i,f in enumerate(features):
        try:
            x=Feature.model_validate(f)
            if fcounts[x.id]!=1 or x.page not in pages or not set(x.owners)<=owners or len(set(x.owners))!=len(x.owners):raise ValueError("Invalid feature identity, source page, or ownership")
            allowed=set(geometry_tools()) if x.kind=="geometry" else {"unresolved","not_applicable"}
            if x.operation not in allowed:
                repairs.append({"id":x.id,"field":"operation","original":x.operation,"replacement":"unresolved","reason":"Tool not applicable to feature kind; requirement retained"})
                x=x.model_copy(update={"operation":"unresolved"})
            accepted.append(x.model_dump(mode="json"))
        except (ValueError,TypeError) as ex:
            rejected.append({"record_type":"feature","index":i,"raw":copy.deepcopy(f),"reason":str(ex)[:400]})
    facts=[];raw_facts=raw.get("facts",[])
    if not isinstance(raw_facts,list) or len(raw_facts)>48:raise ValueError("Fact record budget")
    counts=Counter(f.get("id") for f in raw_facts if isinstance(f,dict) and isinstance(f.get("id"),str))
    for i,f in enumerate(raw_facts):
        try:
            x=ScientificFact.model_validate(f)
            if counts[x.id]!=1 or x.page not in pages or not set(x.owners)<=owners or len(set(x.owners))!=len(x.owners):raise ValueError("Invalid fact evidence or ownership")
            facts.append(x.model_dump(mode="json"))
        except (ValueError,TypeError) as ex:
            rejected.append({"record_type":"fact","index":i,"raw":copy.deepcopy(f),"reason":str(ex)[:400]})
    limits=raw.get("limitations",[])
    limits=[x for x in limits[:12] if isinstance(x,str)] if isinstance(limits,list) else []
    if accepted:
        revised,ledger=compile_plan(plan,{"additional_components":accepted_additions,"features":accepted,"facts":facts,"limitations":limits},pages)
    else:
        revised,ledger=plan,initial_ledger(plan)
        for f in facts:
            if set(f["owners"])<={c.id for c in plan.components if c.kind=="physical"}:
                ledger["requirements"].append({**f,"id":"fact:"+f["id"],"requirement":f["statement"],"operation":"not_applicable","representation":"nongeometry","verification":"unverified"})
            else:rejected.append({"record_type":"fact","raw":f,"reason":"Fact owner not admitted"})
        ledger["requirements_sha256"]=digest(ledger["requirements"])
        rejected.extend({"record_type":"component","raw":a,"reason":"No usable feature plan; addition held for review"} for a in accepted_additions)
    ledger["planning_recovery"]={"repairs":repairs,"rejected_records":rejected,"accepted_feature_count":len(accepted),"scientific_certification":False}
    if repairs or rejected:ledger["status"]="partially_recovered" if accepted else "planning_unavailable"
    assert_locked(ledger)
    return revised,ledger


def source_evidence_receipts(ledger,sources,images):
    """Check provenance of each requirement without asserting semantic truth.
    Exact normalized excerpt matching is intentionally narrow. Missing text
    matches can be legitimate diagram evidence or paraphrase, not fabricated.
    """
    import unicodedata
    assert_locked(ledger)
    def norm(value):
        return " ".join(unicodedata.normalize("NFKC",value).casefold().split())
    by={}
    for item in sources:
        if not isinstance(item,dict) or type(item.get("page")) is not int:continue
        excerpt=item.get("excerpt")
        if isinstance(excerpt,str) and excerpt.strip():
            by.setdefault(item["page"]+1,[]).append(excerpt)
    imgs={}
    for item in images:
        if isinstance(item,dict) and type(item.get("page")) is int and isinstance(item.get("sha256"),str):
            imgs.setdefault(item["page"],[]).append(item["sha256"])
    rows=[]
    for requirement in ledger["requirements"]:
        page=requirement.get("page");quote=norm(requirement.get("evidence") or "")
        matched=[hashlib.sha256(x.encode()).hexdigest() for x in by.get(page,[]) if len(quote)>=8 and quote in norm(x)]
        basis=requirement.get("basis")
        if matched and basis=="source_text":status="exact_excerpt_match"
        elif basis=="inferred_illustrative":status="illustrative_inference"
        elif basis=="source_depicted" and imgs.get(page):status="image_reference_available_not_verified"
        elif basis=="source_text":status="excerpt_match_not_established"
        else:status="unverified_source_basis"
        rows.append({"id":requirement["id"],"page":page,"basis":basis,"status":status,"matched_excerpt_sha256":matched,"delivered_image_sha256":imgs.get(page,[]),"semantic_truth":"unverified"})
    return {"requirements_sha256":ledger["requirements_sha256"],"rows":rows,"scientific_certification":False,"note":"Text excerpt identity is not semantic entailment; image content has not been independently verified."}


def append_discovered_requirements(ledger,plan):
    """Late constructor discoveries must enter the same inventory.
    Existing records remain byte-identical; removals become explicit gaps.
    This is a within-generation revision chain, not cross-session learning."""
    import copy
    assert_locked(ledger)
    result=copy.deepcopy(ledger)
    old=result["requirements"];old_by={r["id"]:r for r in old}
    current=base_requirements(plan)
    additions=[]
    for r in current:
        if r["id"] not in old_by:
            additions.append({**r,"basis":"late_blueprint_declaration","operation":"unresolved"})
    current_ids={r["id"] for r in current}
    absent=[r["id"] for r in old if r["kind"] in ("component","relationship") and r["id"] not in current_ids]
    prior=result["requirements_sha256"]
    result["requirements"]=old+additions
    result["requirements_sha256"]=digest(result["requirements"])
    result.setdefault("inventory_revisions",[]).append({"prior_sha256":prior,"current_sha256":result["requirements_sha256"],"added_ids":[r["id"] for r in additions],"original_ids_absent_from_current_blueprint":absent})
    physical={c.id for c in plan.components if c.kind=="physical"}
    covered={k for r in result["requirements"] if r["kind"]=="geometry" for k in r["owners"]}
    result["owners_without_geometry_feature_plan"]=sorted(physical-covered)
    if len(result["requirements"])>256:
        result["review_budget_exceeded"]=True
    assert_locked(result)
    return result
