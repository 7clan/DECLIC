"""Independent source-process requirements and evidence-bound behavioral review.

Source expectations are AI-extracted hypotheses with citations to the supplied
source, not authoritative scientific facts. All verdicts are advisory.
"""
import math
import re
import unicodedata
import copy,json,hashlib
from collections import Counter
from typing import Annotated, Literal
from pydantic import BeforeValidator, Field, ValidationError, model_validator
from .structural_scene3d import Strict, Vec
from .causal_diagnostics import channel_delta, signature, EPS
from .source_equations import EquationContract,parse_equation_items

class Requirement(Strict):
    id: str
    component_id: str
    metric: Literal["position_excursion","rotation_travel_rad","material_change","deformation_change","visibility_change","event_active","event_inactive"]
    expected: str=Field(min_length=1,max_length=500)
    action_family: Literal["unspecified","deformation","articulation","transport","appearance","translation","rotation","static_condition"]="unspecified"
    physical_expected: str=Field(default="",max_length=500)
    illustration_convention: str=Field(default="",max_length=500)
    minimum_rotation_rad: float|None=Field(default=None,gt=0)
    expected_direction: Literal["positive","negative","any"]="any"
    direction_axis: Vec|None=None
    direction_reference_component_id: str|None=None
    direction_basis: str=Field(default="",max_length=500)
    event_observation: Literal["throughout","at_least_once"]="throughout"
    event_effect: Literal["visibility_toggle","color_shift","emissive_pulse","particle_flow","custom_property"]|None=None
    source_page: int
    source_location: str=Field(min_length=1,max_length=300)
    source_basis: Literal["explicit","inferred_from_source","background"]
    @model_validator(mode="after")
    def compatible(self):
        if self.minimum_rotation_rad is not None and self.metric!="rotation_travel_rad":raise ValueError("Numeric minimum is only supported for rotation travel in radians")
        if self.event_effect is not None and self.metric not in ("event_active","event_inactive"):raise ValueError("Event effect only applies to event checks")
        if self.expected_direction!="any" and self.metric not in ("position_excursion","rotation_travel_rad"):raise ValueError("Signed direction applies only to position or rotation")
        if self.direction_axis is not None and math.hypot(*self.direction_axis)<=EPS:raise ValueError("Direction axis must be nonzero")
        if self.event_observation!="throughout" and self.metric not in ("event_active","event_inactive"):raise ValueError("Event observation mode applies only to event checks")
        return self

class Stage(Strict):
    id: str
    title: str
    source_page: int
    source_location: str
    phase_window: tuple[float,float]|None=None
    mapping_basis: str=Field(default="",max_length=500)
    requirements: list[Requirement]=Field(default_factory=list,max_length=20)
    @model_validator(mode="after")
    def window(self):
        if self.phase_window is not None:
            a,b=self.phase_window
            if not 0<=a<b<=1:raise ValueError("Phase window must be ordered inside [0,1]")
        return self

class ActorDisposition(Strict):
    component_id: str
    status: Literal["active","static","uncertain"]
    action_families: list[Literal["deformation","articulation","transport","translation","rotation","appearance"]]=Field(default_factory=list,max_length=6)
    source_page: int
    source_location: str=Field(min_length=1,max_length=300)
    reason: str=Field(min_length=1,max_length=500)

class UnmodeledMechanism(Strict):
    action_family: Literal["deformation","articulation","transport","translation","rotation","appearance"]
    physical_expected: str=Field(min_length=1,max_length=500)
    source_page: int
    source_location: str=Field(min_length=1,max_length=300)

class SourceProcess(Strict):
    kind: Literal["staged","continuous","static","uncertain"]
    stages: list[Stage]=Field(default_factory=list,max_length=24)
    global_requirements: list[Requirement]=Field(default_factory=list,max_length=24)
    limitations: list[str]=Field(default_factory=list,max_length=24)
    actor_dispositions: list[ActorDisposition]=Field(default_factory=list,max_length=48)
    unmodeled_mechanisms: list[UnmodeledMechanism]=Field(default_factory=list,max_length=48)
    governing_equations: EquationContract|None=None

class SourceContractReview(Strict):
    revised_contract: SourceProcess
    review_notes: list[str]=Field(default_factory=list,max_length=24)
    unresolved_questions: list[str]=Field(default_factory=list,max_length=24)

class SourceRequirementEdit(Strict):
    repair_key: str
    requirement: Requirement

class SourceStageEdit(Strict):
    repair_key: str
    stage: Stage

class SourceActorEdit(Strict):
    repair_key: str
    actor: ActorDisposition

class SourceMechanismEdit(Strict):
    repair_key: str
    mechanism: UnmodeledMechanism

class SourceLimitationEdit(Strict):
    repair_key: str
    limitation: str

class SourceProcessPatch(Strict):
    actor_edits: list[SourceActorEdit]=Field(default_factory=list,max_length=48)
    mechanism_edits: list[SourceMechanismEdit]=Field(default_factory=list,max_length=48)
    limitation_edits: list[SourceLimitationEdit]=Field(default_factory=list,max_length=24)
    requirement_edits: list[SourceRequirementEdit]=Field(default_factory=list,max_length=504)
    stage_edits: list[SourceStageEdit]=Field(default_factory=list,max_length=24)

def source_digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

def source_errors(error):
    return error.errors(include_url=False,include_context=False,include_input=False)

PHYSICAL_ACTION_METRICS={"deformation":{"deformation_change"},"articulation":{"position_excursion","rotation_travel_rad","deformation_change"},
                         "transport":{"position_excursion"},"translation":{"position_excursion"},"rotation":{"rotation_travel_rad"}}

def illustration_action_hint(req):
    """Legacy generic prose cue, not a scientific classification oracle."""
    if req.metric not in ("event_active","event_inactive","visibility_change","material_change"):return None
    words=req.expected.lower()
    # Explicit representative visual conventions are distinct from real motion.
    if not re.search(r"\b(represent(?:s|ed|ing)?|illustrat(?:es|ed|ing|ion)|symboliz(?:es|ed|ing)|depict(?:s|ed|ing)?)\b",words):return None
    for family,pattern in (("deformation",r"\b(contract(?:s|ion|ing)?|expand(?:s|ing)?|expansion|deform(?:ation|s|ing)?|compress(?:ion|es|ing)?)\b"),
                           ("articulation",r"\b(open(?:s|ing)?|clos(?:e|es|ing|ure))\b"),
                           ("transport",r"\b(flow(?:s|ing)?|transport(?:s|ed|ing)?|circulat(?:es|ion|ing))\b")):
        if re.search(pattern,words):return family
    return None

def physical_source_issue(req):
    if req.action_family in PHYSICAL_ACTION_METRICS:
        if not req.physical_expected.strip():return "Record underlying physical_expected separately from the diagram illustration_convention"
        if req.metric not in PHYSICAL_ACTION_METRICS[req.action_family]:return "Physical mechanism requires a compatible measured motion metric, not an appearance/event substitute"
    if req.action_family in ("appearance","unspecified") and illustration_action_hint(req):
        return "Illustration convention appears to represent physical action; re-read the source and specify underlying action_family and physical_expected independently"
    return None

def parse_source_items(raw,physical_contract=False):
    """Validate stage headers and individual requirements without dropping raw
    slots. Keys use immutable stage/requirement positions plus original IDs.
    Stage or envelope errors are explicit; no unsupported placeholder checks.
    """
    if not isinstance(raw,dict):raise ValueError("Expected SourceProcess object")
    data=copy.deepcopy(raw)
    stages=data.get("stages",[])
    globals_=data.get("global_requirements",[])
    if not isinstance(stages,list) or not isinstance(globals_,list):
        raise ValueError("SourceProcess stage and global requirement containers must be lists")
    # Validate envelope independently, retaining strict unknown-field rules.
    equations,equation_audit=parse_equation_items(data.get("governing_equations"))
    envelope_fields={"actor_dispositions":(ActorDisposition,"actor",48),"unmodeled_mechanisms":(UnmodeledMechanism,"mechanism",48),"limitations":(None,"limitation",24)}
    SourceProcess.model_validate({**data,"stages":[],"global_requirements":[],"governing_equations":equations,**{f:[] for f in envelope_fields}})
    if len(stages)>24 or len(globals_)>24:raise ValueError("SourceProcess item budget exceeded")
    stage_counts=Counter(s.get("id") for s in stages if isinstance(s,dict) and isinstance(s.get("id"),str))
    req_counts=Counter(r.get("id") for r in globals_+[r for s in stages if isinstance(s,dict) and isinstance(s.get("requirements",[]),list) for r in s.get("requirements",[])] if isinstance(r,dict) and isinstance(r.get("id"),str))
    pending=[];valid=[];accepted_stages=[];partial=copy.deepcopy(data)
    def row(kind,key,raw_item,errors,path):
        return {"kind":kind,"repair_key":key,"original_id":raw_item.get("id") if isinstance(raw_item,dict) else None,
                "path":path,"raw":raw_item,"errors":errors,"sha256":source_digest(raw_item)}
    valid_envelope=[]
    for field,(model,kind,limit) in envelope_fields.items():
        entries=data.get(field,[])
        if not isinstance(entries,list) or len(entries)>limit:raise ValueError("Invalid envelope container: "+field)
        kept=[]
        for i,item in enumerate(entries):
            path=[field,i]
            key="/".join(map(str,path))+":"+str(item.get("component_id") if isinstance(item,dict) else None)
            try:
                if model is not None:model.model_validate(item)
                elif not isinstance(item,str):raise ValueError("Expected limitation string")
            except (ValueError,TypeError) as error:
                pending.append(row(kind,key,item,source_errors(error) if isinstance(error,ValidationError) else [{"msg":str(error)}],path));continue
            kept.append(item)
            valid_envelope.append(row(kind,key,item,[],path))
        partial[field]=kept
    def requirements(items,path):
        if not isinstance(items,list):raise ValueError("Requirement container must be a list")
        if len(items)>(24 if path==["global_requirements"] else 20):raise ValueError("Requirement budget exceeded")
        results=[]
        for i,r in enumerate(items):
            loc=path+[i];rid=r.get("id") if isinstance(r,dict) else None
            key="/".join(map(str,loc))+":"+str(rid)
            try:
                item=Requirement.model_validate(r)
                if physical_contract and (issue:=physical_source_issue(item)):raise ValueError(issue)
                if not item.id.strip() or req_counts[item.id]!=1:raise ValueError("Requirement ID must be nonblank and globally unique")
            except (ValueError,TypeError) as error:
                pending.append(row("requirement",key,r,source_errors(error) if isinstance(error,ValidationError) else [{"msg":str(error)}],loc));continue
            results.append(r)
            valid.append(row("requirement",key,r,[],loc))
        return results
    for i,s in enumerate(stages):
        path=["stages",i];sid=s.get("id") if isinstance(s,dict) else None;key="stages/"+str(i)+":"+str(sid)
        try:
            if not isinstance(s,dict):raise ValueError("Expected stage object")
            header=Stage.model_validate({**s,"requirements":[]})
            if not header.id.strip() or stage_counts[header.id]!=1:raise ValueError("Stage ID must be nonblank and unique")
            rs=s.get("requirements",[])
            if not isinstance(rs,list) or len(rs)>20:raise ValueError("Invalid stage requirement container")
        except (ValueError,TypeError) as error:
            pending.append(row("stage",key,s,source_errors(error) if isinstance(error,ValidationError) else [{"msg":str(error)}],path))
            continue
        # Lock valid metadata separately from the independently repairable slots.
        accepted_stages.append({"stage_id":header.id,"sha256":source_digest({k:v for k,v in s.items() if k!="requirements"})})
        partial_stage={**s,"requirements":requirements(rs,path+["requirements"])}
        partial.setdefault("stages",[])[i]=partial_stage
    partial["stages"]=[partial["stages"][i] for i in range(len(stages)) if not any(p["kind"]=="stage" and p["path"]==["stages",i] for p in pending)]
    partial["global_requirements"]=requirements(globals_,["global_requirements"])
    partial["governing_equations"]=equations
    contract=SourceProcess.model_validate(partial)
    return contract,{"equation_items":equation_audit,"pending":pending,"valid_requirements":valid,"valid_stage_headers":accepted_stages,"valid_envelope_items":valid_envelope,
                     "raw_stage_count":len(stages),"raw_requirement_count":sum(len(s.get("requirements",[])) for s in stages if isinstance(s,dict) and isinstance(s.get("requirements",[]),list))+len(globals_),
                     "valid_stage_count":len(contract.stages),"valid_requirement_count":len(valid),
                     "complete":not pending,"raw_sha256":source_digest(data)}

