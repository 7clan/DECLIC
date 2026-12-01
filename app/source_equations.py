"""Source-grounded proportional equations on measured scene quantities.

No subject taxonomy, executable source strings, or fitted per-component gains.
The common multiplier is a visual normalization, not a physical-unit solver.
"""
import math
import copy
from collections import Counter
from pydantic import ValidationError
from typing import Literal
from pydantic import Field,model_validator
from .structural_scene3d import Strict,Vec

class EquationTerm(Strict):
    component_id: str
    quantity: Literal["length_change","projected_displacement","anchor_distance_change"]
    numerator: int=Field(ge=-1000000,le=1000000)
    denominator: int=Field(gt=0,le=1000000)
    axis_index: Literal[0,1,2]|None=None
    direction_axis: Vec|None=None
    anchor_ids: list[str]=Field(default_factory=list,max_length=2)
    @model_validator(mode="after")
    def binding(self):
        if self.quantity=="length_change" and (self.axis_index is None or self.anchor_ids or self.direction_axis is not None):raise ValueError("Length change requires one local axis")
        if self.quantity=="projected_displacement" and (self.direction_axis is None or math.hypot(*self.direction_axis)<=1e-12 or len(self.anchor_ids)>1 or self.axis_index is not None):raise ValueError("Displacement requires a nonzero world axis and optional owned anchor")
        if self.quantity=="anchor_distance_change" and (len(set(self.anchor_ids))!=2 or self.axis_index is not None or self.direction_axis is not None):raise ValueError("Distance change requires two distinct anchors")
        return self

class RatioEquation(Strict):
    id: str
    source_page: int
    source_location: str=Field(min_length=1,max_length=300)
    formula: str=Field(min_length=1,max_length=1000)
    common_factor: str=Field(min_length=1,max_length=300)
    phase_window: tuple[float,float]=(0.,1.)
    factor_direction: Literal["positive","negative","either"]="either"
    terms: list[EquationTerm]=Field(min_length=2,max_length=24)
    @model_validator(mode="after")
    def valid_group(self):
        if not 0<=self.phase_window[0]<self.phase_window[1]<=1:raise ValueError("Invalid equation phase window")
        if not any(t.numerator for t in self.terms):raise ValueError("Nonzero coefficient required")
        if len({t.component_id for t in self.terms})<2:raise ValueError("Cross-component ratio requires distinct components")
        if len({t.quantity for t in self.terms})!=1:raise ValueError("Use the same measured quantity kind for each term")
        if len({(t.component_id,t.axis_index,tuple(t.anchor_ids),t.direction_axis) for t in self.terms})!=len(self.terms):raise ValueError("Duplicate observable")
        return self

class GoverningFormula(Strict):
    source_page: int
    source_location: str=Field(min_length=1,max_length=300)
    formula: str=Field(min_length=1,max_length=1000)
    verification: Literal["ratio_group","not_observable","not_implemented"]
    ratio_group_id: str|None=None
    explanation: str=Field(min_length=1,max_length=500)

class SourceQuantityTerm(Strict):
    term_index: int=Field(ge=0,lt=24)
    component_id: str
    source_variable: str=Field(min_length=1,max_length=200)
    source_quantity: Literal["length_change","projected_displacement","anchor_distance_change","angular_displacement","volume","mass","pressure","temperature","dimensionless_ratio","other","unknown"]
    mapping_explanation: str=Field(min_length=1,max_length=500)

class EquationQuantityFinding(Strict):
    ratio_id: str
    source_page: int
    source_location: str=Field(min_length=1,max_length=300)
    mapping_supported: bool
    reason: str=Field(min_length=1,max_length=1000)
    terms: list[SourceQuantityTerm]=Field(default_factory=list,max_length=24)

class EquationQuantityReview(Strict):
    findings: list[EquationQuantityFinding]=Field(default_factory=list,max_length=24)

class EquationContract(Strict):
    status: Literal["proportional_equations","no_applicable_proportional_equations","uncertain"]
    ratios: list[RatioEquation]=Field(default_factory=list,max_length=24)
    formulas: list[GoverningFormula]=Field(default_factory=list,max_length=48)
    limitations: list[str]=Field(default_factory=list,max_length=24)
    unresolved_items: list[dict]=Field(default_factory=list)
    quantity_review: EquationQuantityReview|None=None
    @model_validator(mode="after")
    def coherent(self):
        ids={g.id for g in self.ratios}
        if len(ids)!=len(self.ratios):raise ValueError("Duplicate equation ID")
        if bool(ids)!=(self.status=="proportional_equations"):raise ValueError("Ratio groups and status disagree")
        if any(f.verification=="ratio_group" and f.ratio_group_id not in ids for f in self.formulas):raise ValueError("Unknown ratio group reference")
        return self

