"""Bounded, typed repair scopes for failed scientific intent compilation.

A patch can replace only explicitly diagnosed fields. It is not a scientific
repair algorithm: the model must supply a correction and the ordinary compiler
must independently validate it. No clipping, guessed parameters, or deletions.
"""
import copy
from pydantic import ValidationError
from .physical_behavior import PhysicalBehaviorModel
from .scientific_intent_compiler import normalize_intent

def repair_scope(raw,diagnostic,normalize_events):
    try:
        candidate,_=normalize_intent(raw)
        b,_=normalize_events(candidate["behavior"])
    except (ValueError,TypeError,AttributeError,KeyError):
        return None
    try:
        PhysicalBehaviorModel.model_validate(b)
    except ValidationError as exc:
        slots={};issues=[]
        for err in exc.errors(include_input=False,include_context=False,include_url=False):
            loc=err["loc"]
            # Only local parameter/window defects with stable constraint identities.
            if len(loc)<4 or loc[0]!="constraints" or type(loc[1]) is not int or loc[3] not in ("params","active_windows"):
                return None
            i=loc[1];field=loc[3]
            if not isinstance(b.get("constraints"),list) or not 0<=i<len(b["constraints"]):return None
            row=b["constraints"][i]
            if not isinstance(row,dict) or not isinstance(row.get("id"),str) or field not in row:return None
            sid="constraint:"+row["id"]+":"+field
            path=["behavior","constraints",i,field]
            if sid in slots and slots[sid]["path"]!=path:return None
            slots[sid]={"path":path,"current":copy.deepcopy(row[field]),"constraint_type":row.get("type"),"target_component_id":row.get("target_component_id")}
            issues.append({"slot":sid,"location":list(loc),"message":err["msg"]})
        if not slots or len(slots)>12:return None
        return {"kind":"physical_fields","candidate":candidate,"slots":slots,"issues":issues}
    except (ValueError,TypeError):
        return None
    # Keep all behavior fields fixed when correcting numerical workspace or
    # binding errors. If that is insufficient, a subsequent full repair may
    # explicitly revisit the state definitions, never fabricate them here.
    if isinstance(diagnostic,str) and diagnostic.startswith(("NUMERICAL_SCHEMA:","NUMERICAL_DEPENDENCY:","NUMERICAL_PLAN:","TRACK_BINDING:","STATE_OWNERSHIP:","NUMERICAL_INTENT:")):
        if not all(k in candidate for k in ("library_plan","state_bindings")):return None
        slots={k:{"path":[k],"current":copy.deepcopy(candidate[k])} for k in ("library_plan","state_bindings")}
        return {"kind":"numerical_fields","candidate":candidate,"slots":slots,"issues":[{"message":diagnostic[:4000]}]}
    return None

def apply_scoped_patch(scope,patch):
    if not isinstance(patch,dict) or set(patch)!={"edits"} or not isinstance(patch["edits"],list):
        raise ValueError("Return exactly an edits array")
    slots=scope["slots"];edits=patch["edits"]
    if not 1<=len(edits)<=len(slots):raise ValueError("Repair edit count out of scope")
    result=copy.deepcopy(scope["candidate"]);seen=set()
    for row in edits:
        if not isinstance(row,dict) or set(row)!={"slot","value"} or not isinstance(row["slot"],str) or row["slot"] not in slots or row["slot"] in seen:
            raise ValueError("Unknown or duplicate repair slot")
        sid=row["slot"];seen.add(sid);path=slots[sid]["path"]
        value=copy.deepcopy(row["value"])
        if path[-1] in ("params","library_plan") and not isinstance(value,dict):raise ValueError("Expected object replacement")
        if path[-1]=="state_bindings" and not isinstance(value,list):raise ValueError("Expected binding array")
        if path[-1]=="active_windows" and value is not None and not isinstance(value,list):raise ValueError("Expected normalized interval array or null")
        parent=result
        for key in path[:-1]:parent=parent[key]
        if parent[path[-1]]==value:raise ValueError("No change to diagnosed field")
        parent[path[-1]]=value
    return result

def public_scope(scope):
    return {k:v for k,v in scope.items() if k!="candidate"}