def apply_source_item_patch(raw,patch,physical_contract=False):
    """Merge valid sibling edits only; preserve all previously valid slots.
    Invalid or out-of-scope edits are individually archived and ignored.
    """
    _,before=parse_source_items(raw,physical_contract=physical_contract)
    data=copy.deepcopy(raw)
    scope={r["repair_key"]:r for r in before["pending"]}
    accepted=[];rejected=[]
    if not isinstance(patch,dict):patch={}
    edits=[]
    for kind,field,model in (("requirement","requirement_edits",SourceRequirementEdit),("stage","stage_edits",SourceStageEdit),
                             ("actor","actor_edits",SourceActorEdit),("mechanism","mechanism_edits",SourceMechanismEdit),("limitation","limitation_edits",SourceLimitationEdit)):
        rows=patch.get(field,[])
        if not isinstance(rows,list):
            rejected.append({"field":field,"reason":"Expected edit list"});continue
        edits.extend((kind,model,r) for r in rows)
    counts=Counter(r.get("repair_key") for _,_,r in edits if isinstance(r,dict) and isinstance(r.get("repair_key"),str))
    for kind,model,raw_edit in edits:
        key=raw_edit.get("repair_key") if isinstance(raw_edit,dict) else None
        target=scope.get(key) if isinstance(key,str) else None
        if not target or target["kind"]!=kind or counts[key]!=1:
            rejected.append({"repair_key":key,"reason":"Duplicate or out-of-scope edit"});continue
        try:
            # Stage header validation must not depend on malformed child requirements.
            candidate_edit=copy.deepcopy(raw_edit)
            if kind=="stage" and isinstance(candidate_edit.get("stage"),dict) and isinstance(target["raw"],dict) and isinstance(target["raw"].get("requirements"),list):
                candidate_edit["stage"]["requirements"]=[]
            edit=model.model_validate(candidate_edit)
            value=getattr(edit,kind)
            item=value if kind=="limitation" else value.model_dump(mode="json")
            if target["original_id"] and kind in ("stage","requirement") and item["id"]!=target["original_id"]:raise ValueError("Original stable ID must be preserved")
            if kind=="stage" and isinstance(target["raw"],dict) and isinstance(target["raw"].get("requirements"),list):
                # Header repair cannot replace any nested valid requirements.
                item["requirements"]=copy.deepcopy(target["raw"]["requirements"])
            if kind in ("requirement","stage","actor","mechanism") and isinstance(target["raw"],dict):
                for f in ("component_id","source_page","source_location","source_basis"):
                    if f in target["raw"] and item.get(f)!=target["raw"][f]:raise ValueError("Source/target identity field is locked: "+f)
            if kind=="actor" and isinstance(target["raw"],dict):
                old_actor=target["raw"]
                if old_actor.get("status") in ("active","static","uncertain") and item["status"]!=old_actor["status"]:
                    raise ValueError("Valid actor status is locked")
                old_families=old_actor.get("action_families")
                if isinstance(old_families,list):
                    supported={"deformation","articulation","transport","translation","rotation","appearance"}
                    valid_families={f for f in old_families if isinstance(f,str) and f in supported}
                    if not valid_families.issubset(item["action_families"]):
                        raise ValueError("Previously valid actor action families are locked")
                if item["status"]=="active" and not item["action_families"]:
                    raise ValueError("Active actor requires a supported action family")
            parent=data
            for k in target["path"][:-1]:parent=parent[k]
            index=target["path"][-1];old=parent[index];parent[index]=item
            try:
                _,current=parse_source_items(data,physical_contract=physical_contract)
                if any(r["path"]==target["path"] for r in current["pending"]):raise ValueError("Edit did not resolve requested slot")
                old_valid={tuple(r["path"]):r["sha256"] for r in before["valid_requirements"]+before["valid_envelope_items"]}
                new_valid={tuple(r["path"]):r["sha256"] for r in current["valid_requirements"]+current["valid_envelope_items"]}
                old_headers={r["stage_id"]:r["sha256"] for r in before["valid_stage_headers"]}
                new_headers={r["stage_id"]:r["sha256"] for r in current["valid_stage_headers"]}
                if not all(new_headers.get(k)==v for k,v in old_headers.items()):raise ValueError("Edit invalidated a valid stage header")
                if not all(new_valid.get(k)==v for k,v in old_valid.items()):raise ValueError("Edit invalidated a previously valid requirement")
            except Exception:
                parent[index]=old;raise
            accepted.append({"repair_key":key,"before_sha256":target["sha256"],"after_sha256":source_digest(item)})
        except (ValueError,TypeError) as error:
            rejected.append({"repair_key":key,"reason":str(error)[:500]})
    contract,after=parse_source_items(data,physical_contract=physical_contract)
    return data,contract,{"before":before,"after":after,"accepted":accepted,"rejected":rejected}

def repair_redundant_actor_static_conditions(raw,physical_contract=False):
    """Repair a redundant requirement enum in an actor's dynamic-family list.
    Only remove the exact misplaced static_condition token, and only when
    the original status and remaining families already make a valid actor.
    Preserve source identity, reason, and every requirement. Other errors
    stay pending for source-grounded item repair, not guessed semantics.
    """
    _,audit=parse_source_items(raw,physical_contract=physical_contract)
    edits=[]
    for pending in audit["pending"]:
        if pending["kind"]!="actor":continue
        item=pending["raw"]
        if not isinstance(item,dict) or item.get("status") not in ("static","active"):continue
        families=item.get("action_families")
        if not isinstance(families,list) or "static_condition" not in families:continue
        retained=[f for f in families if f!="static_condition"]
        if item["status"]=="active" and not retained:continue
        candidate={**item,"action_families":retained}
        try:ActorDisposition.model_validate(candidate)
        except (ValueError,TypeError):continue
        edits.append({"repair_key":pending["repair_key"],"actor":candidate})
    return apply_source_item_patch(raw,{"actor_edits":edits},physical_contract=physical_contract)

def parse_source_review_items(raw,physical_contract=False):
    """Preserve valid review findings and isolate malformed revised-contract slots."""
    if not isinstance(raw,dict):raise ValueError("Expected source review object")
    unexpected=set(raw)-{"revised_contract","review_notes","unresolved_questions"}
    if unexpected:raise ValueError("Unknown source review fields: "+", ".join(sorted(unexpected)))
    revised,items=parse_source_items(raw.get("revised_contract"),physical_contract=physical_contract)
    pending=[];clean={}
    for field in ("review_notes","unresolved_questions"):
        rows=raw.get(field,[])
        if not isinstance(rows,list) or len(rows)>24:
            pending.append({"field":field,"raw":rows,"errors":[{"msg":"Expected list of at most 24 strings"}]})
            clean[field]=[]
            continue
        clean[field]=[]
        for i,item in enumerate(rows):
            if isinstance(item,str):clean[field].append(item)
            else:pending.append({"field":field,"index":i,"raw":item,"errors":[{"msg":"Expected string"}]})
    complete=items["complete"] and items["equation_items"]["complete"] and not pending
    review=SourceContractReview(revised_contract=revised,**clean)
    audit={"complete":complete,"contract_items":items,"malformed_review_findings":pending,
           "valid_review_notes":clean["review_notes"],"valid_unresolved_questions":clean["unresolved_questions"],
           "partial_revised_contract":revised.model_dump(mode="json"),"raw_sha256":source_digest(raw)}
    return review,audit

def reconcile_source_review_items(original,review,item_audit,pages):
    """Use existing coverage and semantic checks; retain incomplete evidence as unresolved."""
    selected,decision=reconcile_source_review(original,review,pages)
    decision["review_item_audit"]=item_audit
    if not item_audit["complete"]:
        decision.update(status="source_review_unresolved",revision_selected=False,item_repair_incomplete=True)
        selected=original
    return selected,decision

