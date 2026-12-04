"""Bridge explicit behavior states to numerical operations, without guessing inputs.

Imports are deterministic expressions for normalized clocks and authored derived
states. Bound states are not silently read from a competing native writer.
A duplicate derived writer can be promoted only after sampled equivalence.
"""
import ast,copy,math
from .scientific_library import CATALOG,evaluate
from .library_solver import identifier,FUN,CONSTANTS
from .library_units import matching_units

def symbols(source):
    if not isinstance(source,str) or len(source)>400:raise ValueError("Dependency expression must be bounded")
    tree=ast.parse(source.replace("^","**"),mode="eval")
    nodes=list(ast.walk(tree))
    if len(nodes)>80:raise ValueError("Dependency expression too complex")
    return {n.id for n in nodes if isinstance(n,ast.Name)}-{n.func.id for n in nodes if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in FUN}

def call_outputs(c):
    k=c.get("id")
    if not isinstance(k,str):return set()
    o=c.get("operation",{});o=o if isinstance(o,dict) else {}
    cap=CATALOG.get(c.get("capability"),{})
    kind=cap.get("kind")
    if kind=="coupled_ode":return {k+"_"+x for x in o.get("states",[]) if isinstance(x,str)}
    if kind=="linear_system":return {k+"_x"+str(i) for i in range(len(o.get("vector",[])))}
    if kind=="serial_fk":return {k+"_"+x for x in "xyz"}
    return {k}

def call_reads(c):
    o=c.get("operation",{});o=o if isinstance(o,dict) else {}
    kind=CATALOG.get(c.get("capability"),{}).get("kind")
    if kind=="expression" and "expression" in o:return symbols(o["expression"])
    if kind=="ode" and "rhs" in o:return symbols(o["rhs"])-{o.get("state")}
    if kind=="coupled_ode" and isinstance(o.get("rhs"),list):return set().union(*(symbols(x) for x in o["rhs"]))-set(o.get("states",[]))
    if kind=="serial_fk":return {x.get("angle_track") for x in o.get("links",[]) if isinstance(x,dict) and isinstance(x.get("angle_track"),str)}
    return set()

