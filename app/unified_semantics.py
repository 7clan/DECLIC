"""Conservative, nonmutating normalization of generated scientific declarations."""
from copy import deepcopy
import re
import math
from hashlib import sha256

def reconcile_blueprint(raw):
    data=deepcopy(raw);receipts=[]
    for s in data.get("systems",[]):
        if s.get("parent_system_id") and s["parent_system_id"]==s.get("id"):
            receipts.append({"id":s["id"],"field":"parent_system_id","before":s["id"],"after":None,"basis":"self_parent_cannot_describe_containment"})
            s["parent_system_id"]=None
    return data,receipts

def reconcile_references(plan,graph):
    """An empty helper and explicit point-only description can establish a
    candidate reference role, not a replacement for an omitted physical mesh."""
    from .structural_scene3d import Blueprint,Graph
    raw=plan.model_dump(mode="json");g=graph.model_dump(mode="json")
    parts={p["id"]:p for p in g["parts"]};receipts=[]
    for c in raw["components"]:
        p=parts.get(c["id"])
        if not p or not p["helper"] or p["shapes"] or p["module_code"].strip() or p["expose"]:continue
        explicit=c["kind"]=="reference"
        described=bool(re.match(r"(?i)^\s*(?:a\s+)?(?:point location|reference point|coordinate point|geometric point|mathematical point)\b",c["silhouette_profile"]))
        if not (explicit or described):continue
        receipts.append({"id":c["id"],"before":c["kind"],"after":"reference","basis":"point_description_and_existing_empty_helper","source_basis":c["source_basis"],"scientific_verification":"not_performed"})
        c["kind"]="reference"
        if not p["named_anchors"]:
            p["named_anchors"].append({"id":"u_ref_"+sha256(c["id"].encode()).hexdigest()[:24],"local_point":[0,0,0],"origin":"behavior_reconciled","functional_role":"Existing reference coordinate origin","justification":"Existing transform; no new physical interface inferred"})
    return Blueprint.model_validate(raw),Graph.model_validate(g),receipts

def reconcile_declaration(raw):
    data=deepcopy(raw);receipts=[]
    states={s["id"]:s for s in data.get("state_variables",[])}
    for r in data.get("relationships",[]):
        if r.get("kind") not in ("visual_indicator","continuous_stage_motion"):continue
        space=r.get("coordinate_space");sid=r.get("state_id");intervals=r.get("active_intervals",[])
        if not intervals or not all(len(x)==2 and all(isinstance(v,(int,float)) and math.isfinite(v) for v in x) and x[0]<=x[1] for x in intervals):continue
        if space=="normalized_progress" and sid is not None:
            s=states.get(sid)
            if s and list(s.get("domain",[]))==[0,1] and data.get("clock_mode","normalized_domain")=="normalized_domain" and all(0<=a<=b<=1 for a,b in intervals):
                r.pop("state_id",None)
                receipts.append({"id":r["id"],"field":"state_id","before":sid,"after":None,"basis":"identical_normalized_clock"})
        elif space=="physical_time" and sid in states and states[sid]["unit"] in ("s","seconds"):
            r["coordinate_space"]="state_variable"
            receipts.append({"id":r["id"],"field":"coordinate_space","before":space,"after":"state_variable","basis":"explicit_seconds_state"})
    # The legacy expression grammar uses a Python conditional, not if(a,b,c).
    # Parse the three arguments with a bounded AST; never execute source.
    import ast
    for r in data.get("relationships",[]):
        expr=r.get("expression")
        if not isinstance(expr,str) or not expr.strip().startswith("if(") or len(expr)>512:continue
        try:
            t=ast.parse("select"+expr.strip()[2:],mode="eval").body
            if not isinstance(t,ast.Call) or not isinstance(t.func,ast.Name) or t.func.id!="select" or len(t.args)!=3 or t.keywords:continue
            if sum(1 for _ in ast.walk(t))>96:continue
            cond,a,b=map(ast.unparse,t.args)
            new=f"({a}) if ({cond}) else ({b})"
            r["expression"]=new
            receipts.append({"id":r["id"],"field":"expression","before":expr,"after":new,"basis":"three_argument_conditional_syntax_only"})
        except (ValueError,SyntaxError):continue
    return data,receipts

def pulse_envelopes(declaration,anchors,parents,rest,roles):
    """Only a single measured parent hinge with compatible axis can own a
    rotation pulse envelope. Preserve the authored windows and signed peaks."""
    import numpy as np
    from collections import defaultdict
    grouped=defaultdict(list)
    rels=[r.model_dump(mode="json") for r in declaration.relationships]
    for r in rels:
        if r["kind"]=="continuous_stage_motion":grouped[r["component_id"]].append(r)
    out={};receipts=[]
    for body,rows in grouped.items():
        if body not in parents or any(r["channel"] not in ("rotation.x","rotation.y","rotation.z") for r in rows):continue
        if any(r.get("component_id")==body and r["kind"] in ("rotary_actuator","prismatic_slider","linear_actuator","prescribed_motion","deformation_field","elastic_member","transport_path") for r in rels):continue
        incidence=roles[body]["incident_joints"]
        if len(incidence)!=1:continue
        j=incidence[0];joint=next(r for r in rels if r["id"]==j["relationship_id"])
        if joint["kind"]!="revolute_joint" or j["external_owner"]!=parents[body]:continue
        profile={(r["channel"],r["coordinate_space"],r.get("state_id"),r["rest_value"]) for r in rows}
        if len(profile)!=1:continue
        channel,space,state,baseline=next(iter(profile))
        if abs(baseline)>1e-12:continue
        axis=np.eye(3)["xyz".index(channel[-1])]
        n=np.array(joint["axis_world"]);n=n/np.linalg.norm(n)
        if abs(abs(float(np.dot(rest[body][:3,:3]@axis,n)))-1)>1e-8:continue
        intervals=sorted((a,b,r["active_value"],r["id"]) for r in rows for a,b in r["active_intervals"])
        if any(b<=a for a,b,_,_ in intervals) or any(intervals[i][1]>intervals[i+1][0] for i in range(len(intervals)-1)):continue
        out[body]={"axis_local":axis.tolist(),"pivot_anchor_id":j["local_anchor_id"],"coordinate_space":space,"state_id":state,"intervals":intervals}
        receipts.extend({"id":r["id"],"status":"compiled_rigid_pulse","kind":r["kind"],"detail":"Prescribed schematic pulse about existing hinge; source timing and dynamics unverified"} for r in rows)
    return out,receipts

def pulse_angle(envelope,p,values):
    x=p if envelope["coordinate_space"]=="normalized_progress" else values[envelope["state_id"]]
    for a,b,peak,_ in envelope["intervals"]:
        if a<=x<=b:
            t=1-abs(2*(x-a)/(b-a)-1)
            return peak*t*t*(3-2*t)
    return 0.
