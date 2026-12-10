"""Bounded tool request normalization. Only identifiers returned at the
required lifecycle stage may be resolved. No guessed source or component IDs."""
import json,re

def parse_actions(raw,allowed):
    if not isinstance(raw,str) or len(raw)>32000:raise ValueError("Invalid tool response size")
    raw=raw.strip()
    fence=chr(96)*3
    if raw.startswith(fence) and raw.endswith(fence):
        raw=raw[3:-3].strip()
        if raw.lower().startswith("json"):raw=raw[4:].strip()
    obj=json.loads(raw)
    rows=obj if isinstance(obj,list) else [obj]
    if not 1<=len(rows)<=6:raise ValueError("Expected one action or at most six independent searches")
    for a in rows:
        if not isinstance(a,dict) or set(a)!={"tool","arguments"} or not isinstance(a["tool"],str) or a["tool"] not in allowed or not isinstance(a["arguments"],dict):raise ValueError("Unknown or malformed tool action")
    # Execute only a leading independent search batch. Never execute a speculative
    # inspect/load/finish against results the model has not received yet.
    if len(rows)>1:
        prefix=[]
        for a in rows:
            if a["tool"] not in ("search_atlas","search_molecule"):break
            prefix.append(a)
        return (prefix or rows[:1]),len(rows)-len(prefix or rows[:1])
    return rows,0

def resolve_id(value,known):
    if type(value) is int:value=str(value)
    if not isinstance(value,str) or not value.strip() or len(value)>160:raise ValueError("Expected a returned identifier")
    value=value.strip()
    keys=sorted(set(known))
    if value in keys:return value
    if ":" not in value:
        matches=[k for k in keys if k.rsplit(":",1)[-1]==value]
        if len(matches)==1:return matches[0]
    raise ValueError("Unknown or ambiguous identifier; use exact returned ID. Available IDs: "+", ".join(keys[:24]))

def resolve_list(value,known,limit=12):
    if isinstance(value,str):
        value=[x.strip() for x in value.split(",")]
    if not isinstance(value,list) or not 1<=len(value)<=limit:raise ValueError("Expected a bounded list of returned IDs")
    ids=[resolve_id(x,known) for x in value]
    if len(set(ids))!=len(ids):raise ValueError("Duplicate identifiers")
    return ids

def normalize_action(action,atlas,molecules,loaded):
    tool=action["tool"];args=dict(action["arguments"])
    if tool=="inspect_atlas":
        args["ids"]=resolve_list(args.get("ids"),atlas.seen)
    elif tool=="inspect_molecule":
        args["id"]=resolve_id(args.get("id"),molecules.seen)
    elif tool=="load":
        args["id"]=resolve_id(args.get("id"),[*atlas.inspected,*molecules.inspected])
    elif tool=="finish" and args.get("decision")=="reuse":
        args["id"]=resolve_id(args.get("id"),loaded)
        inv=loaded[args["id"]]
        keys=inv["bodies"]
        aliases={}
        for c in inv.get("retrieval",{}).get("components",[]):
            if c.get("id") in keys and isinstance(c.get("source_id"),str):
                aliases.setdefault(c["source_id"],[]).append(c["id"])
        focus=args.get("focus_bodies")
        if isinstance(focus,str):focus=[x.strip() for x in focus.split(",")]
        if not isinstance(focus,list) or len(focus)>len(keys):raise ValueError("Choose actual component IDs")
        resolved=[]
        for v in focus:
            if isinstance(v,str) and v in keys:resolved.append(v);continue
            alias=resolve_id(v,aliases)
            if len(aliases[alias])!=1:raise ValueError("Ambiguous component ID")
            resolved.append(aliases[alias][0])
        if len(set(resolved))!=len(resolved):raise ValueError("Duplicate components")
        args["focus_bodies"]=resolved
    return {"tool":tool,"arguments":args}
