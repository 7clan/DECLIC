"""Conservative scientific-intent front end. No subject-specific logic.

Normalize only typed, unambiguous representations. Never invent geometry,
anchors, physical parameters or numerical state bindings. Invalid scientific
intent remains a repair diagnostic, not a successful animation.
"""
import copy,json,math
from .scientific_library import CATALOG,parse_plan,evaluate
from .physical_behavior import PhysicalBehaviorModel,compile_bound_behavior
from .library_units import matching_units
from .scientific_dependencies import resolve_dependencies,promote_equivalent_derived

# These names denote the presentation coordinate, not a chemical fraction or
# other physical state. Only explicit normalized-domain [0,1] declarations
# qualify; do not infer from arbitrary dimensionless states.
def is_lesson_clock(s,clock_mode):
    return (clock_mode=="normalized_domain" and s.get("id") in ("progress","lesson_progress","animation_progress","normalized_progress") and s.get("unit") in ("1","normalized","fraction","dimensionless","unitless") and s.get("domain")==[0,1])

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
        if isinstance(s,dict) and ((s.get("unit")=="normalized" and s.get("domain")==[0,1] and b.get("clock_mode","normalized_domain")=="normalized_domain") or is_lesson_clock(s,b.get("clock_mode","normalized_domain")) and s.get("unit")!="1"):
            old=s["unit"];s["unit"]="1";edits.append({"kind":"normalized_unit_alias","state_id":s.get("id"),"original_unit":old})
    lp=d.get("library_plan")
    if isinstance(lp,dict) and isinstance(lp.get("calls"),list):
        for call in lp["calls"]:
            if not isinstance(call,dict) or not isinstance(call.get("inputs"),dict):continue
            name=call.get("capability")
            if not isinstance(name,str):continue
            # Exact complete signature plus a matching canonical name family;
            # never fuzzy-match arbitrary names or override known capabilities.
            if name!="law" and (name in CATALOG or "operation" in call):continue
            matches=[r["id"] for r in CATALOG.values() if r["kind"]=="law" and set(r["inputs"])==set(call["inputs"]) and (name=="law" or "_" in r["id"] and name.startswith(r["id"].split("_")[0]+"_"))]
            if len(matches)==1:
                call["capability"]=matches[0];edits.append({"kind":"unique_law_signature","call_id":call.get("id"),"original_capability":name,"capability":matches[0],"scientific_certification":False})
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
    # A presentation coordinate already has a complete deterministic
    # definition p in [0,1]. A requested numerical writer is kept in evidence
    # but not allowed to replace that clock. Other physical states are unchanged.
    clock_ids={s["id"] for s in normalized.get("state_variables",[]) if is_lesson_clock(s,behavior.clock_mode)}
    clock_requests=[]
    retained=[]
    for b in bs:
        if isinstance(b,dict) and isinstance(b.get("state_id"),str) and b["state_id"] in clock_ids and isinstance(b.get("track_id"),str):
            clock_requests.append(copy.deepcopy(b))
        else:retained.append(b)
    if len({b["state_id"] for b in clock_requests})!=len(clock_requests):raise ValueError("TRACK_BINDING: duplicate lesson clock writer")
    bs=retained
    try:
        lp,dependency_edits=resolve_dependencies(behavior,lp,bs)
    except (ValueError,TypeError,KeyError,SyntaxError,AttributeError) as e:
        raise ValueError("NUMERICAL_DEPENDENCY: "+str(e)) from e
    edits.extend(dependency_edits)
    workspace=evaluate(lp)
    bad=[{k:r.get(k) for k in ("id","reason")} for r in workspace.get("receipts",[]) if r.get("status")=="unresolved"]
    if bad:raise ValueError("NUMERICAL_PLAN: "+json.dumps(bad,ensure_ascii=False))
    # Preserve the calculated quantity independently of the presentation
    # coordinate, and make rejected/duplicate clock ownership observable.
    clock_audit=[]
    for row in clock_requests:
        tid=row["track_id"];values=workspace.get("tracks",{}).get(tid)
        same_unit=matching_units(workspace.get("track_units",{}).get(tid),"1")
        equivalent=bool(same_unit and values is not None and len(values)==81 and all(math.isclose(v,i/80,rel_tol=1e-9,abs_tol=1e-10) for i,v in enumerate(values)))
        if equivalent:
            bs.append(row)
        else:
            entry={"kind":"native_lesson_clock_preserved","state_id":row["state_id"],"requested_track_id":tid,"track_unit":workspace.get("track_units",{}).get(tid),"reason":"Requested writer is missing or not equivalent to normalized lesson progress","status":"unresolved_requested_binding","scientific_certification":False}
            clock_audit.append(entry);edits.append(entry)
    if clock_audit:workspace["unresolved_requested_clock_bindings"]=clock_audit
    behavior,promotions=promote_equivalent_derived(behavior,bs,workspace)
    edits.extend(promotions)
    compile_bound_behavior(behavior,graph)
    tracks,binding_audit=bind_states(behavior,workspace,bs)
    invalid=[r for r in binding_audit["bindings"] if r["status"]!="bound" or r.get("outside_declared_domain")]
    if invalid:raise ValueError("TRACK_BINDING: "+json.dumps(invalid,ensure_ascii=False))
    return behavior,lp,bs,edits,workspace
