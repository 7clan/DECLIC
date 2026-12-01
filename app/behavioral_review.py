"""Independent source-process requirements and evidence-bound behavioral review.

Source expectations are AI-extracted hypotheses with citations to the supplied
source, not authoritative scientific facts. All verdicts are advisory.
"""
import math
from typing import Literal
from pydantic import Field, model_validator
from .structural_scene3d import Strict
from .causal_diagnostics import channel_delta, signature, EPS

class Requirement(Strict):
    id: str
    component_id: str
    metric: Literal["position_excursion","rotation_travel_rad","material_change","deformation_change","visibility_change","event_active","event_inactive"]
    expected: str=Field(min_length=1,max_length=500)
    minimum_rotation_rad: float|None=Field(default=None,gt=0)
    event_effect: Literal["visibility_toggle","color_shift","emissive_pulse","particle_flow","custom_property"]|None=None
    source_page: int
    source_location: str=Field(min_length=1,max_length=300)
    source_basis: Literal["explicit","inferred_from_source","background"]
    @model_validator(mode="after")
    def compatible(self):
        if self.minimum_rotation_rad is not None and self.metric!="rotation_travel_rad":raise ValueError("Numeric minimum is only supported for rotation travel in radians")
        if self.event_effect is not None and self.metric not in ("event_active","event_inactive"):raise ValueError("Event effect only applies to event checks")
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

class SourceProcess(Strict):
    kind: Literal["staged","continuous","static","uncertain"]
    stages: list[Stage]=Field(default_factory=list,max_length=24)
    global_requirements: list[Requirement]=Field(default_factory=list,max_length=24)
    limitations: list[str]=Field(default_factory=list,max_length=24)

class BehavioralFinding(Strict):
    stage_id: str|None=None
    requirement_ids: list[str]=Field(default_factory=list,max_length=24)
    status: Literal["matched","partial","incorrect","unverifiable"]
    evidence: str
    suggested_fix: str

class BehavioralCritique(Strict):
    behavioral_status: Literal["matched","partial","incorrect","unverifiable","not_applicable"]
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

