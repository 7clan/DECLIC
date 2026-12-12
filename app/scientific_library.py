"""Local searchable capability catalogue and bounded execution adapter.
No subject routing, generated Python, or dynamic imports from catalogue records.
Catalogue provenance is separate from user-supplied scientific assumptions.
"""
import json,re,sqlite3
from pathlib import Path
from .library_solver import execute,identifier,scalar,parse,bind
from .library_units import annotate_units,canonical_unit,matching_units
CATALOG_PATH=Path(__file__).with_name("scientific_capabilities.json")
CATALOG={r["id"]:r for r in json.loads(CATALOG_PATH.read_text(encoding="utf-8"))}

def search(query,limit=8):
    # FTS5 retrieval over local records; stable results, no remote embedding call.
    words=list(dict.fromkeys(re.findall(r"[^\W]+",str(query).lower())))[:64]
    if not words:return []
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE VIRTUAL TABLE caps USING fts5(id,body)")
        db.executemany("INSERT INTO caps VALUES(?,?)",[(k," ".join(str(r.get(f,"")) for f in ("id","domain","description","conditions","formula"))) for k,r in CATALOG.items()])
        matches=db.execute("SELECT id FROM caps WHERE caps MATCH ? ORDER BY bm25(caps),id LIMIT ?",(" OR ".join('"'+w+'"' for w in words),max(1,min(20,int(limit))))).fetchall()
    return [CATALOG[k] for k, in matches]

def menu(query):
    return {"retrieved":[r["id"] for r in search(query)],"available":list(CATALOG.values())}

def evaluate(plan):
    # The model may compose generic expression/ODE tools, or call an exact law
    # with source/illustrative parameter values. The latter expands deterministic
    # reference equations, never AI-supplied implementations of catalogue laws.
    params=[];ops=[];issues=[];used=[]
    for p in plan.get("parameters",[]):
        try:
            if not isinstance(p,dict):raise ValueError("Parameter must be an object")
            if "id" in p and "name" in p and p["id"]!=p["name"]:raise ValueError("Conflicting parameter id and name")
            q=dict(p)
            if "id" not in q and "name" in q:
                q["id"]=q["name"]
                issues.append({"id":str(q["id"]),"status":"normalized","reason":"Unambiguous name alias normalized to id"})
            q.pop("name",None)
            params.append(q)
        except ValueError as e:
            issues.append({"id":str(p.get("id","parameter")) if isinstance(p,dict) else "parameter","status":"unresolved","reason":str(e)})
    seen=set()
    for c in plan.get("calls",[])[:24]:
        try:
            name=identifier(c["id"])
            if name in seen:raise ValueError("Duplicate call")
            seen.add(name)
            r=CATALOG[c["capability"]]
            if r["kind"]=="geometry":raise ValueError("Geometry runs in browser, not numerical solver")
            if r["kind"]=="law":
                inputs=c["inputs"]
                if set(inputs)!=set(r["inputs"]):raise ValueError("Exact law inputs required")
                replacements={};new=[]
                for key in r["inputs"]:
                    v=inputs[key]
                    param=identifier(name+"_"+key)
                    n=scalar(v["value"])
                    if v.get("provenance") not in ("source","illustrative"):raise ValueError("Input provenance required")
                    if key in ("tau_seconds","capacity","km","n1","n2") and n<=0:raise ValueError("Positive law input required: "+key)
                    if r["id"]=="logistic" and key=="initial" and n<=0:raise ValueError("Positive initial population required")
                    if r["id"]=="michaelis_menten" and key in ("substrate","vmax") and n<0:raise ValueError("Nonnegative kinetics input required")
                    replacements[key]=param
                    new.append({"id":param,"value":n,"unit":v.get("unit",""),"provenance":v["provenance"],"evidence":v.get("evidence","")})
                expr=re.sub(r"[A-Za-z][A-Za-z0-9_]*",lambda m:replacements.get(m[0],m[0]),r["formula"])
                op={"id":name,"kind":"expression","expression":expr,"unit":c.get("unit","")}
                if "t" in re.findall(r"\b[A-Za-z][A-Za-z0-9_]*\b",expr):
                    duration=scalar(c.get("duration_seconds",plan.get("duration_seconds")))
                    if duration<=0:raise ValueError("Physical time requires positive duration")
                    op["duration_seconds"]=duration
                if len(params)+len(new)>32:raise ValueError("Parameter budget")
                params.extend(new)
            else:
                op={**c["operation"],"id":name,"kind":r["kind"]}
                if c.get("unit"):
                    if op.get("unit") and not matching_units(c["unit"],op["unit"]):raise ValueError("Conflicting operation units")
                    op["unit"]=canonical_unit(c["unit"])
                if "output_units" in c:
                    if "output_units" in op and op["output_units"]!=c["output_units"]:raise ValueError("Conflicting output units")
                    op["output_units"]=c["output_units"]
                if "duration_seconds" in c:
                    if "duration_seconds" in op and op["duration_seconds"]!=c["duration_seconds"]:raise ValueError("Conflicting operation duration")
                    op["duration_seconds"]=c["duration_seconds"]
            ops.append(op);used.append({"id":name,"capability":r["id"],"reference":r["reference"],"conditions":r["conditions"]})
        except (KeyError,TypeError,ValueError,AttributeError) as e:
            issues.append({"id":str(c.get("id","call")) if isinstance(c,dict) else "call","status":"unresolved","reason":str(e)[:200]})
    w=execute({"parameters":params,"operations":ops,"duration_seconds":plan.get("duration_seconds")})
    w["receipts"].extend(issues);w["capabilities"]=used
    return annotate_units(w,ops)