def direction_convention(req):
    """Dominant absolute axis component positive (ties X then Y then Z).
    Sign of movement lives in expected_direction. Never silently flip intent.
    """
    if req.expected_direction=="any":return None
    if req.direction_axis is None or math.hypot(*req.direction_axis)<=EPS:
        return {"code":"direction_reference_unverified","severity":"advisory"}
    axis=req.direction_axis
    dominant=max(range(3),key=lambda i:abs(axis[i]))
    if axis[dominant]<0:
        return {"code":"noncanonical_signed_direction_axis","severity":"review_required",
                "declared_axis":list(axis),"declared_direction":req.expected_direction,
                "dominant_axis":("X","Y","Z")[dominant],
                "canonical_axis":[-x/math.hypot(*axis) for x in axis],
                "mathematically_equivalent_direction":"positive" if req.expected_direction=="negative" else "negative",
                "note":"Equivalent sign flip preserves literal vector meaning, which may contradict source intent. Reconcile against source; never silently invert."}
    return None

def audit_source_contract(contract,pages):
    """Only add numeric lower bounds for disjoint, source-linked stages.
    Stage count, prose, and a weaker global minimum do not prove exact travel.
    """
    if contract is None:return {"status":"unverifiable","diagnostics":[]}
    findings=[];allocations=[]
    for stage_id,r in [(None,r) for r in contract.global_requirements]+[(s.id,r) for s in contract.stages for r in s.requirements]:
        issue=direction_convention(r)
        if issue:findings.append({**issue,"stage_id":stage_id,"requirement_id":r.id,"component_id":r.component_id,"source_page":r.source_page,"source_location":r.source_location})
    windows=[s.phase_window for s in contract.stages]
    disjoint=bool(windows) and all(w is not None for w in windows) and all(a[1]<=b[0]+1e-9 for a,b in zip(windows,windows[1:]))
    def usable(req):return req.source_page in pages and req.source_basis!="background" and req.metric=="rotation_travel_rad" and req.minimum_rotation_rad is not None
    for global_req in contract.global_requirements:
        if not usable(global_req):continue
        contributions=[]
        if disjoint:
            for stage in contract.stages:
                if stage.source_page not in pages or not stage.mapping_basis.strip():continue
                candidates=[r for r in stage.requirements if usable(r) and r.component_id==global_req.component_id]
                # Duplicate requirements within a stage are not additive.
                if candidates:
                    strongest=max(candidates,key=lambda r:r.minimum_rotation_rad)
                    contributions.append({"stage_id":stage.id,"requirement_id":strongest.id,"minimum_rotation_rad":strongest.minimum_rotation_rad,"source_page":strongest.source_page,"source_location":strongest.source_location})
        total=sum(x["minimum_rotation_rad"] for x in contributions)
        row={"component_id":global_req.component_id,"global_requirement_id":global_req.id,"global_minimum_rad":global_req.minimum_rotation_rad,
             "stage_minimum_sum_rad":total,"contributions":contributions,"nonoverlapping_stage_windows":disjoint}
        allocations.append(row)
        if total>global_req.minimum_rotation_rad+max(.02,.01*global_req.minimum_rotation_rad):
            findings.append({"code":"source_contract_internal_contradiction",**row,"severity":"review_required",
                "note":"The sum of independently required disjoint stage minima is stronger than the stated global minimum. A weaker lower bound is not a formal impossibility, but is insufficient for this process. Reconcile from the source."})
        elif contract.kind=="staged" and len(contributions)<len(contract.stages):
            findings.append({"code":"source_rotation_stage_allocation_unverified",**row,"severity":"advisory",
                "note":"Not enough source-linked numeric stage evidence to infer total travel from stage count alone."})
    return {"status":"review_required" if any(f["severity"]=="review_required" for f in findings) else "no_numeric_conflict_detected","diagnostics":findings,"rotation_allocations":allocations}

class QuantitativeTravelFinding(Strict):
    component_id: str
    stage_id: str|None=None
    status: Literal["source_supported","not_quantifiable","not_applicable"]
    source_page: int
    source_location: str=Field(min_length=1,max_length=300)
    derivation: str=Field(min_length=1,max_length=1000)
    requirement: Requirement|None=None

class QuantitativeTravelReview(Strict):
    findings: list[QuantitativeTravelFinding]=Field(default_factory=list,max_length=72)

def sequential_windows(contract,pages):
    """Only distinct, source-linked, ordered, nonoverlapping stage windows."""
    if contract is None or contract.kind!="staged" or len(contract.stages)<2:return False
    stages=contract.stages
    return (len({s.id for s in stages})==len(stages) and
            all(s.phase_window is not None and s.source_page in pages and s.mapping_basis.strip()
                and 0<=s.phase_window[0]<s.phase_window[1]<=1 for s in stages) and
            all(a.phase_window[1]<=b.phase_window[0]+1e-9 for a,b in zip(stages,stages[1:])))

def cross_stage_sum_consistency(contract,pages):
    """Compare lower bounds on cumulative absolute angular travel.

    Stage minima are not exact targets, and a smaller global lower bound is
    insufficient, not impossible. Do not sum net displacement, excursion,
    overlapping windows, repeated checks within one stage, or incompatible
    reference frames. This runtime measures world-quaternion travel.
    """
    if not sequential_windows(contract,pages):return []
    def usable(r):
        return (r.metric=="rotation_travel_rad" and r.minimum_rotation_rad is not None
                and math.isfinite(r.minimum_rotation_rad) and r.minimum_rotation_rad>0
                and r.source_page in pages and r.source_basis!="background"
                and r.direction_reference_component_id is None)
    targets=sorted({r.component_id for stage in contract.stages for r in stage.requirements if usable(r)})
    results=[]
    for cid in targets:
        contributions=[]
        for stage in contract.stages:
            values=[r for r in stage.requirements if r.component_id==cid and usable(r)]
            if values:
                r=max(values,key=lambda q:q.minimum_rotation_rad)
                contributions.append({"stage_id":stage.id,"phase_window":list(stage.phase_window),"requirement_id":r.id,
                    "minimum_rotation_rad":r.minimum_rotation_rad,"source_page":r.source_page,"source_location":r.source_location,"source_basis":r.source_basis})
        if len(contributions)<2:continue
        g=[r for r in contract.global_requirements if r.component_id==cid and usable(r)]
        strongest=max(g,key=lambda r:r.minimum_rotation_rad) if g else None
        total=math.fsum(r["minimum_rotation_rad"] for r in contributions)
        full=(len(contributions)==len(contract.stages) and abs(contract.stages[0].phase_window[0])<1e-9
              and abs(contract.stages[-1].phase_window[1]-1)<1e-9
              and all(abs(a.phase_window[1]-b.phase_window[0])<1e-9 for a,b in zip(contract.stages,contract.stages[1:])))
        minimum=strongest.minimum_rotation_rad if strongest else None
        tol=.05
        status="missing_global_lower_bound" if minimum is None else "insufficient_global_lower_bound" if total>minimum+tol else "consistent_lower_bound"
        results.append({"component_id":cid,"metric":"rotation_travel_rad","quantity":"cumulative_absolute_travel",
                        "global_requirement_id":strongest.id if strongest else None,"global_minimum_rad":minimum,
                        "stage_minimum_sum_rad":total,"complete_sequential_coverage":full,"contributions":contributions,
                        "tolerance_rad":tol,"status":status,"scientific_certification":False})
    return results

def add_sequential_rotation_floors(contract,pages):
    """Retain original requirements and append only an arithmetic consequence
    of complete, comparable source-linked stage minima. No invented angle,
    source claim, net displacement or stage-count multiplication.
    """
    result=contract.model_copy(deep=True);added=[];unresolved=[]
    ids={r.id for r in result.global_requirements+[r for s in result.stages for r in s.requirements]}
    for row in cross_stage_sum_consistency(contract,pages):
        if row["status"]=="consistent_lower_bound":continue
        if not row["complete_sequential_coverage"] or len(result.global_requirements)>=24:
            unresolved.append(row);continue
        # The schema has a single source locator. Use the first contributing
        # locator and retain the full multi-stage evidence in the audit.
        origin=row["contributions"][0]
        ident="sequential_floor_"+hashlib.sha256(json.dumps([row["component_id"],[r["requirement_id"] for r in row["contributions"]]],ensure_ascii=False).encode()).hexdigest()[:16]
        if ident in ids:unresolved.append(row);continue
        requirement=Requirement(id=ident,component_id=row["component_id"],metric="rotation_travel_rad",action_family="rotation",
            expected="Cumulative angular travel at least the sum of the separately source-linked nonoverlapping stage minima.",
            minimum_rotation_rad=row["stage_minimum_sum_rad"],source_page=origin["source_page"],source_location=origin["source_location"],
            source_basis="inferred_from_source")
        result.global_requirements.append(requirement);ids.add(ident)
        added.append({"requirement":requirement.model_dump(mode="json"),"arithmetic_evidence":row,"basis":"deduced_lower_bound_from_existing_stage_requirements_not_independent_source_extraction"})
    return result,{"added":added,"unresolved":unresolved,"before":cross_stage_sum_consistency(contract,pages),
                   "after":cross_stage_sum_consistency(result,pages),"scientific_certification":False}