def evaluate_process(contract,data,frames,causal,pages):
    """Check real sampled channels in independently specified phase windows."""
    if contract is None:return {"behavioral_status":"unverifiable","reason":"source_process_contract_unavailable","checks":[]}
    phases=[f.get("progress") for f in frames]
    complete=len(phases)==81 and all(isinstance(x,(int,float)) and abs(x-i/80)<1e-6 for i,x in enumerate(phases))
    actors=data.get("constraints",[])+data.get("events",[])
    flags=causal.get("diagnostics",[])
    hard_flags={"blocked_by_ownership_inversion","unresolved_dependency_preview","stationary_constrained_component","negligible_motion_propagation","low_guide_axis_projection","blocked_transform_propagation","zero_excursion_driver_anchor"}
    blocking=[x for x in flags if x.get("code") in hard_flags]
    checks=[];stage_rows=[]
    def check(req,selected,stage_id):
        c=req.component_id;metric=req.metric
        related=[a for a in actors if a["target_component_id"]==c]
        row={"requirement_id":req.id,"stage_id":stage_id,"component_id":c,"metric":metric,"expected":req.expected,
             "source_page":req.source_page,"source_location":req.source_location,"source_basis":req.source_basis,
             "status":"unverifiable","samples":len(selected),"actor_ids":[a["id"] for a in related],
             "state_ids":sorted({v for a in related for v in [a.get("state_var_id"),a.get("params",{}).get("state_var_id")] if v})}
        checks.append(row)
        if req.source_page not in pages or req.source_basis=="background" or len(selected)<2:return row
        if metric in ("event_active","event_inactive"):
            events=[e for e in data.get("events",[]) if e["target_component_id"]==c and (req.event_effect is None or e.get("effect")==req.event_effect)]
            if len(events)!=1:row["reason"]="missing_or_ambiguous_event_mapping";return row
            e=events[0];eid=e["id"];wanted=metric=="event_active"
            # Ignore exact window boundaries: adjacent phases can legitimately
            # share a transition sample. Require at least one interior sample.
            middle=selected[1:-1] if stage_id is not None else selected
            samples=[f.get("events",{}).get(eid,{}).get("active") for f in middle]
            if not samples or any(v is None for v in samples):return row
            row.update({"event_id":eid,"active_samples":sum(v is True for v in samples),"interior_samples":len(samples)})
            if not all(v==wanted for v in samples):row["status"]="contradicted";return row
            on=[f for f in frames if f.get("events",{}).get(eid,{}).get("active") is True]
            off=[f for f in frames if f.get("events",{}).get(eid,{}).get("active") is False]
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
            return row
        ch={"position_excursion":"position","material_change":"material","deformation_change":"geometry.position","visibility_change":"visible"}[metric]
        v=_variation(selected,c,ch);row["observed_excursion"]=v
        if v is None:return row
        # A position sample must be meaningful, not just nonzero floating-point jitter.
        motion_bad=any(x.get("target_component_id")==c and x.get("code") in ("stationary_constrained_component","negligible_motion_propagation") for x in blocking)
        row["status"]="contradicted" if v<=EPS or (ch=="position" and motion_bad) else "supported_by_samples"
        return row
    for req in contract.global_requirements:check(req,frames,None)
    for stage in contract.stages:
        selected=[] if stage.phase_window is None else [f for f in frames if stage.phase_window[0]-1e-9<=f["progress"]<=stage.phase_window[1]+1e-9]
        ss=[check(req,selected,stage.id) for req in stage.requirements]
        status="contradicted" if any(x["status"]=="contradicted" for x in ss) else "supported_by_samples" if ss and all(x["status"]=="supported_by_samples" for x in ss) else "unverifiable"
        if stage.source_page not in pages or not stage.mapping_basis.strip():status="unverifiable"
        stage_rows.append({"stage_id":stage.id,"title":stage.title,"phase_window":stage.phase_window,"status":status,"requirement_ids":[x["requirement_id"] for x in ss]})
    windows=[s.phase_window for s in contract.stages]
    ordered_full=bool(windows) and all(w is not None for w in windows) and abs(windows[0][0])<1e-6 and abs(windows[-1][1]-1)<1e-6 and all(abs(a[1]-b[0])<1e-6 for a,b in zip(windows,windows[1:]))
    unique=len({x["requirement_id"] for x in checks})==len(checks) and len({x["stage_id"] for x in stage_rows})==len(stage_rows)
    if contract.kind=="static":status="not_applicable" if not blocking else "unverifiable"
    elif blocking or any(x["status"]=="contradicted" for x in checks):status="incorrect"
    elif complete and unique and checks and all(x["status"]=="supported_by_samples" for x in checks) and ((contract.kind=="staged" and ordered_full and all(x["status"]=="supported_by_samples" for x in stage_rows)) or contract.kind=="continuous"):status="sampled_requirements_supported"
    else:status="unverifiable"
    return {"behavioral_status":status,"complete_81_phase_scan":complete,"ordered_full_stage_windows":ordered_full,"unique_requirement_ids":unique,"checks":checks,"stages":stage_rows,"causal_blockers":blocking,
            "source_contract_kind":contract.kind,"note":"Source-extracted requirements are hypotheses; measured coverage does not establish complete scientific accuracy. Event activation is not equivalent to a mechanical action; requirements must identify the intended channel."}

def combine_review(structural,coverage,critic):
    """Keep structural and behavioral verdicts distinct; never reject rendering."""
    verdict=coverage.get("behavioral_status","unverifiable")
    claim=critic.behavioral_status if critic else "unverifiable"
    supported=verdict=="sampled_requirements_supported"
    status="incorrect" if verdict=="incorrect" or claim=="incorrect" else "not_applicable" if verdict=="not_applicable" and claim=="not_applicable" else "matched" if supported and claim=="matched" else "partial" if claim in ("partial","matched") and verdict!="unverifiable" else "unverifiable"
    return {"structural_status":structural,"behavioral_status":status,"critic_claim":claim,"sampled_process_status":verdict,"source_process_coverage":coverage,
            "behavioral_critique":critic.model_dump(mode="json") if critic else None,
            "scientific_verification":"not_performed","rendering_blocked":False}