def resolve_dependencies(behavior,plan,bindings):
    """Return a new plan, explicit imports, and native comparison tracks."""
    plan=copy.deepcopy(plan);calls=plan["calls"]
    roots={s.id:s for s in behavior.state_variables}
    derived={s.id:s for s in behavior.derived_state_variables}
    states={**roots,**derived}
    owners={r.get("state_id"):r.get("track_id") for r in bindings if isinstance(r,dict) and isinstance(r.get("state_id"),str) and isinstance(r.get("track_id"),str)}
    external=set().union(*(call_outputs(c) for c in calls if isinstance(c,dict)))
    params={r.get("id",r.get("name")) for r in plan.get("parameters",[]) if isinstance(r,dict)}
    reserved={"p","t",*CONSTANTS}
    imports={};visiting=set()
    def add(sid,comparison=False):
        if sid in reserved:return
        if sid in imports:return
        if sid in visiting:raise ValueError("State dependency cycle: "+sid)
        if sid in external or sid in params:
            # Never silently choose between distinct definitions of a symbol.
            if sid in states:raise ValueError("Ambiguous behavior and numerical identity: "+sid)
            return
        if sid not in states:return # solver reports undeclared inputs
        if sid in owners and not comparison:raise ValueError("Numerical dependency refers to library-owned state "+sid+"; reference its declared track "+owners[sid]+" explicitly")
        identifier(sid)
        visiting.add(sid)
        s=states[sid]
        if sid in roots:
            lo,hi=s.domain
            if behavior.clock_mode=="normalized_domain":
                expr=f"({lo!r})+(({hi!r})-({lo!r}))*p"
            else:
                # Exact native clock only when the numerical duration agrees
                # and no interior cycle wrap occurs. The runtime has special
                # endpoint semantics for full cycles; do not approximate them.
                duration=plan.get("duration_seconds")
                if type(duration) not in (int,float) or not math.isclose(duration,behavior.duration_seconds,rel_tol=1e-12,abs_tol=1e-12):
                    raise ValueError("Cannot import physical-time native state "+sid+" without matching explicit numerical duration")
                travel=abs(s.rate_per_second)*duration
                if s.cyclic and travel>hi-lo+1e-12:
                    raise ValueError("Cannot import wrapping physical-time state "+sid+" as an affine clock")
                start=hi if s.rate_per_second<0 else lo
                end=start+s.rate_per_second*duration
                if end<lo-1e-12 or end>hi+1e-12:
                    raise ValueError("Cannot import clamped physical-time state "+sid+" as an affine clock")
                expr=f"({start!r})+({s.rate_per_second!r})*({duration!r})*p"
        else:
            expr=s.expression
            for dep in s.inputs:add(dep)
        imports[sid]={"id":sid,"capability":"expression","operation":{"expression":expr,"unit":s.unit}}
        visiting.remove(sid)
    # Only resolve actual free symbols; inputs metadata alone does not supply values.
    for call in calls:
        if not isinstance(call,dict):continue
        for sid in sorted(call_reads(call)-reserved):
            if sid in states:
                add(sid)
    for sid in sorted(owners):
        if sid in derived:
            # Keep an independent native expression for sampled equivalence.
            add(sid,comparison=True)
    if len(calls)+len(imports)>24:raise ValueError("Combined numerical dependency budget")
    plan["calls"]=[*imports.values(),*calls]
    edits=[{"kind":"behavior_state_import","state_id":sid,"expression":v["operation"]["expression"],"unit":v["operation"]["unit"],"provenance":"explicit_behavior_definition"} for sid,v in imports.items()]
    return plan,edits

def promote_equivalent_derived(behavior,bindings,workspace):
    """Only replace a native writer if same-unit tracks match at all 81 samples."""
    data=behavior.model_dump(mode="json");edits=[]
    derived={s.id:s for s in behavior.derived_state_variables}
    roots={s.id for s in behavior.state_variables}
    tracks=workspace["tracks"];units=workspace.get("track_units",{})
    seen=set()
    for row in bindings:
        if not isinstance(row,dict):continue
        sid,tid=row.get("state_id"),row.get("track_id")
        if not isinstance(sid,str) or sid not in derived:continue
        if sid in seen:raise ValueError("STATE_OWNERSHIP: duplicate state writer "+sid)
        seen.add(sid);s=derived[sid]
        a,b=tracks.get(sid),tracks.get(tid) if isinstance(tid,str) else None
        if s.domain is None or not a or not b or len(a)!=81 or len(b)!=81 or not matching_units(s.unit,units.get(tid)):
            raise ValueError("STATE_OWNERSHIP: no same-unit sampled proof for derived state "+sid)
        error=max(abs(x-y) for x,y in zip(a,b))
        if not all(math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-10) for x,y in zip(a,b)):
            raise ValueError("STATE_OWNERSHIP: competing derived and library equations disagree for "+sid+"; maximum sampled error "+str(error))
        if min(b)<s.domain[0]-1e-8 or max(b)>s.domain[1]+1e-8:raise ValueError("STATE_OWNERSHIP: library track outside derived domain "+sid)
        if len(roots)>=24:raise ValueError("Root state budget")
        roots.add(sid)
        data["derived_state_variables"]=[x for x in data["derived_state_variables"] if x["id"]!=sid]
        data["state_variables"].append({"id":sid,"unit":s.unit,"domain":list(s.domain),"rate_per_second":0.0,"cyclic":False})
        edits.append({"kind":"equivalent_derived_writer_promoted","state_id":sid,"track_id":tid,"max_sample_error":error,"sample_count":81,"continuous_equivalence":False,"original_expression":s.expression})
    return behavior.__class__.model_validate(data),edits