def quantitative_second_look_scope(contract,pages,review_audit):
    """Reopen missing/rejected rotation slots once, including omissions.
    A qualitative diagram can establish a count or angular increment without
    speed, absolute dimensions or a physical length calibration. Do not force
    a numeric answer for a genuinely underdetermined mechanism.
    """
    if contract is None:return {"rotation_slots":[],"linear_advisories":[],"stage_sum_findings":[]}
    scoped=[(None,r) for r in contract.global_requirements]+[(s.id,r) for s in contract.stages for r in s.requirements]
    rotation_targets=quantitative_completeness(contract,pages)["rotation_targets"]
    active={d.component_id:d for d in contract.actor_dispositions if d.status=="active" and d.source_page in pages}
    rejected={(r["finding"]["component_id"],r["finding"].get("stage_id")):r for r in review_audit.get("unresolved_quantitative_scope_findings",[]) if "finding" in r}
    unquantified={(r["component_id"],r.get("stage_id")):r for r in review_audit.get("unquantified",[])}
    stages={s.id:s for s in contract.stages}
    sums=[r for r in cross_stage_sum_consistency(contract,pages) if r["status"]!="consistent_lower_bound"]
    sum_by={r["component_id"]:r for r in sums}
    slots=[]
    for cid in rotation_targets:
        claims=[(sid,r) for sid,r in scoped if r.component_id==cid and r.source_page in pages and r.source_basis!="background" and r.metric=="rotation_travel_rad"]
        if cid not in active and not claims:continue
        scopes=[None]+(list(stages) if sequential_windows(contract,pages) else [])
        for sid in scopes:
            key=(cid,sid)
            minima=[r for s,r in claims if s==sid and r.minimum_rotation_rad is not None]
            sum_issue=sum_by.get(cid) if sid is None else None
            if minima and not sum_issue and key not in rejected:continue
            stage=stages.get(sid)
            evidence=[{"stage_id":s.id,"title":s.title,"source_page":s.source_page,"source_location":s.source_location,
                "phase_window":s.phase_window,"requirements":[r.model_dump(mode="json") for r in s.requirements if r.source_page in pages and r.source_basis!="background"]}
                for s in ([stage] if stage else contract.stages) if s.source_page in pages]
            slots.append({"component_id":cid,"stage_id":sid,"reason":"insufficient_or_missing_global_stage_sum" if sum_issue else "unresolved_or_omitted_source_quantity",
                          "prior_unquantified":unquantified.get(key),"prior_rejection":rejected.get(key),
                          "actor_disposition":active[cid].model_dump(mode="json") if cid in active else None,
                          "stage_evidence":evidence,"existing_numeric_minima":[r.model_dump(mode="json") for r in minima],
                          "stage_sum_evidence":sum_issue})
    # Linear excursion is not cumulative path length and scene units are not
    # calibrated. Preserve source-linked linear evidence as an advisory;
    # never turn it into a runtime angular/position minimum.
    linear=[]
    for cid,d in sorted(active.items()):
        if "translation" not in d.action_families:continue
        claims=[{"stage_id":sid,"requirement":r.model_dump(mode="json")} for sid,r in scoped if r.component_id==cid and r.metric=="position_excursion" and r.source_page in pages and r.source_basis!="background"]
        if claims:linear.append({"component_id":cid,"actor_disposition":d.model_dump(mode="json"),"source_claims":claims,
                                 "note":"Review physical length units and cumulative vs net travel; numeric runtime linear travel is not implemented."})
    return {"rotation_slots":slots,"stage_sum_findings":sums,"linear_advisories":linear,"scientific_certification":False}

class LinearTravelAdvisory(Strict):
    component_id:str
    stage_id:str|None=None
    status:Literal["source_supported","not_quantifiable","not_applicable"]
    source_page:int
    source_location:str=Field(min_length=1,max_length=300)
    derivation:str=Field(min_length=1,max_length=1000)
    quantity:Literal["cumulative_absolute_travel","net_displacement","excursion","unknown"]="unknown"
    minimum_m:float|None=Field(default=None,gt=0)
    reference_component_id:str|None=None

class QuantitativeSecondLookReview(QuantitativeTravelReview):
    linear_findings:list[LinearTravelAdvisory]=Field(default_factory=list,max_length=72)

def audit_linear_advisories(contract,pages,scope,review):
    """Source-only linear travel reconciliation in metres; no runtime calibration.
    Sum only explicitly cumulative, same-reference, source-linked minima.
    """
    targets={r["component_id"] for r in scope["linear_advisories"]}
    stages={s.id for s in contract.stages}
    counts=Counter((r.component_id,r.stage_id) for r in review.linear_findings)
    accepted=[];rejected=[];sums=[]
    for r in review.linear_findings:
        row=r.model_dump(mode="json")
        if r.component_id not in targets or r.source_page not in pages or (r.stage_id is not None and r.stage_id not in stages) or counts[(r.component_id,r.stage_id)]!=1 or (r.status=="source_supported")!=(r.minimum_m is not None):
            rejected.append(row);continue
        accepted.append(row)
    if sequential_windows(contract,pages):
        usable=[r for r in accepted if r["status"]=="source_supported" and r["quantity"]=="cumulative_absolute_travel" and r["minimum_m"] is not None and math.isfinite(r["minimum_m"])]
        for cid,ref in sorted({(r["component_id"],r["reference_component_id"]) for r in usable},key=str):
            values=[r for r in usable if r["component_id"]==cid and r["reference_component_id"]==ref]
            parts=[r for r in values if r["stage_id"] is not None]
            if len(parts)<2:continue
            total=math.fsum(r["minimum_m"] for r in parts)
            minimum=max((r["minimum_m"] for r in values if r["stage_id"] is None),default=None)
            sums.append({"component_id":cid,"reference_component_id":ref,"stage_minimum_sum_m":total,"global_minimum_m":minimum,"contributions":parts,
                         "status":"missing_global_lower_bound" if minimum is None else "insufficient_global_lower_bound" if total>minimum+max(1e-9,1e-6*total) else "consistent_lower_bound"})
    return {"accepted":accepted,"rejected":rejected,"cross_stage_sums":sums,"runtime_enforcement":False,"scientific_certification":False}

def quantitative_completeness(contract,pages):
    """Audit source-linked motion quantities, without assuming a stage count implies travel."""
    if contract is None:return {"status":"unavailable","rotation_targets":[],"diagnostics":[]}
    stages=contract.stages
    scoped=[(None,r) for r in contract.global_requirements]+[(s.id,r) for s in stages for r in s.requirements]
    targets=sorted({r.component_id for _,r in scoped if r.metric=="rotation_travel_rad" and r.source_page in pages and r.source_basis!="background"}|
                   {d.component_id for d in contract.actor_dispositions if d.status=="active" and "rotation" in d.action_families and d.source_page in pages})
    diagnostics=[]
    windows=[s.phase_window for s in stages]
    ordered_full=bool(stages) and all(w is not None for w in windows) and abs(windows[0][0])<1e-6 and abs(windows[-1][1]-1)<1e-6 and all(abs(a[1]-b[0])<1e-6 for a,b in zip(windows,windows[1:]))
    if contract.kind=="staged" and not ordered_full:
        diagnostics.append({"code":"stage_window_coverage_unverified","stage_ids":[s.id for s in stages],"note":"Check source ordering and concurrent stages; do not fabricate sequential timing."})
    def usable(r):return r.metric=="rotation_travel_rad" and r.minimum_rotation_rad is not None and r.source_page in pages and r.source_basis!="background"
    for cid in targets:
        global_min=max((r.minimum_rotation_rad for r in contract.global_requirements if r.component_id==cid and usable(r)),default=None)
        stage_min={s.id:max((r.minimum_rotation_rad for r in s.requirements if r.component_id==cid and usable(r)),default=None) for s in stages}
        if contract.kind=="staged" and global_min is None:
            diagnostics.append({"code":"cumulative_rotation_unquantified","component_id":cid,"stage_ids":[s.id for s in stages],"note":"Derive cumulative angular travel from actual source geometry/text if possible; stage count alone proves nothing."})
        if contract.kind=="staged" and any(v is None for v in stage_min.values()):
            diagnostics.append({"code":"stage_rotation_allocation_unquantified","component_id":cid,"stage_ids":[k for k,v in stage_min.items() if v is None],"note":"A stage may include dwell or unknown travel; review source before assigning a minimum."})
    sums=cross_stage_sum_consistency(contract,pages)
    diagnostics.extend({"code":"cross_stage_rotation_lower_bound_review",**row} for row in sums if row["status"]!="consistent_lower_bound")
    return {"status":"review_needed" if diagnostics else "no_detected_quantitative_gap","rotation_targets":targets,"ordered_full_stage_windows":ordered_full,"diagnostics":diagnostics,"cross_stage_sums":sums,
            "note":"Missing quantities are unresolved, not a reason to invent motion. Only source-supported radians are directly comparable; arbitrary scene lengths are not physical units."}

def source_location_match(a,b):
    """Conservative location metadata reconciliation; page identity checked separately."""
    def tokens(value):
        return re.findall(r"[^\W_]+",unicodedata.normalize("NFKC",value).casefold())
    x,y=tokens(a),tokens(b)
    if not x or not y:return None
    if x==y:return "normalized_equal"
    short,long=sorted((x,y),key=len)
    if len(short)>=3 and long[:len(short)]==short:return "normalized_token_prefix"
    return None

# Explicit angular expressions only: no subject-specific cycle multipliers,
# stage-count assumptions, arbitrary arithmetic evaluation or silent rewriting.
_ANGLE_NUMBER=r"(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
_ANGLE_TOKEN=re.compile(
    rf"(?<![\w.])(?:(?P<coefficient>{_ANGLE_NUMBER})\s*(?:[*×]\s*)?)?(?P<pi>π|pi\b)(?:\s*/\s*(?P<denominator>{_ANGLE_NUMBER}))?(?:\s*(?:radians?|rad)\b)?"
    rf"|(?<![\w.])(?P<number>{_ANGLE_NUMBER})\s*(?P<unit>°|degrees?\b|deg\b|radians?\b|rad\b|درجة|درجات|راديان)",re.IGNORECASE)
_TOTAL_SCOPE=re.compile(r"\b(?:(?:full|whole|entire|complete)\s+(?:(?!stage\b|stroke\b|phase\b|step\b)\w+\s+){0,2}(?:cycle|process|sequence|period|motion|rotation)|(?:total|cumulative|overall)(?:\s+(?:angular|rotation|travel|angle|displacement))?)\b",re.I)
_STAGE_SCOPE=re.compile(r"\b(?:per|each|every|single|one|individual)\s+(?:(?!cycle\b|process\b|sequence\b|period\b)\w+\s+){0,4}(?:stages?|strokes?|phases?|steps?|segments?|intervals?)\b",re.I)