def parse_plan(raw):
    d=json.loads(raw)
    if not isinstance(d,dict) or not isinstance(d.get("calls"),list) or len(d["calls"])>24 or not isinstance(d.get("parameters",[]),list) or len(d.get("parameters",[]))>32:raise ValueError("Invalid library call plan")
    return d

def track_binding(body,workspace):
    # Inject only tracks actually referenced by literal science() calls. A
    # missing ID remains a runtime error rather than a fabricated zero.
    ids=set(re.findall(r"""science\(\s*['"]([A-Za-z][A-Za-z0-9_]*)['"]\s*,""",body))
    subset={k:v for k,v in workspace["tracks"].items() if k in ids}
    return bind(body,{"tracks":subset}),{"declared_track_ids":sorted(ids),"available_track_ids":sorted(subset),"unresolved_track_ids":sorted(ids-set(subset)),"scientific_certification":False}

def track_summary(workspace):
    # A constant quantity may be educationally useful, but cannot establish
    # animation coverage. This measures variation only, not physical accuracy.
    varying=[];constant=[]
    for name,values in workspace.get("tracks",{}).items():
        lo,hi=min(values),max(values)
        (varying if hi-lo>1e-12*max(1,abs(lo),abs(hi)) else constant).append(name)
    return {"varying_track_ids":sorted(varying),"constant_track_ids":sorted(constant)}

def planning_score(workspace):
    summary=track_summary(workspace)
    return (len(summary["varying_track_ids"]),len(workspace.get("tracks",{})))


def visual_binding_review(steps,workspace,plan=None):
    """Review declared bindings before authoring is accepted, not physical proof."""
    varying=set(track_summary(workspace)["varying_track_ids"])
    planned=set()
    for item in (plan or {}).get("visual_quantities",[]):
        if isinstance(item,dict):
            for key in ("call_id","id"):
                if isinstance(item.get(key),str) and item[key] in workspace.get("tracks",{}):
                    planned.add(item[key])
    required=(planned&varying) or varying
    declared=set()
    for step in steps:
        body=step.get("code3d","")
        if isinstance(body,str):
            declared.update(re.findall(r"""science\(\s*['"]([A-Za-z][A-Za-z0-9_]*)['"]\s*,""",body))
    available=set(workspace.get("tracks",{}))
    return {"required_varying_track_ids":sorted(required),"declared_track_ids":sorted(declared),
            "missing_required_track_ids":sorted(required-declared),
            "unknown_track_ids":sorted(declared-available),
            "passed":not (required-declared or declared-available),
            "scope":"Literal author binding declarations only; runtime causality and visual accuracy unverified"}


def author_binding_contract(workspace,plan=None):
    """Generate literal call examples from the actual computed workspace.
    Only required visual IDs and ranges are shown; no sampled arrays or
    substitute physics are supplied. The author remains responsible for
    assigning values to visible geometry.
    """
    required=visual_binding_review([],workspace,plan)["required_varying_track_ids"]
    lines=["The solver has already computed these histories. In your returned p=>{...} callback, use the following exact calls. Do not declare the science function, copy tables, or recalculate the time law. Apply each value to a distinct meaningful visible quantity."]
    for i,key in enumerate(required):
        values=workspace["tracks"][key]
        lines.append("const value"+str(i)+" = science("+json.dumps(key)+", p); // computed range "+format(min(values),".8g")+" to "+format(max(values),".8g"))
    return "\n".join(lines)
