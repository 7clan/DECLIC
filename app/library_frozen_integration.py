"""Attach computed scientific state tracks to an existing compiled lesson.

The visual pipeline owns the geometry. This compatibility adapter preserves
every original field except the additional library_state_tracks mapping.
Normalized affine clocks are a first, deliberately narrow, cross-domain
capability; physical-time wrap/clamp clocks remain native until supported.
This is equivalence testing, not a new scientific interpretation.
"""
import copy,hashlib,json,math
from .scientific_library import evaluate
from .library_units import matching_units

PREFIX="return api.assembleGraph("

def decode(code):
    if not isinstance(code,str) or not code.startswith(PREFIX) or not code.endswith(");"):raise ValueError("Expected structural assembler payload")
    d=json.loads(code[len(PREFIX):-2])
    if not isinstance(d,dict) or not isinstance(d.get("parts"),list):raise ValueError("Invalid graph")
    return d

def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def integrate(lesson):
    original=decode(lesson["world_code"])
    behavior=original.get("behavior")
    receipts={"geometry_sha256":fingerprint(original["parts"]),"mode":"archived_native_clock_equivalence","scientific_certification":False,"bindings":[]}
    if not behavior or original.get("motion_code"):
        receipts["status"]="unsupported_no_deterministic_behavior";return copy.deepcopy(lesson),receipts
    if behavior.get("clock_mode")!="normalized_domain":
        receipts["status"]="unsupported_clock_mode";return copy.deepcopy(lesson),receipts
    if behavior.get("library_state_tracks"):
        receipts["status"]="already_bound";return copy.deepcopy(lesson),receipts
    calls=[];mapping={}
    for i,state in enumerate(behavior.get("state_variables",[])):
        sid=state["id"];lo,hi=state["domain"];unit=state.get("unit")
        if not unit or not all(type(v) in (int,float) and math.isfinite(v) for v in (lo,hi)) or len(calls)>=16:
            receipts["bindings"].append({"state_id":sid,"status":"unresolved","reason":"Missing unit, invalid domain or capability budget"});continue
        tid="clock_"+str(i)
        calls.append({"id":tid,"capability":"affine","inputs":{"a":{"value":hi-lo,"unit":unit,"provenance":"illustrative","evidence":"Existing compiled state domain; no new scientific claim"},"b":{"value":lo,"unit":unit,"provenance":"illustrative","evidence":"Existing compiled state domain"}},"unit":unit})
        mapping[tid]=state
    workspace=evaluate({"calls":calls})
    tracks={}
    for tid,state in mapping.items():
        vals=workspace["tracks"].get(tid);unit=workspace.get("track_units",{}).get(tid)
        if vals is None or len(vals)!=81 or not matching_units(unit,state.get("unit")):
            receipts["bindings"].append({"state_id":state["id"],"track_id":tid,"status":"unresolved","reason":"Library computation or unit matching failed"});continue
        lo,hi=state["domain"]
        error=max(abs(v-(lo+(hi-lo)*i/80)) for i,v in enumerate(vals))
        if error>1e-10*max(1,abs(lo),abs(hi)):
            receipts["bindings"].append({"state_id":state["id"],"track_id":tid,"status":"unresolved","reason":"Native clock mismatch","error":error});continue
        tracks[state["id"]]=vals
        receipts["bindings"].append({"state_id":state["id"],"track_id":tid,"status":"bound","unit":unit,"max_clock_error":error})
    receipts["workspace"]=workspace
    if not tracks:
        receipts["status"]="no_supported_tracks";return copy.deepcopy(lesson),receipts
    data=copy.deepcopy(original);data["behavior"]["library_state_tracks"]=tracks
    code=PREFIX+json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False)+");"
    if len(code)>24000:
        receipts["status"]="payload_budget_exceeded";return copy.deepcopy(lesson),receipts
    check=decode(code);check["behavior"].pop("library_state_tracks")
    assert check==original,"Integration changed locked compiled geometry or behavior"
    result=copy.deepcopy(lesson);result["world_code"]=code
    receipts.update(status="bound",bound_states=sorted(tracks),geometry_unchanged=True,original_payload_sha256=fingerprint(original),integrated_payload_sha256=fingerprint(data),unbound_native_states=sorted(s["id"] for s in behavior["state_variables"] if s["id"] not in tracks))
    return result,receipts