def angular_derivation_consistency(derivation,minimum_rad,stage_id=None):
    """Check explicit numeric claims within their stated scope, not their truth.

    Nearest explicit scope phrases in the same sentence associate the
    quantity with a total or a stage. Ambiguous competing values trigger
    a targeted review rather than guessing a conversion or summing stages.
    """
    value=unicodedata.normalize("NFKC",derivation).casefold()
    value=value.replace("−","-")
    rows=[]
    for sentence in re.split(r"(?<!\d)[.!?;](?=\s|$)|(?<=\d)[.!?;](?=\s|$)|\n",value):
        markers=[(m.start(),m.end(),"global") for m in _TOTAL_SCOPE.finditer(sentence)]
        markers += [(m.start(),m.end(),"stage") for m in _STAGE_SCOPE.finditer(sentence)]
        for m in _ANGLE_TOKEN.finditer(sentence):
            if m.group("pi"):
                denominator=float(m.group("denominator") or 1)
                if denominator==0:continue
                rad=float(m.group("coefficient") or 1)*math.pi/denominator
            else:
                rad=float(m.group("number"))
                if m.group("unit") in ("°","degree","degrees","deg","درجة","درجات"):rad=math.radians(rad)
            if not math.isfinite(rad):continue
            # Ignore scope markers farther away than the next angle's clause
            # when the local sentence provides a nearer explicit qualifier.
            distances=[(max(0,m.start()-b,a-m.end()),kind) for a,b,kind in markers]
            best=min((d for d,_ in distances),default=None)
            labels={kind for d,kind in distances if d==best}
            scope=next(iter(labels)) if len(labels)==1 and best is not None and best<=120 else "unspecified"
            rows.append({"expression":m.group(0),"radians":rad,"scope":scope,"sentence":sentence.strip()})
    desired="global" if stage_id is None else "stage"
    relevant=[r for r in rows if r["scope"]==desired]
    unspecified=[r for r in rows if r["scope"]=="unspecified"]
    other=[r for r in rows if r["scope"]!=desired and r["scope"]!="unspecified"]
    selected=relevant or (unspecified if not other else [])
    tol=.05
    result={"status":"no_explicit_angle","required_scope":desired,"stage_id":stage_id,"minimum_rotation_rad":minimum_rad,"tolerance_rad":tol,"expressions":rows,"selected_expressions":selected,"scientific_certification":False}
    if not rows:return result
    if not selected:
        result["status"]="ambiguous_scope";return result
    candidates=[r["radians"] for r in selected]
    if max(candidates)-min(candidates)>tol:
        result["status"]="ambiguous_values";return result
    # If a single scope has competing unqualified quantities, do not silently
    # choose whichever makes the requirement pass.
    if relevant and any(all(abs(r["radians"]-v)>tol for v in candidates) for r in unspecified):
        result["status"]="ambiguous_values";return result
    result["status"]="consistent" if all(abs(v-minimum_rad)<=tol for v in candidates) else "contradicted"
    return result

def merge_quantitative_travel(contract,plan,review,pages):
    """Add independently sourced numeric requirements; never overwrite existing checks."""
    result=contract.model_copy(deep=True);before=quantitative_completeness(contract,pages)
    accepted=[];rejected=[];unquantified=[]
    targets=set(before["rotation_targets"])
    physical={c.id for c in plan.components if c.kind=="physical"}
    stage_map={s.id:s for s in result.stages}
    ids={r.id for r in result.global_requirements+[r for s in result.stages for r in s.requirements]}
    counts=Counter((f.component_id,f.stage_id) for f in review.findings)
    for f in review.findings:
        row=f.model_dump(mode="json");r=f.requirement
        if f.component_id not in targets or f.component_id not in physical or f.source_page not in pages or (f.stage_id is not None and f.stage_id not in stage_map) or counts[(f.component_id,f.stage_id)]!=1:
            rejected.append({"finding":row,"reason":"Out-of-scope, duplicate or unsupported source location"});continue
        if f.status!="source_supported":
            if r is not None:rejected.append({"finding":row,"reason":"Unquantified finding must not supply a numeric requirement"})
            else:unquantified.append(row)
            continue
        dest=result.global_requirements if f.stage_id is None else stage_map[f.stage_id].requirements
        if r is None or r.id in ids or not r.id.strip() or r.component_id!=f.component_id or r.metric!="rotation_travel_rad" or r.minimum_rotation_rad is None or r.source_basis=="background" or r.source_page!=f.source_page or not source_location_match(r.source_location,f.source_location) or len(dest)>=(24 if f.stage_id is None else 20):
            rejected.append({"finding":row,"reason":"Invalid or ungrounded numeric rotation requirement"});continue
        consistency=angular_derivation_consistency(f.derivation,r.minimum_rotation_rad,f.stage_id)
        row["angular_derivation_audit"]=consistency
        if consistency["status"] in ("contradicted","ambiguous_scope","ambiguous_values"):
            rejected.append({"finding":row,"reason":"Angular derivation contradicts the numeric requirement or has unresolved scope","repairable_quantitative_scope":True});continue
        prior=max((q.minimum_rotation_rad for q in dest if q.component_id==f.component_id and q.metric=="rotation_travel_rad" and q.minimum_rotation_rad is not None and q.source_basis!="background"),default=0.)
        if r.minimum_rotation_rad<=prior:
            rejected.append({"finding":row,"reason":"Existing equal or stronger minimum preserved"});continue
        row["source_location_reconciliation"]={"match":source_location_match(r.source_location,f.source_location),"finding_location":f.source_location,"requirement_location":r.source_location,"source_page":r.source_page}
        dest.append(r);ids.add(r.id);accepted.append(row)
    return result,{"before":before,"after":quantitative_completeness(result,pages),"accepted":accepted,"rejected":rejected,"unquantified":unquantified,"scientific_certification":False}

def compare_source_contracts(first,second,pages):
    """Compare independent extraction claims, not their scientific truth."""
    def minima(c):
        out={}
        for r in c.global_requirements:
            if r.metric=="rotation_travel_rad" and r.minimum_rotation_rad is not None and r.source_page in pages and r.source_basis!="background":
                out[r.component_id]=max(out.get(r.component_id,0.),r.minimum_rotation_rad)
        return out
    a,b=minima(first),minima(second);disagreements=[]
    for cid in sorted(set(a)&set(b)):
        if abs(a[cid]-b[cid])>max(.02,.01*max(a[cid],b[cid])):
            disagreements.append({"code":"source_contract_extraction_disagreement","component_id":cid,"first_minimum_rad":a[cid],"second_minimum_rad":b[cid]})
    return disagreements

def reconcile_source_review(original,review,pages):
    """Select a source-reviewed revision with transparent coverage checks.
    No automatic maximum or stage-count-based rule establishes the truth.
    """
    revised=review.revised_contract
    old_ids={s.id for s in original.stages};new_ids={s.id for s in revised.stages}
    def keys(c):return {(s.id,r.component_id,r.metric) for s in c.stages for r in s.requirements}|{(None,r.component_id,r.metric) for r in c.global_requirements}
    missing=sorted(keys(original)-keys(revised),key=str)
    before=audit_source_contract(original,pages);after=audit_source_contract(revised,pages)
    differences=compare_source_contracts(original,revised,pages)
    allocation={r["component_id"]:r["stage_minimum_sum_rad"] for r in after.get("rotation_allocations",[])}
    # A changed numeric minimum needs auditable stage arithmetic, not merely a
    # second unsupported assertion. If unavailable, retain the uncertainty.
    unresolved=[d for d in differences if allocation.get(d["component_id"],0.)+max(.02,.01*d["second_minimum_rad"])<d["second_minimum_rad"]]
    typed_original=any(r.physical_expected for r in original.global_requirements+[r for s in original.stages for r in s.requirements])
    semantic_issues=[{"id":r.id,"issue":physical_source_issue(r)} for r in revised.global_requirements+[r for s in revised.stages for r in s.requirements] if typed_original and physical_source_issue(r)]
    old_actions={(r.id,r.component_id,r.action_family) for r in original.global_requirements+[r for s in original.stages for r in s.requirements] if r.physical_expected and r.action_family in PHYSICAL_ACTION_METRICS}
    new_actions={(r.id,r.component_id,r.action_family) for r in revised.global_requirements+[r for s in revised.stages for r in s.requirements] if r.physical_expected}
    missing_actions=sorted(old_actions-new_actions)
    lost_actor_evidence=[x.component_id for x in original.actor_dispositions if x.component_id not in {y.component_id for y in revised.actor_dispositions}]
    lost_unmodeled=[x.model_dump(mode="json") for x in original.unmodeled_mechanisms if x not in revised.unmodeled_mechanisms]
    valid=not (lost_actor_evidence or lost_unmodeled or old_ids-new_ids or missing or after["status"]=="review_required" or revised.kind!=original.kind or not review.review_notes or semantic_issues or missing_actions)
    selected=revised if valid else original
    allocation_unverified=any(x["code"]=="source_rotation_stage_allocation_unverified" for x in after["diagnostics"])
    status="source_review_unresolved" if not valid or unresolved or review.unresolved_questions or allocation_unverified else "source_review_reconciled"
    return selected,{"status":status,"before":before,"after":after,"extraction_disagreements":differences,"unresolved_numeric_disagreements":unresolved,
        "missing_stage_ids":sorted(old_ids-new_ids),"missing_requirement_keys":[list(x) for x in missing],"revision_selected":valid,
        "semantic_source_issues":semantic_issues,"missing_physical_actions":missing_actions,"lost_actor_evidence":lost_actor_evidence,"lost_unmodeled_mechanisms":lost_unmodeled,
        "review_notes":review.review_notes,"unresolved_questions":review.unresolved_questions,
        "note":"Source review with numerical and direction consistency checks; not independent scientific certification."}

def normalize_critic_status(value):
    # Normalize only known semantic equivalents; unknown statuses remain errors.
    if isinstance(value,str):
        return {"contradicted":"incorrect","satisfied":"matched","partial_match":"partial"}.get(value,value)
    return value

FindingStatus=Annotated[Literal["matched","partial","incorrect","unverifiable"],BeforeValidator(normalize_critic_status)]
CriticStatus=Annotated[Literal["matched","partial","incorrect","unverifiable","not_applicable"],BeforeValidator(normalize_critic_status)]

class BehavioralFinding(Strict):
    stage_id: str|None=None
    requirement_ids: list[str]=Field(default_factory=list,max_length=24)
    status: FindingStatus
    evidence: str
    suggested_fix: str

class BehavioralCritique(Strict):
    behavioral_status: CriticStatus
    findings: list[BehavioralFinding]=Field(default_factory=list,max_length=48)
    limitations: list[str]=Field(default_factory=list,max_length=24)

def _variation(frames,component,channel):
    if not frames:return None
    values=[f.get("components",{}).get(component) for f in frames]
    if any(v is None for v in values):return None
    ds=[channel_delta(values[0],v,channel) for v in values]
    if any(x is None or not math.isfinite(x) for x in ds):return None
    return max(ds)