class EquationItemEdit(Strict):
    repair_key: str
    item: dict
    additional_ratios: list[RatioEquation]=Field(default_factory=list,max_length=24)

class EquationItemPatch(Strict):
    edits: list[EquationItemEdit]=Field(default_factory=list,max_length=72)

def quantity_compatibility(group,review):
    """Review source variables independently of available geometry channels.
    This is evidence-bound compatibility, not a general symbolic/unit solver."""
    if review is None:return {"status":"legacy_not_reviewed","reasons":[]}
    matches=[f for f in review.findings if f.ratio_id==group.id]
    reasons=[]
    if len(matches)!=1:return {"status":"unverified","reasons":["Missing or duplicate source quantity finding"]}
    finding=matches[0]
    if finding.source_page!=group.source_page or finding.source_location!=group.source_location:reasons.append("Source identity mismatch")
    if not finding.mapping_supported:reasons.append("Independent source review did not support mapping")
    by_index={t.term_index:t for t in finding.terms}
    if len(by_index)!=len(finding.terms) or set(by_index)!=set(range(len(group.terms))):reasons.append("Source term coverage incomplete or duplicated")
    for i,t in enumerate(group.terms):
        f=by_index.get(i)
        if f is None:continue
        if f.component_id!=t.component_id:reasons.append("Component identity mismatch at term "+str(i))
        if f.source_quantity!=t.quantity:reasons.append("Noncommensurate or unsupported physical quantity at term "+str(i)+": "+f.source_quantity+" versus "+t.quantity)
    return {"status":"compatible_mapping_reviewed" if not reasons else "unverified","reasons":reasons,"finding":finding.model_dump(mode="json"),"scientific_certification":False}

def measurement_binding_inventory(rest_frames,anchors,data=None,frames=None):
    """Known channels and same-owner anchors; actual samples distinguish capability from evidence."""
    data=data or {}
    # Never advertise geometry bounds as mass, pressure, volume or temperature.
    sample_rows=list(frames) if frames is not None else None
    by_id={}
    deformed={a.get("target_component_id") for a in data.get("constraints",[])+data.get("events",[]) if a.get("type")=="spatial_expression"}
    rest={f["id"]:f for f in rest_frames}
    component_ids=set(rest)
    if sample_rows is not None:
        component_ids.update(cid for row in sample_rows for cid in row.get("components",{}))
    for cid in sorted(component_ids):
        bounds=rest.get(cid,{}).get("local_bounds")
        def channel_available(channel):
            return sample_rows is None or (bool(sample_rows) and all(isinstance(r.get("components",{}).get(cid,{}).get(channel),(list,tuple)) and len(r["components"][cid][channel])==3 for r in sample_rows))
        axes=[i for i in range(3) if bounds and bounds["max"][i]-bounds["min"][i]>1e-12 and cid not in deformed and channel_available("scale")]
        owned=sorted({a["id"] for a in anchors if a["component_id"]==cid and (sample_rows is None or (bool(sample_rows) and all(a["id"] in r.get("anchor_positions",{}) for r in sample_rows)))})
        by_id[cid]={"component_id":cid,"projected_displacement_origin":channel_available("position"),"length_change_axes":axes,"owned_anchor_ids":owned,"anchor_distance_change_available":len(owned)>=2}
    return {"basis":"measured_samples" if frames is not None else "rest_geometry_and_declared_anchors_only","components":by_id,
            "rules":"Length change uses local bound extent times sampled scale, not mesh deformation. Projected displacement uses world component origin or one owned anchor. Anchor distance change requires two distinct anchors on the SAME component. Availability is not physical equivalence. Mass, pressure, entropy, temperature and volume are not these channels; do not relabel them as a length."}

