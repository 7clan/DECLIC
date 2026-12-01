"""Source-grounded proportional equations on measured scene quantities.

No subject taxonomy, executable source strings, or fitted per-component gains.
The common multiplier is a visual normalization, not a physical-unit solver.
"""
import math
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

class EquationContract(Strict):
    status: Literal["proportional_equations","no_applicable_proportional_equations","uncertain"]
    ratios: list[RatioEquation]=Field(default_factory=list,max_length=24)
    formulas: list[GoverningFormula]=Field(default_factory=list,max_length=48)
    limitations: list[str]=Field(default_factory=list,max_length=24)
    @model_validator(mode="after")
    def coherent(self):
        ids={g.id for g in self.ratios}
        if len(ids)!=len(self.ratios):raise ValueError("Duplicate equation ID")
        if bool(ids)!=(self.status=="proportional_equations"):raise ValueError("Ratio groups and status disagree")
        if any(f.verification=="ratio_group" and f.ratio_group_id not in ids for f in self.formulas):raise ValueError("Unknown ratio group reference")
        return self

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
        selected=[f for f in frames if group.phase_window[0]-1e-9<=f["progress"]<=group.phase_window[1]+1e-9]
        if group.source_page not in pages or len(selected)<2:row["reason"]="Missing source or samples";continue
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
    status="contradicted" if any(x["status"]=="contradicted" for x in checks) else "unverifiable" if contract.status=="uncertain" or any(x["status"]!="supported_by_samples" for x in checks) or any(f["verification"]=="not_implemented" for f in unverified) else "sampled_ratios_supported" if checks else "not_applicable"
    return {"status":status,"checks":checks,"unverified_formulas":unverified,"note":"Proportional consistency under a common visual factor; not full equilibrium, exact units, or scientific certification."}