def _rotation(frames,component):
    values=[f.get("components",{}).get(component) for f in frames]
    if len(values)<2 or any(v is None for v in values):return None
    steps=[channel_delta(a,b,"rotation") for a,b in zip(values,values[1:])]
    if any(x is None or not math.isfinite(x) for x in steps):return None
    # A step near pi is ambiguous/undersampled; cannot claim complete travel.
    if any(x>=math.pi*.9 for x in steps):return None
    return sum(steps)

def static_rotation_checks(contract,data,pages):
    """Compare declared local rotation command travel before compilation.
    Not a measured world trajectory; only simple, unambiguous base states.
    """
    if contract is None:return []
    states={v["id"]:v for v in data.get("state_variables",[])}
    rows=[]
    requirements=[(r,None,(0.,1.)) for r in contract.global_requirements]+[(r,s.id,s.phase_window) for s in contract.stages for r in s.requirements]
    for req,stage,window in requirements:
        if req.metric!="rotation_travel_rad" or req.minimum_rotation_rad is None:continue
        actors=[c for c in data.get("constraints",[]) if c["type"]=="driven_rotation" and c["target_component_id"]==req.component_id]
        row={"requirement_id":req.id,"stage_id":stage,"component_id":req.component_id,"required_minimum_rad":req.minimum_rotation_rad,
             "source_page":req.source_page,"source_basis":req.source_basis,"status":"unverifiable","actor_ids":[c["id"] for c in actors],"state_ids":[]}
        rows.append(row)
        if req.source_page not in pages or req.source_basis=="background" or window is None or len(actors)!=1:continue
        c=actors[0];p=c["params"];sid=p["state_var_id"];s=states.get(sid)
        row["state_ids"]=[sid]
        if s is None or s["unit"] not in ("rad","deg"):continue
        lo,hi=s["domain"];a,b=window
        if data.get("clock_mode","normalized_domain")=="normalized_domain":span=(hi-lo)*(b-a)
        elif not s["cyclic"]:
            rate=s["rate_per_second"];duration=data.get("duration_seconds",1)
            start=hi if rate<0 else lo
            value=lambda phase:max(lo,min(hi,start+rate*duration*phase))
            span=abs(value(b)-value(a))
        else:
            row["reason"]="cyclic_physical_time_wrap_requires_runtime_analysis";continue
        declared=abs(span*p.get("ratio",1))*(math.pi/180 if s["unit"]=="deg" else 1)
        row.update({"declared_local_command_span_rad":declared,"phase_window":window,"status":"contradicted" if declared+max(.02,.01*req.minimum_rotation_rad)<req.minimum_rotation_rad else "declared_span_sufficient",
                    "note":"Local commanded span only; ancestor motion, actual geometry and sampled world rotation still require verification."})
        if row["status"]=="contradicted":
            row.update(code="static_rotation_span_deficit",hint="Review source cycle and state domain, rate, ratio and associated event timing. Do not merely increase rotation without reconciling required stages.")
    return rows

def _quaternion(value):
    if value is None or len(value)!=4 or not all(math.isfinite(x) for x in value):return None
    n=math.hypot(*value)
    return tuple(x/n for x in value) if n>EPS else None

def _qmul(a,b):
    x,y,z,w=a;u,v,t,s=b
    return (w*u+x*s+y*t-z*v,w*v-x*t+y*s+z*u,w*t+x*v-y*u+z*s,w*s-x*u-y*v-z*t)

def _qinv(q):return (-q[0],-q[1],-q[2],q[3])

def _direction_samples(req,frames):
    """Signed travel about/along a justified axis. Reference-local means
    relative to reference position and orientation, not affine mesh scale."""
    if req.direction_axis is None or not req.direction_basis.strip() or direction_convention(req) is not None:return None
    norm=math.hypot(*req.direction_axis);axis=[x/norm for x in req.direction_axis]
    values=[]
    for f in frames:
        parts=f.get("components",{});c=parts.get(req.component_id)
        if c is None:return None
        ref=parts.get(req.direction_reference_component_id) if req.direction_reference_component_id else None
        if req.direction_reference_component_id and ref is None:return None
        if req.metric=="position_excursion":
            v=c.get("position")
            if v is None:return None
            if ref is not None:
                q=_quaternion(ref.get("quaternion"));p=ref.get("position")
                if q is None or p is None:return None
                v=_qmul(_qmul(_qinv(q),(*[x-y for x,y in zip(v,p)],0)),q)[:3]
            values.append(sum(x*y for x,y in zip(v,axis)))
        else:
            q=_quaternion(c.get("quaternion"))
            if q is None:return None
            if ref is not None:
                rq=_quaternion(ref.get("quaternion"))
                if rq is None:return None
                q=_qmul(_qinv(rq),q)
            values.append(q)
    if len(values)<2:return None
    steps=[]
    if req.metric=="position_excursion":steps=[b-a for a,b in zip(values,values[1:])]
    else:
        for a,b in zip(values,values[1:]):
            q=_quaternion(_qmul(b,_qinv(a)))
            if q is None:return None
            if q[3]<0:q=tuple(-x for x in q)
            n=math.hypot(*q[:3]);angle=2*math.atan2(n,q[3])
            if angle>=math.pi*.9:return None
            steps.append(angle*sum(x*y for x,y in zip(q[:3],axis))/n if n>EPS else 0.)
    return {"signed_net_travel":sum(steps),"positive_travel":sum(max(0,x) for x in steps),"negative_travel":sum(max(0,-x) for x in steps),
            "axis":axis,"reference_component_id":req.direction_reference_component_id,"direction_basis":req.direction_basis}

class ActorRequirementAddition(Strict):
    stage_id: str|None=None
    requirement: Requirement

class ActorCoveragePatch(Strict):
    actor_dispositions: list[ActorDisposition]=Field(default_factory=list,max_length=48)
    additions: list[ActorRequirementAddition]=Field(default_factory=list,max_length=96)
    unmodeled_mechanisms: list[UnmodeledMechanism]=Field(default_factory=list,max_length=48)

def component_mechanism_coverage(contract,plan,pages,data=None):
    """Every physical component is accounted for; absence is not evidence of motion.
    Static/appearance-only actors require an explicit source-located disposition.
    Unknown legacy actors are flagged for review rather than assumed active.
    """
    components=[c for c in plan.components if c.kind=="physical"]
    reqs=[] if contract is None else contract.global_requirements+[r for s in contract.stages for r in s.requirements]
    dispositions=[] if contract is None else contract.actor_dispositions
    data=data or {}
    rows=[];gaps=[]
    for c in components:
        rs=[r for r in reqs if r.component_id==c.id and r.source_page in pages and r.source_basis!="background"]
        families={r.action_family for r in rs if r.action_family in PHYSICAL_ACTION_METRICS and r.metric in PHYSICAL_ACTION_METRICS[r.action_family] and r.physical_expected.strip()}
        # Legacy physical metrics may identify a real action even without new metadata.
        legacy=any(r.metric in ("position_excursion","rotation_travel_rad","deformation_change") and r.action_family=="unspecified" for r in rs)
        declarations=[x for x in dispositions if x.component_id==c.id and x.source_page in pages]
        disp=declarations[0] if len(declarations)==1 else None
        actors=[x for x in data.get("constraints",[]) if x.get("target_component_id")==c.id and set(signature(x))&{"position","rotation","scale","geometry.position"}]
        required=set(disp.action_families)-{"appearance"} if disp else set()
        status="covered" if families or legacy else "unclassified"
        missing=sorted(required-families)
        if len(declarations)>1:status="conflicting_dispositions"
        elif disp and disp.status=="static":
            status="static_source_disposition" if not (families or legacy or actors or required) else "conflicting_static_disposition"
        elif disp and disp.status=="active":
            if missing or (not families and not legacy and set(disp.action_families)!={"appearance"}):status="active_omitted"
            elif not families and not legacy and set(disp.action_families)=={"appearance"}:
                status="appearance_source_disposition" if any(r.action_family=="appearance" for r in rs) else "active_omitted"
        elif not families and not legacy:status="active_omitted" if actors else "unclassified"
        row={"component_id":c.id,"function":c.function,"source_basis":c.source_basis,"status":status,"physical_requirement_ids":[r.id for r in rs if r.action_family in families or r.metric in ("position_excursion","rotation_travel_rad","deformation_change")],"covered_families":sorted(families),"missing_families":missing,"disposition":disp.model_dump(mode="json") if disp else None,"actor_ids":[x["id"] for x in actors]}
        rows.append(row)
        if status not in ("covered","static_source_disposition","appearance_source_disposition"):
            gaps.append({"code":"unverified_blueprint_actor_omitted_from_source_contract",**row})
    unmodeled=[] if contract is None else [m.model_dump(mode="json") for m in contract.unmodeled_mechanisms]
    unknown_targets=sorted({r.component_id for r in reqs if r.component_id not in {c.id for c in components}})
    return {"components":rows,"diagnostics":gaps,"unmodeled_mechanisms":unmodeled,"unknown_requirement_targets":unknown_targets,
            "gap_count":len(gaps)+len(unmodeled)+len(unknown_targets),
            "complete":contract is not None and not (gaps or unmodeled or unknown_targets),
            "note":"Source-located classifications are reviewable hypotheses, not proof that all physical mechanisms in the source are represented."}

def merge_actor_coverage(contract,plan,patch,pages):
    """Add only scoped requirements/dispositions; retain every accepted requirement."""
    before=component_mechanism_coverage(contract,plan,pages)
    allowed={x["component_id"] for x in before["diagnostics"]}
    result=contract.model_copy(deep=True);accepted=[];rejected=[]
    old_reqs=contract.global_requirements+[r for s in contract.stages for r in s.requirements]
    ids={r.id for r in old_reqs};stages={s.id:s for s in result.stages}
    counts=Counter(x.component_id for x in patch.actor_dispositions)
    for item in patch.actor_dispositions:
        if item.component_id not in allowed or item.source_page not in pages or counts[item.component_id]!=1 or (item.status=="static" and item.action_families):
            rejected.append({"component_id":item.component_id,"reason":"Invalid or out-of-scope actor disposition"});continue
        result.actor_dispositions=[x for x in result.actor_dispositions if x.component_id!=item.component_id]+[item]
        accepted.append({"component_id":item.component_id,"operation":"disposition"})
    counts=Counter(x.requirement.id for x in patch.additions)
    for item in patch.additions:
        q=item.requirement
        # Already covered actors can need an additional missing mechanism only
        # when their disposition/requirement audit identified a gap.
        dest=result.global_requirements if item.stage_id is None else stages[item.stage_id].requirements if item.stage_id in stages else None
        limit=24 if item.stage_id is None else 20
        if q.component_id not in allowed or q.id in ids or counts[q.id]!=1 or q.source_page not in pages or q.source_basis=="background" or physical_source_issue(q) or dest is None or len(dest)>=limit or not q.id.strip():
            rejected.append({"id":q.id,"reason":"Invalid, duplicate or out-of-scope addition"});continue
        dest.append(q);ids.add(q.id);accepted.append({"id":q.id,"operation":"add_requirement","stage_id":item.stage_id})
    # Preserve previous unmodeled source claims; do not erase an omission
    # merely to improve the coverage score. They remain reviewable evidence.
    for m in patch.unmodeled_mechanisms:
        if m.source_page in pages and m not in result.unmodeled_mechanisms and len(result.unmodeled_mechanisms)<48:
            result.unmodeled_mechanisms.append(m)
    result=SourceProcess.model_validate(result.model_dump(mode="json"))
    return result,{"before":before,"after":component_mechanism_coverage(result,plan,pages),"accepted":accepted,"rejected":rejected}