def equation_binding_errors(group,inventory):
    """Check binding availability, not the scientific validity of the formula."""
    issues=[]
    for i,t in enumerate(group.terms):
        c=inventory["components"].get(t.component_id)
        reason=None
        if c is None:reason="Unknown component or missing rest frame"
        elif t.quantity=="length_change" and t.axis_index not in c["length_change_axes"]:reason="Unsupported local length axis or scale channel"
        elif any(a not in c["owned_anchor_ids"] for a in t.anchor_ids):reason="Anchor is absent, unmeasured or not owned by this component"
        elif t.quantity=="projected_displacement" and not t.anchor_ids and not c["projected_displacement_origin"]:reason="Component origin position is not measured"
        elif t.quantity=="anchor_distance_change" and not c["anchor_distance_change_available"]:reason="Two distinct measured owned anchors are required"
        if reason:issues.append({"term_index":i,"component_id":t.component_id,"quantity":t.quantity,"anchor_ids":t.anchor_ids,"reason":reason})
    return issues

def parse_equation_items(raw,inventory=None):
    """Keep valid equation siblings and archive exact errors for unresolved items."""
    if raw is None:return None,{"pending":[],"valid":[],"complete":True}
    pending=[];valid=[];ratios=[];formulas=[]
    def failure(key,kind,item,error,index=None):
        pending.append({"repair_key":key,"kind":kind,"index":index,"raw":copy.deepcopy(item),"status":"unverified",
                        "errors":error.errors(include_url=False,include_context=False,include_input=False) if isinstance(error,ValidationError) else [{"msg":str(error)}]})
    if not isinstance(raw,dict):
        failure("envelope","envelope",raw,ValueError("Expected EquationContract object"))
        return EquationContract(status="uncertain",unresolved_items=pending),{"pending":pending,"valid":valid,"complete":False}
    groups=raw.get("ratios",[]);fs=raw.get("formulas",[])
    for field,rows,budget in (("ratios",groups,24),("formulas",fs,48)):
        if not isinstance(rows,list) or len(rows)>budget:
            failure(field,"envelope",rows,ValueError("Invalid list or item budget"))
            if field=="ratios":groups=[]
            else:fs=[]
    counts=Counter(g.get("id") for g in groups if isinstance(g,dict) and isinstance(g.get("id"),str))
    for i,g in enumerate(groups):
        gid=g.get("id") if isinstance(g,dict) else None
        key=f"ratios/{i}:{gid}"
        try:
            item=RatioEquation.model_validate(g)
            if not item.id.strip() or counts[item.id]!=1:raise ValueError("Ratio group ID must be nonblank and unique")
            if inventory is not None:
                issues=equation_binding_errors(item,inventory)
                if issues:raise ValueError("Unavailable measurement bindings: "+str(issues))
            ratios.append(item);valid.append({"repair_key":key,"kind":"ratio","index":i,"raw":copy.deepcopy(g)})
        except (ValueError,TypeError) as error:failure(key,"ratio",g,error,i)
    ids={r.id for r in ratios}
    for i,f in enumerate(fs):
        # Formula schema has no ID. The immutable list slot and locked source
        # location/formula text identify it across targeted repairs.
        key=f"formulas/{i}"
        try:
            item=GoverningFormula.model_validate(f)
            if item.verification=="ratio_group" and item.ratio_group_id not in ids:raise ValueError("Unknown or missing ratio group reference")
            formulas.append(item);valid.append({"repair_key":key,"kind":"formula","index":i,"raw":copy.deepcopy(f)})
        except (ValueError,TypeError) as error:failure(key,"formula",f,error,i)
    original_status=raw.get("status")
    if original_status not in ("proportional_equations","no_applicable_proportional_equations","uncertain"):
        failure("status","envelope",original_status,ValueError("Invalid extraction status"))
    if original_status=="proportional_equations" and not ratios and not pending:
        failure("status","envelope",original_status,ValueError("No valid proportional ratio group supplied"))
    if original_status=="no_applicable_proportional_equations" and ratios:
        failure("status","envelope",original_status,ValueError("Non-applicable status contradicts extracted ratios"))
    limitations=raw.get("limitations",[])
    if not isinstance(limitations,list) or len(limitations)>24 or any(not isinstance(x,str) for x in limitations):
        failure("limitations","envelope",limitations,ValueError("Invalid limitations list"));limitations=[]
    unknown=set(raw)-{"status","ratios","formulas","limitations","unresolved_items","quantity_review"}
    if unknown:failure("unknown_fields","envelope",{k:raw[k] for k in sorted(unknown)},ValueError("Unknown equation contract fields"))
    status="proportional_equations" if ratios else "uncertain" if pending or original_status=="uncertain" else "no_applicable_proportional_equations"
    contract=EquationContract(status=status,ratios=ratios,formulas=formulas,limitations=limitations,unresolved_items=pending)
    return contract,{"pending":pending,"valid":valid,"complete":not pending,"original_status":original_status}

