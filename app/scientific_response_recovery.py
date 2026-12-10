"""Narrow normalization of verified identities, not scientific decisions.
The original downstream motion and lesson validators remain authoritative."""
import json

def single_plan(raw):
    if not isinstance(raw,str) or len(raw)>180000:raise ValueError("Invalid response size")
    value=json.loads(raw)
    if isinstance(value,list) and len(value)==1 and isinstance(value[0],dict):
        value=value[0]
    if not isinstance(value,dict):raise ValueError("Expected one complete JSON plan object")
    return value

def static_finish(args,inventory):
    args=dict(args)
    # Empty joint inventory is a measured invariant of this loaded source.
    if inventory.get("external_static") is not True or inventory.get("joints")!=[]:
        raise ValueError("Not a verified joint-free static reference")
    if "focus_joints" not in args:args["focus_joints"]=[]
    if args["focus_joints"]!=[]:raise ValueError("Static references have no joints")
    return args

def native_focus(args,inventory):
    """Keep explicit joint and actuator names in their own namespaces.
    This is advisory discovery metadata, not a control plan or a joint mapping."""
    args=dict(args)
    bodies=args.get("focus_bodies");joints=args.get("focus_joints")
    if not isinstance(bodies,list) or any(not isinstance(x,str) or x not in inventory["bodies"] for x in bodies):
        raise ValueError("Use exact compiled body names: "+str(inventory["bodies"]))
    if not isinstance(joints,list) or any(not isinstance(x,str) for x in joints):
        raise ValueError("Use a list of exact compiled joint names")
    known_joints=set(inventory["joints"]);known_actuators=set(inventory["actuators"])
    unknown=[x for x in joints if x not in known_joints and x not in known_actuators]
    if unknown:raise ValueError("Unknown focus names "+str(unknown)+"; exact joints: "+str(inventory["joints"])+"; exact actuators: "+str(inventory["actuators"]))
    args["focus_joints"]=list(dict.fromkeys(x for x in joints if x in known_joints))
    actuators=list(dict.fromkeys(x for x in joints if x not in known_joints and x in known_actuators))
    if actuators:args["focus_actuators"]=actuators
    return args

def alternate_public_queries(history,limit=3):
    """Reuse only previously executed public atlas terms with no matching rows.
    No PDF text, invented search terms, forced fusion or subject-specific rules."""
    if any(h.get("action",{}).get("tool")=="search_commons" for h in history):return []
    missing=[]
    for h in history:
        a=h.get("action",{});r=h.get("result",{})
        if a.get("tool")!="search_atlas" or not isinstance(r,dict):continue
        if "external_models" not in r or r["external_models"]:continue
        q=a.get("arguments",{}).get("query")
        if isinstance(q,str) and 1<=len(q)<=160 and q not in missing:missing.append(q)
    return missing[:limit]