def local_deformation_evidence(frames,component):
    """Distances invariant under rigid translation and rotation, plus local scale.
    No closed-mesh volume assumption. Missing legacy evidence stays unknown.
    """
    if len(frames)<2:return {"shape_distance_change":None,"local_scale_change":None,"vertex_excursion":None,"extent_change":None,"shape_changed":None}
    values=[f.get("components",{}).get(component,{}) for f in frames]
    def maximum(key):
        series=[v.get(key) for v in values]
        if any(not isinstance(v,list) or not v for v in series) or len({len(v) for v in series})!=1:return None
        try:return max(abs(x-y) for v in series for x,y in zip(series[0],v))
        except (TypeError,ValueError):return None
    distance=maximum("local_shape_distances")
    scale=maximum("local_scale")
    extent_series=[v.get("local_shape_extents") for v in values]
    extents=None
    if all(isinstance(v,list) and v for v in extent_series) and len({len(v) for v in extent_series})==1:
        try:extents=max(abs(x-y) for v in extent_series for a,b in zip(extent_series[0],v) for x,y in zip(a,b))
        except (TypeError,ValueError):pass
    raw=_variation(frames,component,"geometry.position")
    # Relative tolerance for Float32 distance sampling; local scale is dimensionless.
    base=values[0].get("local_shape_distances") or []
    tolerance=max(EPS, max(base,default=0.)*1e-6)
    changed=(distance is not None and distance>tolerance) or (scale is not None and scale>EPS)
    # Unmeasured vertex deformation cannot be certified by a constant scale.
    known=changed or (distance is not None) or (scale is not None and raw is None)
    return {"shape_distance_change":distance,"local_scale_change":scale,"vertex_excursion":raw,"extent_change":extents,
            "shape_changed":bool(changed) if known else None,"distance_tolerance":tolerance}

def semantic_mechanism_checks(contract,data,frames,pages,legacy_inference=False,strict_deformation=False):
    """Source-linked mechanism coverage. No domain-specific component rules.

    Legacy prose inference is advisory and explicit; typed contracts are
    preferred. Numeric small-motion flags are review cues, not universal limits.
    """
    if contract is None:return []
    constraints=data.get("constraints",[]);events=data.get("events",[])
    rows=[]
    for stage,req in [(None,r) for r in contract.global_requirements]+[(s,r) for s in contract.stages for r in s.requirements]:
        if req.source_page not in pages or req.source_basis=="background":continue
        family=req.action_family;basis="typed_source_requirement"
        if legacy_inference and family in ("appearance","unspecified") and (hint:=illustration_action_hint(req)):
            family=hint;basis="illustration_convention_physical_action_review_required"
        if family=="unspecified" and legacy_inference and req.metric in ("event_active","event_inactive","visibility_change","material_change"):
            # Generic action words, never component names or subject IDs.
            words=req.expected.lower()
            if re.search(r"\b(contract(?:s|ion|ing)?|expand(?:s|ing)?|expansion|deform(?:ation|s|ing)?|compress(?:ion|es|ing)?)\b",words):family="deformation"
            elif re.search(r"\b(open(?:s|ing)?|clos(?:e|es|ing|ure)|shut(?:s|ting)?)\b",words):family="articulation"
            elif re.search(r"\b(flow(?:s|ing)?|transport(?:s|ed|ing)?|circulat(?:es|ion|ing)|eject(?:s|ion|ing)?)\b",words):family="transport"
            basis="legacy_prose_inference_review_required"
        if family not in ("deformation","articulation","transport","translation","rotation"):continue
        c=req.component_id
        actors=[a for a in constraints+events if a.get("target_component_id")==c]
        def compatible(a):
            if a not in constraints and not (a.get("effect")=="custom_property" and a.get("effect_params",{}).get("easing")=="smoothstep_pulse"):return False
            ch=set(signature(a));kind=a.get("type",a.get("effect"))
            if family=="deformation":return bool(ch&{"scale","geometry.position"})
            if family=="articulation":return bool(ch&{"rotation","position","geometry.position"}) and kind!="directed_transport"
            if family=="transport":return kind=="directed_transport"
            if family=="translation":return "position" in ch
            return "rotation" in ch
        matched=[a for a in actors if compatible(a)]
        row={"requirement_id":req.id,"stage_id":stage.id if stage else None,"target_component_id":c,"action_family":family,
             "classification_basis":basis,"physical_expected":req.physical_expected,"illustration_convention":req.illustration_convention,"source_page":req.source_page,"source_location":req.source_location,"expected":req.expected,
             "actor_ids":[a["id"] for a in actors],"compatible_actor_ids":[a["id"] for a in matched],
             "state_ids":sorted({v for a in actors for v in [a.get("state_var_id"),a.get("params",{}).get("state_var_id"),*a.get("params",{}).get("inputs",[])] if v}),
             "status":"unverifiable","diagnostics":[]}
        if not matched:
            row["diagnostics"].append("missing_required_behavior_primitive")
            row["diagnostics"].append("unimplemented_source_mechanism")
            if actors:row["diagnostics"].append("semantic_primitive_mismatch")
        else:
            channels=set().union(*(set(signature(a)) for a in matched))
            selected=[f for f in frames if stage is None or (stage.phase_window is not None and stage.phase_window[0]-1e-9<=f["progress"]<=stage.phase_window[1]+1e-9)]
            # A sustained open or closed posture may legitimately be stationary.
            # Compare full-cycle excursion separately; do not invent a required
            # movement inside every stage or call a small movement incorrect.
            all_motion={ch:_variation(frames,c,ch) for ch in channels if ch in ("position","rotation","scale","geometry.position")}
            row["cycle_channel_excursions"]=all_motion
            row["stage_channel_excursions"]={ch:_variation(selected,c,ch) for ch in all_motion}
            measured=[v for v in all_motion.values() if v is not None]
            if family=="deformation" and strict_deformation:
                evidence=local_deformation_evidence(frames,c)
                row["local_deformation_evidence"]=evidence
                row["stage_local_deformation_evidence"]=local_deformation_evidence(selected,c)
                if evidence["shape_changed"] is None:measured=[]
                elif not evidence["shape_changed"]:
                    measured=[0.]
                    if evidence["vertex_excursion"] is not None and evidence["vertex_excursion"]>EPS:row["diagnostics"].append("rigid_vertex_motion_not_deformation")
                else:measured=[max(evidence["shape_distance_change"] or 0.,evidence["local_scale_change"] or 0.)]
            if not measured:row["diagnostics"].append("mechanism_motion_unmeasured")
            elif max(measured)<=EPS:row["diagnostics"].append("unimplemented_source_mechanism")
            else:
                row["status"]="primitive_and_nonzero_cycle_motion_observed"
                if all_motion.get("rotation") is not None and 0<all_motion["rotation"]<math.radians(5):
                    row["diagnostics"].append("small_rotation_review")
                scale=all_motion.get("scale")
                if scale is not None and 0<scale<.05:row["diagnostics"].append("small_scale_change_review")
        row["note"]="Mechanism evidence is not proof of correct direction, timing, posture, flow continuity, or scientific accuracy; small-motion thresholds are advisory."
        rows.append(row)
    return rows