def apply_equation_item_patch(raw,patch,inventory=None):
    """Only requested malformed slots can change; valid siblings and source identity stay frozen."""
    _,before=parse_equation_items(raw,inventory)
    data=copy.deepcopy(raw);accepted=[];rejected=[]
    scope={r["repair_key"]:r for r in before["pending"] if r["kind"] in ("ratio","formula")}
    edits=patch.get("edits",[]) if isinstance(patch,dict) else []
    if not isinstance(edits,list):edits=[]
    counts=Counter(e.get("repair_key") for e in edits if isinstance(e,dict) and isinstance(e.get("repair_key"),str))
    for e in edits:
        key=e.get("repair_key") if isinstance(e,dict) else None
        target=scope.get(key) if isinstance(key,str) else None
        try:
            if not target or counts[key]!=1:raise ValueError("Duplicate or out-of-scope edit")
            edit=EquationItemEdit.model_validate(e)
            kind=target["kind"];field="ratios" if kind=="ratio" else "formulas"
            item=(RatioEquation if kind=="ratio" else GoverningFormula).model_validate(edit.item).model_dump(mode="json")
            old=target["raw"]
            if isinstance(old,dict):
                for f in ("id","source_page","source_location","formula"):
                    if f in old and old[f] is not None and old[f]!=item.get(f):raise ValueError("Locked source identity: "+f)
            # A measurement binding repair cannot change the source coefficient
            # vector, observable kind, or physical target of an already
            # schema-valid ratio. Unsupported equations remain unverified.
            if kind=="ratio":
                try:prior=RatioEquation.model_validate(old)
                except (ValueError,TypeError):prior=None
                if prior is not None:
                    def physical_terms(terms):
                        return sorted((t.component_id,t.quantity,t.numerator,t.denominator) for t in terms)
                    replacement=RatioEquation.model_validate(item)
                    if physical_terms(prior.terms)!=physical_terms(replacement.terms) or prior.phase_window!=replacement.phase_window or prior.factor_direction!=replacement.factor_direction or prior.common_factor!=replacement.common_factor:
                        raise ValueError("Binding repair must preserve physical quantities, targets, coefficients, phase and common factor")
            trial=copy.deepcopy(data);trial[field][target["index"]]=item
            if edit.additional_ratios:
                if kind!="formula" or len(edit.additional_ratios)!=1:raise ValueError("Only a formula repair may supply its missing ratio group")
                group=edit.additional_ratios[0]
                if item["verification"]!="ratio_group" or item["ratio_group_id"]!=group.id:raise ValueError("Added ratio must be referenced by the repaired formula")
                if group.source_page!=item["source_page"] or group.source_location!=item["source_location"]:raise ValueError("Added ratio must preserve the formula source location")
                existing={x.get("id") for x in trial.get("ratios",[]) if isinstance(x,dict)}
                if group.id in existing:raise ValueError("Cannot overwrite a ratio group")
                trial.setdefault("ratios",[]).append(group.model_dump(mode="json"))
            _,after=parse_equation_items(trial,inventory)
            if any(r["repair_key"]==key for r in after["pending"]):raise ValueError("Edit did not repair requested item")
            current={r["repair_key"]:r["raw"] for r in after["valid"]}
            if any(current.get(r["repair_key"])!=r["raw"] for r in before["valid"]):raise ValueError("Previously valid equation changed")
            data=trial;accepted.append(key)
        except (ValueError,TypeError,KeyError,IndexError) as error:rejected.append({"repair_key":key,"error":str(error)})
    contract,after=parse_equation_items(data,inventory)
    return data,contract,{"accepted":accepted,"rejected":rejected,"after":after}

