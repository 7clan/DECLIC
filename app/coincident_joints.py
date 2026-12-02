"""Positional coincidence is distinct from rigid bridge span; no inferred pose solve."""
import copy,math
from itertools import combinations
from collections import Counter
from pydantic import TypeAdapter,ValidationError
from .physical_behavior import Constraint
from .spatial_interfaces import matrix,point
from .motion_diagnostics import finite_vector
from .endpoint_consistency import ABS_TOL

def is_pin(c):
    return isinstance(c,dict) and c.get("type")=="fixed_distance" and isinstance(c.get("params"),dict) and c["params"].get("distance")==0 and all(isinstance(c["params"].get(k),str) for k in ("anchor_a_id","anchor_b_id")) and isinstance(c.get("id"),str) and isinstance(c.get("target_component_id"),str)

def pin_identity(c):
    p=c["params"]
    return (c["id"],c["target_component_id"],*sorted((p["anchor_a_id"],p["anchor_b_id"])))

def pin_ids(data):
    return {pin_identity(c) for c in data.get("constraints",[]) if is_pin(c)}

def normalize_pin_observations(raw,anchors):
    """Only exact degenerate rigid declarations with one canonical target anchor
    and one external anchor qualify. Observe, never add competing translations.
    Conversion is provisional, not a source verification or new physics solve.
    """
    out=copy.deepcopy(raw);records=[]
    if not isinstance(out,dict) or not isinstance(out.get("constraints"),list):return out,records
    inventory={a["id"]:a for a in anchors}
    counts=Counter(c.get("id") for c in out["constraints"] if isinstance(c,dict) and isinstance(c.get("id"),str))
    for i,c in enumerate(out["constraints"]):
        if not isinstance(c,dict) or c.get("type")!="two_anchor_connection":continue
        p=c.get("params")
        if not isinstance(p,dict) or set(p)-{"anchor_a_id","anchor_b_id","local_endpoint_a","local_endpoint_b","stretch_mode"} or p.get("stretch_mode","rigid")!="rigid":continue
        a,b=p.get("local_endpoint_a"),p.get("local_endpoint_b")
        if not finite_vector(a) or not finite_vector(b) or list(a)!=list(b):continue
        aid,bid=p.get("anchor_a_id"),p.get("anchor_b_id")
        if not isinstance(aid,str) or not isinstance(bid,str) or aid==bid or aid not in inventory or bid not in inventory:continue
        if not isinstance(c.get("id"),str) or counts[c["id"]]!=1:continue
        owners=[inventory[x]["component_id"] for x in (aid,bid)]
        if owners[0]==owners[1] or owners.count(c.get("target_component_id"))!=1:continue
        replacement={**c,"type":"fixed_distance","params":{"anchor_a_id":aid,"anchor_b_id":bid,"distance":0,"mode":"observe"}}
        try:TypeAdapter(Constraint).validate_python(replacement)
        except ValidationError:continue
        out["constraints"][i]=replacement
        records.append({"constraint_id":c["id"],"status":"provisional_coincidence_observation","before":copy.deepcopy(c),"after":copy.deepcopy(replacement),"owners":owners})
    return out,records

def pin_geometry_guidance(data,anchors,frames):
    inventory={a["id"]:a for a in anchors};fmap={f["id"]:f for f in frames}
    pins={};rows=[];bridges=[]
    for c in data.get("constraints",[]):
        if not isinstance(c,dict):continue
        p=c.get("params",{})
        if not isinstance(p,dict) or c.get("type") not in ("two_anchor_connection","fixed_distance"):continue
        target=c.get("target_component_id");a,b=p.get("anchor_a_id"),p.get("anchor_b_id")
        if not isinstance(a,str) or not isinstance(b,str) or a not in inventory or b not in inventory:continue
        aa,bb=inventory[a],inventory[b];owners=[aa["component_id"],bb["component_id"]]
        if owners.count(target)==1 and owners[0]!=owners[1] and is_pin(c):
            own,external=(aa,bb) if owners[0]==target else (bb,aa)
            pins.setdefault(target,[]).append((c["id"],own,external))
        if is_pin(c) or c.get("type")=="two_anchor_connection":
            row={"constraint_id":c.get("id"),"target_component_id":target,"anchors":[aa,bb],"target_local_bounds":fmap.get(target,{}).get("local_bounds")}
            try:row["rest_anchor_distance"]=math.dist(*[point(matrix(fmap[x["component_id"]]),x["local_point"]) for x in (aa,bb)])
            except (KeyError,ValueError,TypeError):row["rest_anchor_distance"]=None
            rows.append(row)
    for target,items in pins.items():
        for (i,a,x),(j,b,y) in combinations(items,2):
            if a["id"]==b["id"] or x["id"]==y["id"]:continue
            if not finite_vector(a["local_point"]) or not finite_vector(b["local_point"]):continue
            span=math.dist(a["local_point"],b["local_point"])
            if span<=ABS_TOL:continue
            matches=[c["id"] for c in data.get("constraints",[]) if isinstance(c,dict) and c.get("type")=="two_anchor_connection" and c.get("target_component_id")==target and isinstance(c.get("params"),dict) and sorted([str(c["params"].get("anchor_a_id")),str(c["params"].get("anchor_b_id"))])==sorted([x["id"],y["id"]])]
            bridges.append({"target_component_id":target,"constraint_ids":[i,j],"local_anchor_ids":[a["id"],b["id"]],"external_anchor_ids":[x["id"],y["id"]],"external_owners":[x["component_id"],y["component_id"]],"local_endpoints":[a["local_point"],b["local_point"]],"local_span":span,"target_local_bounds":fmap.get(target,{}).get("local_bounds"),"matching_bridge_ids":matches,"note":"Source review required; bounds do not identify exact joint surfaces. Two independent translations cannot solve a two-pin rigid body."})
    return {"joint_rows":rows,"bridge_candidates":bridges}

def pin_sample_audit(data,frames,geometry=None):
    owners={a["id"]:a["component_id"] for a in data.get("anchors",[])}
    rows=[];flags=[]
    complete=len(frames)==81 and all(isinstance(f.get("progress"),(int,float)) and abs(f["progress"]-i/80)<1e-6 for i,f in enumerate(frames))
    for c in data.get("constraints",[]):
        if not is_pin(c):continue
        p=c["params"];a,b=p["anchor_a_id"],p["anchor_b_id"];o=[owners.get(a),owners.get(b)];values=[]
        for f in frames:
            pts=f.get("anchor_positions",{});x,y=pts.get(a),pts.get(b)
            if finite_vector(x) and finite_vector(y):values.append(math.dist(x,y))
        external=all(o) and o[0]!=o[1] and c["target_component_id"] in o
        peak=max(values,default=None)
        status="unverified" if not external or not complete or len(values)!=81 else "closed_by_samples" if peak<=ABS_TOL else "open_by_samples"
        row={"constraint_id":c["id"],"target_component_id":c["target_component_id"],"identity":list(pin_identity(c)),"anchor_ids":[a,b],"owners":o,"mode":p.get("mode","observe"),"samples":len(values),"peak_separation_scene_units":peak,"status":status}
        rows.append(row)
        if status!="closed_by_samples":flags.append({"code":"coincident_joint_"+status,**row,"note":"Absolute separation; no relative percentage for zero target distance."})
    for b in (geometry or {}).get("bridge_candidates",[]):
        if not b["matching_bridge_ids"]:flags.append({"code":"two_pin_body_requires_pose_review","constraint_id":b["constraint_ids"][0],**b})
    return {"complete_81_phase_scan":complete,"joints":rows,"diagnostics":flags}