def evaluate_process(contract,data,frames,causal,pages,source_review=None,semantic_review=False,plan=None,strict_deformation=False):
    """Check real sampled channels in independently specified phase windows."""
    if contract is None:return {"behavioral_status":"unverifiable","reason":"source_process_contract_unavailable","checks":[],**({"component_mechanism_coverage":component_mechanism_coverage(None,plan,pages,data)} if plan is not None else {})}
    phases=[f.get("progress") for f in frames]
    complete=len(phases)==81 and all(isinstance(x,(int,float)) and abs(x-i/80)<1e-6 for i,x in enumerate(phases))
    actors=data.get("constraints",[])+data.get("events",[])
    flags=causal.get("diagnostics",[])
    hard_flags={"blocked_by_ownership_inversion","unresolved_dependency_preview","stationary_constrained_component","negligible_motion_propagation","low_guide_axis_projection","blocked_transform_propagation","zero_excursion_driver_anchor"}
    blocking=[x for x in flags if x.get("code") in hard_flags]
    checks=[];stage_rows=[]
    contract_audit=audit_source_contract(contract,pages)
    source_review_status=(source_review or {}).get("status","not_supplied")
    def check(req,selected,stage_id,window=None):
        c=req.component_id;metric=req.metric
        related=[a for a in actors if a["target_component_id"]==c]
        row={"requirement_id":req.id,"stage_id":stage_id,"component_id":c,"metric":metric,"expected":req.expected,
             "source_page":req.source_page,"source_location":req.source_location,"source_basis":req.source_basis,
             "status":"unverifiable","samples":len(selected),"actor_ids":[a["id"] for a in related],
             "state_ids":sorted({v for a in related for v in [a.get("state_var_id"),a.get("params",{}).get("state_var_id")] if v})}
        checks.append(row)
        instant=req.metric in ("event_active","event_inactive") and req.event_observation=="at_least_once"
        if req.source_page not in pages or req.source_basis=="background" or len(selected)<(1 if instant else 2):return row
        row["observed_phase_range"]=[selected[0]["progress"],selected[-1]["progress"]]
        def check_direction():
            if req.expected_direction=="any":return
            observed=_direction_samples(req,selected);row["expected_direction"]=req.expected_direction;row["direction_measurement"]=observed
            issue=direction_convention(req)
            if issue:row["direction_convention_diagnostic"]=issue
            if observed is None:
                if row["status"]!="contradicted":row["status"]="unverifiable"
                row["direction_status"]="unverifiable";return
            wanted=observed["positive_travel"] if req.expected_direction=="positive" else observed["negative_travel"]
            opposed=observed["negative_travel"] if req.expected_direction=="positive" else observed["positive_travel"]
            # Permit tiny numerical drift, not substantial reverse travel.
            good=wanted>EPS and opposed<=max(EPS,.01*wanted)
            row["direction_status"]="supported_by_samples" if good else "contradicted"
            if not good:row["status"]="contradicted";row["code"]="stage_direction_mismatch"
        if metric in ("event_active","event_inactive"):
            events=[e for e in data.get("events",[]) if e["target_component_id"]==c and (req.event_effect is None or e.get("effect")==req.event_effect)]
            if len(events)!=1:row["reason"]="missing_or_ambiguous_event_mapping";return row
            e=events[0];eid=e["id"];wanted=metric=="event_active"
            # A transition may belong to either adjacent stage. Sustained
            # conditions use strict actual window interiors (not [1:-1],
            # which incorrectly drops samples when a boundary is off-grid).
            interior=[f for f in selected if window is None or window[0]+1e-9<f["progress"]<window[1]-1e-9]
            evaluated=selected if instant else interior
            samples=[f.get("events",{}).get(eid,{}).get("active") for f in evaluated]
            row.update({"event_id":eid,"active_samples":sum(v is True for v in samples),
                        "interior_samples":len(interior),"evaluated_samples":len(evaluated),
                        "event_observation":req.event_observation,
                        "event_sampling":"closed_window" if instant else "strict_interior" if window is not None else "full_trace",
                        "matching_phases":[f["progress"] for f,v in zip(evaluated,samples) if v is wanted],
                        "boundary_matching_phases":[f["progress"] for f,v in zip(evaluated,samples) if v is wanted and window is not None and any(abs(f["progress"]-p)<=1e-9 for p in window)]})
            if not samples or any(v is None for v in samples):return row
            satisfied=any(v==wanted for v in samples) if instant else all(v==wanted for v in samples)
            if not satisfied:row["status"]="contradicted";return row
            # Compare a matching sample in the required phase against the
            # nearest opposite condition. Evidence outside that phase alone
            # cannot establish the requested observable effect.
            matching=[f for f,v in zip(evaluated,samples) if v is wanted]
            opposite=[f for f in frames if f.get("events",{}).get(eid,{}).get("active") is (not wanted)]
            on=[];off=[]
            if matching and opposite:
                a=matching[0];b=min(opposite,key=lambda f:abs(f["progress"]-a["progress"]))
                on,off=([a],[b]) if wanted else ([b],[a])
            changes=[]
            if on and off:
                for ch in signature(e):
                    a=on[0].get("components",{}).get(c);b=off[0].get("components",{}).get(c)
                    if a is not None and b is not None:
                        v=channel_delta(a,b,ch)
                        if v is not None:changes.append(v)
            row["observed_effect_change"]=max(changes) if changes else None
            if not changes or max(changes)<=EPS:row["reason"]="event_condition_observed_but_effect_not_established";return row
            row["status"]="supported_by_samples";return row
        if metric=="rotation_travel_rad":
            v=_rotation(selected,c)
            row["observed_rotation_travel_rad"]=v
            row["required_minimum_rad"]=req.minimum_rotation_rad
            if v is None or req.minimum_rotation_rad is None:return row
            row["status"]="supported_by_samples" if v+max(.02,.01*req.minimum_rotation_rad)>=req.minimum_rotation_rad else "contradicted"
            check_direction()
            return row
        ch={"position_excursion":"position","material_change":"material","deformation_change":"geometry.position","visibility_change":"visible"}[metric]
        v=_variation(selected,c,ch)
        if req.metric=="deformation_change" and strict_deformation:
            evidence=local_deformation_evidence(selected,c);row["local_deformation_evidence"]=evidence
            if evidence["shape_changed"] is None:v=None
            elif not evidence["shape_changed"]:v=0.
            else:v=max(evidence["shape_distance_change"] or 0.,evidence["local_scale_change"] or 0.)
        elif req.metric=="deformation_change":
            scale_change=_variation(selected,c,"scale")
            row["observed_scale_change"]=scale_change
            if scale_change is not None:v=max(v or 0.,scale_change)
        row["observed_excursion"]=v
        if v is None:return row
        # A position sample must be meaningful, not just nonzero floating-point jitter.
        motion_bad=any(x.get("target_component_id")==c and x.get("code") in ("stationary_constrained_component","negligible_motion_propagation") for x in blocking)
        row["status"]="contradicted" if v<=EPS or (ch=="position" and motion_bad) else "supported_by_samples"
        if ch=="position" and stage_id is not None:
            global_excursion=_variation(frames,c,ch)
            row["global_excursion"]=global_excursion
            row["stage_to_global_excursion_ratio"]=v/global_excursion if global_excursion is not None and global_excursion>EPS else None
            # Advisory scale-free comparison for stages explicitly requiring
            # movement; an actual tiny required stroke may be legitimate.
            if row["stage_to_global_excursion_ratio"] is not None and row["stage_to_global_excursion_ratio"]<.01:
                row.update(status="contradicted",code="negligible_stage_motion",threshold=.01,
                    note="Stage excursion is below 1% of global excursion; review intended small motion before accepting or repairing.")
        if ch=="position":check_direction()
        return row
    for req in contract.global_requirements:check(req,frames,None)
    for stage in contract.stages:
        selected=[] if stage.phase_window is None else [f for f in frames if stage.phase_window[0]-1e-9<=f["progress"]<=stage.phase_window[1]+1e-9]
        ss=[check(req,selected,stage.id,stage.phase_window) for req in stage.requirements]
        status="contradicted" if any(x["status"]=="contradicted" for x in ss) else "supported_by_samples" if ss and all(x["status"]=="supported_by_samples" for x in ss) else "unverifiable"
        if stage.source_page not in pages or not stage.mapping_basis.strip():status="unverifiable"
        stage_rows.append({"stage_id":stage.id,"title":stage.title,"phase_window":stage.phase_window,"status":status,"requirement_ids":[x["requirement_id"] for x in ss]})
    semantic=semantic_mechanism_checks(contract,data,frames,pages,legacy_inference=semantic_review,strict_deformation=strict_deformation)
    if semantic_review:
        gaps={r["requirement_id"]:r for r in semantic if r["diagnostics"]}
        for check_row in checks:
            finding=gaps.get(check_row["requirement_id"])
            if finding and any(d in finding["diagnostics"] for d in ("missing_required_behavior_primitive","unimplemented_source_mechanism","mechanism_motion_unmeasured")):
                if check_row["status"]!="contradicted":check_row["status"]="unverifiable"
                check_row["semantic_mechanism_diagnostics"]=finding["diagnostics"]
        for stage_row in stage_rows:
            if stage_row["status"]=="supported_by_samples" and any(x["stage_id"]==stage_row["stage_id"] and x["status"]!="supported_by_samples" for x in checks):stage_row["status"]="unverifiable"
    windows=[s.phase_window for s in contract.stages]
    ordered_full=bool(windows) and all(w is not None for w in windows) and abs(windows[0][0])<1e-6 and abs(windows[-1][1]-1)<1e-6 and all(abs(a[1]-b[0])<1e-6 for a,b in zip(windows,windows[1:]))
    unique=len({x["requirement_id"] for x in checks})==len(checks) and len({x["stage_id"] for x in stage_rows})==len(stage_rows)
    if contract.kind=="static":status="not_applicable" if not blocking else "unverifiable"
    elif blocking or any(x["status"]=="contradicted" for x in checks):status="incorrect"
    elif contract_audit["status"]=="review_required" or source_review_status=="source_review_unresolved" or (source_review or {}).get("item_repair_incomplete"):status="unverifiable"
    elif complete and unique and checks and all(x["status"]=="supported_by_samples" for x in checks) and ((contract.kind=="staged" and ordered_full and all(x["status"]=="supported_by_samples" for x in stage_rows)) or contract.kind=="continuous"):status="sampled_requirements_supported"
    else:status="unverifiable"
    quantitative=quantitative_completeness(contract,pages)
    if semantic_review and any(x["code"]=="cumulative_rotation_unquantified" for x in quantitative["diagnostics"]) and status!="incorrect":status="unverifiable"
    actor_coverage=component_mechanism_coverage(contract,plan,pages,data) if plan is not None else None
    if actor_coverage is not None and not actor_coverage["complete"] and status not in ("incorrect",):status="unverifiable"
    return {"behavioral_status":status,"quantitative_completeness":quantitative,"semantic_mechanism_checks":semantic,**({"component_mechanism_coverage":actor_coverage} if actor_coverage is not None else {}),"complete_81_phase_scan":complete,"ordered_full_stage_windows":ordered_full,"unique_requirement_ids":unique,"checks":checks,"stages":stage_rows,"causal_blockers":blocking,
            "source_contract_kind":contract.kind,"source_contract_audit":contract_audit,"source_review_status":source_review_status,"note":"Source-extracted requirements are hypotheses; measured coverage does not establish complete scientific accuracy. Event activation is not equivalent to a mechanical action; requirements must identify the intended channel."}

def combine_review(structural,coverage,critic):
    """Keep structural and behavioral verdicts distinct; never reject rendering."""
    verdict=coverage.get("behavioral_status","unverifiable")
    claim=critic.behavioral_status if critic else "unverifiable"
    supported=verdict=="sampled_requirements_supported"
    status="incorrect" if verdict=="incorrect" or claim=="incorrect" else "not_applicable" if verdict=="not_applicable" and claim=="not_applicable" else "matched" if supported and claim=="matched" else "partial" if claim in ("partial","matched") and verdict!="unverifiable" else "unverifiable"
    return {"structural_status":structural,"behavioral_status":status,"critic_claim":claim,"sampled_process_status":verdict,"source_process_coverage":coverage,
            "behavioral_critique":critic.model_dump(mode="json") if critic else None,
            "scientific_verification":"not_performed","rendering_blocked":False}