def audit_equations(contract,data,frames,pages,rest_frames):
    if contract is None:return {"status":"unavailable","checks":[],"unverified_formulas":[]}
    anchors={a["id"]:a["component_id"] for a in data.get("anchors",[])}
    rest={f["id"]:f.get("local_bounds") for f in rest_frames}
    actors=data.get("constraints",[])+data.get("events",[])
    checks=[]
    def measure(term,frame):
        cid=term.component_id;comp=frame.get("components",{}).get(cid)
        if comp is None:return None
        positions=frame.get("anchor_positions",{})
        if term.quantity=="length_change":
            b=rest.get(cid);k=term.axis_index
            # Scale-based length is not valid for a spatially deformed mesh.
            if not b or any(a.get("type")=="spatial_expression" and a.get("target_component_id")==cid for a in actors):return None
            scale=comp.get("scale")
            if scale is None:return None
            return abs(scale[k])*(b["max"][k]-b["min"][k])
        if term.quantity=="anchor_distance_change":
            if any(anchors.get(i)!=cid or i not in positions for i in term.anchor_ids):return None
            return math.dist(*(positions[i] for i in term.anchor_ids))
        if term.anchor_ids:
            i=term.anchor_ids[0]
            if anchors.get(i)!=cid:return None
            pos=positions.get(i)
        else:pos=comp.get("position")
        if pos is None:return None
        axis=term.direction_axis;norm=math.hypot(*axis)
        return sum(x*y/norm for x,y in zip(pos,axis))
    for group in contract.ratios:
        ids=sorted({t.component_id for t in group.terms})
        related=[a for a in actors if a.get("target_component_id") in ids]
        row={"equation_id":group.id,"source_page":group.source_page,"source_location":group.source_location,"formula":group.formula,
             "component_ids":ids,"actor_ids":[a["id"] for a in related],"state_ids":sorted({x for a in related for x in [a.get("state_var_id"),a.get("params",{}).get("state_var_id"),*a.get("params",{}).get("inputs",[])] if x}),
             "terms":[t.model_dump(mode="json") for t in group.terms],"status":"unverifiable"}
        checks.append(row)
        compatibility=quantity_compatibility(group,contract.quantity_review)
        row["quantity_compatibility"]=compatibility
        if compatibility["status"]=="unverified":
            row.update(reason="Source quantity mapping unresolved or incompatible",repairable_by_motion=False);continue
        selected=[f for f in frames if group.phase_window[0]-1e-9<=f["progress"]<=group.phase_window[1]+1e-9]
        if group.source_page not in pages or len(selected)<2:row["reason"]="Missing source or samples";continue
        measured_bindings=measurement_binding_inventory(rest_frames,data.get("anchors",[]),data,selected)
        issues=equation_binding_errors(group,measured_bindings)
        if issues:
            row.update(reason="Missing compatible measured observable",binding_diagnostics=issues);continue
        values=[[measure(t,f) for t in group.terms] for f in selected]
        if any(v is None or not math.isfinite(v) for vs in values for v in vs):row["reason"]="Missing compatible measured observable";continue
        delta=[[v-b for v,b in zip(vs,values[0])] for vs in values]
        coefficients=[t.numerator/t.denominator for t in group.terms]
        norm=sum(x*x for x in coefficients)
        peak=max(abs(x) for vs in delta for x in vs)
        row.update(samples=len(selected),coefficients=coefficients,final_measured_changes=delta[-1],peak_measured_change=peak)
        if peak<=1e-7:row.update(status="contradicted",reason="No measured excitation");continue
        # One common multiplier at each phase. Comparing signed vector residuals
        # prevents equal nonzero motion, wrong ratios, or wrong relative signs
        # from passing. No per-component rescaling is permitted.
        factors=[sum(x*y for x,y in zip(vs,coefficients))/norm for vs in delta]
        residual=max(abs(x-factor*k) for vs,factor in zip(delta,factors) for x,k in zip(vs,coefficients))
        direction_bad=any((group.factor_direction=="positive" and f<-1e-7) or (group.factor_direction=="negative" and f>1e-7) for f in factors)
        row.update(relative_peak_residual=residual/peak,absolute_peak_residual=residual,final_common_factor=factors[-1],direction_violation=direction_bad,
                   status="supported_by_samples" if residual<=max(1e-7,.02*peak) and not direction_bad else "contradicted",
                   tolerance_relative=.02)
    unverified=[f.model_dump(mode="json") for f in contract.formulas if f.verification!="ratio_group" or f.source_page not in pages]
    status="contradicted" if any(x["status"]=="contradicted" for x in checks) else "unverifiable" if contract.unresolved_items or contract.status=="uncertain" or any(x["status"]!="supported_by_samples" for x in checks) or any(f["verification"]=="not_implemented" for f in unverified) else "sampled_ratios_supported" if checks else "not_applicable"
    return {"status":status,"checks":checks,"unverified_formulas":unverified,"unresolved_items":contract.unresolved_items,"note":"Proportional consistency under a common visual factor; not full equilibrium, exact units, or scientific certification."}
