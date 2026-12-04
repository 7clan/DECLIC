"""Conservative scientific-intent front end. No subject-specific logic.

Normalize only typed, unambiguous representations. Never invent geometry,
anchors, physical parameters or numerical state bindings. Invalid scientific
intent remains a repair diagnostic, not a successful animation.
"""
import copy,json
from .scientific_library import CATALOG,parse_plan,evaluate
from .physical_behavior import PhysicalBehaviorModel,compile_bound_behavior
from .library_units import matching_units
from .scientific_dependencies import resolve_dependencies,promote_equivalent_derived

def normalize_intent(raw):
    if not isinstance(raw,dict):raise ValueError("Expected intent object")
    d=copy.deepcopy(raw);edits=[]
    if "behavior" not in d and all(k in d for k in ("state_variables","constraints","events","telemetry_targets")):
        extras={k:d.pop(k) for k in ("library_plan","state_bindings") if k in d}
        d={"behavior":d,**extras}
        edits.append({"kind":"behavior_envelope"})
    b=d.get("behavior")
    if not isinstance(b,dict):raise ValueError("Expected behavior object")
    states={s.get("id"):s for k in ("state_variables","derived_state_variables") for s in b.get(k,[]) if isinstance(s,dict) and isinstance(s.get("id"),str)}
    constraints={c.get("id") for c in b.get("constraints",[]) if isinstance(c,dict) and isinstance(c.get("id"),str)}
    for c in b.get("constraints",[]):
        if not isinstance(c,dict) or not isinstance(c.get("depends_on"),list):continue
        params=c.get("params")
        if not isinstance(params,dict):continue
        # A state read is already represented by the typed parameter, and the
        # execution compiler orders states independently of constraint edges.
        explicit=[]
        if isinstance(params.get("state_var_id"),str):explicit.append(params["state_var_id"])
        if isinstance(params.get("inputs"),list):explicit.extend(x for x in params["inputs"] if isinstance(x,str))
        removed=[x for x in c["depends_on"] if isinstance(x,str) and x in states and x in explicit and x not in constraints]
        if removed:
            c["depends_on"]=[x for x in c["depends_on"] if x not in removed]
            edits.append({"kind":"redundant_state_dependency","constraint_id":c.get("id"),"removed":removed})
    for s in b.get("state_variables",[]):
        if isinstance(s,dict) and s.get("unit")=="normalized" and s.get("domain")==[0,1] and b.get("clock_mode","normalized_domain")=="normalized_domain":
            s["unit"]="1";edits.append({"kind":"normalized_unit_alias","state_id":s.get("id")})
    lp=d.get("library_plan")
    if isinstance(lp,dict) and isinstance(lp.get("calls"),list):
        for call in lp["calls"]:
            if not isinstance(call,dict) or call.get("capability")!="law" or not isinstance(call.get("inputs"),dict):continue
            matches=[r["id"] for r in CATALOG.values() if r["kind"]=="law" and set(r["inputs"])==set(call["inputs"])]
            if len(matches)==1:
                call["capability"]=matches[0];edits.append({"kind":"unique_law_signature","call_id":call.get("id"),"capability":matches[0]})
    return d,edits

def compile_intent(raw,graph,normalize_events,bind_states):
    d,edits=normalize_intent(raw)
    normalized,event_edits=normalize_events(d["behavior"])
    edits.extend({"kind":"redundant_progress_event",**e} for e in event_edits)
    try:
        behavior=PhysicalBehaviorModel.model_validate(normalized)
        compile_bound_behavior(behavior,graph)
    except ValueError as e:
        raise ValueError("PHYSICAL_INTENT: "+str(e)) from e
    if "library_plan" not in d or "state_bindings" not in d:
        raise ValueError("NUMERICAL_INTENT: return explicit library_plan and state_bindings (empty lists allowed for genuinely qualitative scenes); do not omit numerical intent")
    lp=d["library_plan"];bs=d["state_bindings"]
    try:parse_plan(json.dumps(lp))
    except (ValueError,TypeError,KeyError,AttributeError) as e:raise ValueError("NUMERICAL_SCHEMA: "+str(e)) from e
    if not isinstance(bs,list) or len(bs)>24:raise ValueError("Invalid state binding list")
    try:
        lp,dependency_edits=resolve_dependencies(behavior,lp,bs)
    except (ValueError,TypeError,KeyError,SyntaxError,AttributeError) as e:
        raise ValueError("NUMERICAL_DEPENDENCY: "+str(e)) from e
    edits.extend(dependency_edits)
    workspace=evaluate(lp)
    bad=[{k:r.get(k) for k in ("id","reason")} for r in workspace.get("receipts",[]) if r.get("status")=="unresolved"]
    if bad:raise ValueError("NUMERICAL_PLAN: "+json.dumps(bad,ensure_ascii=False))
    behavior,promotions=promote_equivalent_derived(behavior,bs,workspace)
    edits.extend(promotions)
    compile_bound_behavior(behavior,graph)
    tracks,binding_audit=bind_states(behavior,workspace,bs)
    invalid=[r for r in binding_audit["bindings"] if r["status"]!="bound" or r.get("outside_declared_domain")]
    if invalid:raise ValueError("TRACK_BINDING: "+json.dumps(invalid,ensure_ascii=False))
    return behavior,lp,bs,edits,workspace
