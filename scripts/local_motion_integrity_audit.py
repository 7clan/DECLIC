"""Advisory local motion telemetry. Local pose changes are not inherited world motion."""
import json,math,sys
from pathlib import Path

def audit(report):
    samples=report.get("scene_phase_samples") or []
    lib=report.get("scientific_library") or {}
    if not samples:return {"status":"unavailable","error":report.get("error"),"scientific_certification":False}
    graphs=[s.get("graph") or {} for s in samples]
    rest={r["id"]:r for r in graphs[0].get("rest_local_transforms",[])}
    frames=[{r["id"]:r for r in g.get("local_transforms",[])} for g in graphs]
    parts={p["id"]:p for p in (lib.get("graph") or {}).get("parts",[])}
    definitions={c["id"]:c for c in (lib.get("blueprint") or {}).get("components",[])}
    def angle(a,b):
        denom=math.sqrt(sum(x*x for x in a)*sum(x*x for x in b))
        if denom<1e-12:return None
        return 2*math.acos(min(1,abs(sum(x*y for x,y in zip(a,b))/denom)))
    records=[]
    for cid,p in parts.items():
        if cid not in rest or any(cid not in f for f in frames):continue
        r=rest[cid];poses=[f[cid] for f in frames]
        angles=[angle(q["quaternion"],r["quaternion"]) for q in poses]
        records.append({"id":cid,"parent":p.get("parent_id"),"source_function":definitions.get(cid,{}).get("function"),"source_basis":definitions.get(cid,{}).get("source_basis"),"local_translation_max":max(math.dist(q["position"],r["position"]) for q in poses),"local_rotation_max_radians":max(x for x in angles if x is not None) if any(x is not None for x in angles) else None,"local_scale_change_max":max(math.dist(q["scale"],r["scale"]) for q in poses),"visibility_changes":sum(q["visible"]!=r["visible"] for q in poses),"review_flags":[flag for flag,yes in [("scale_change_review_deformation",any(math.dist(q["scale"],r["scale"])>1e-5 for q in poses)),("visibility_change_review_disappearance",any(q["visible"]!=r["visible"] for q in poses))] if yes]})
    return {"status":"measured" if len(records)==len(parts) and len(samples)==81 and records else "incomplete","phases":len(samples),"components":records,"note":"Local transforms distinguish directly animated parts from inherited motion. Scale/visibility flags require source review; not automatically errors.","scientific_certification":False}


def solve_anchor_translations(ids, constraints, fixed):
    """Solve explicit point-to-point constraints in a common world frame.
    Each tuple is (child, target, child_world_point, target_world_point).
    No rotations, scale, mesh or topology edits. Inconsistent cycles are
    reported rather than silently accepted. This is a proposal only.
    """
    import numpy as np
    ids=sorted(set(ids)); slots={k:i for i,k in enumerate(ids)}
    unknown=[k for k in ids if k not in fixed]; cols={k:i for i,k in enumerate(unknown)}
    A=np.zeros((len(constraints),len(unknown))); B=np.zeros((len(constraints),3))
    for i,(child,target,p,q) in enumerate(constraints):
        if child==target or child not in slots or target not in slots:raise ValueError("invalid interface")
        if child in cols:A[i,cols[child]]=1
        if target in cols:A[i,cols[target]]=-1
        B[i]=np.asarray(q)-np.asarray(p)
    if not np.isfinite(B).all():raise ValueError("nonfinite anchor")
    delta=np.linalg.lstsq(A,B,rcond=None)[0] if unknown else np.zeros((0,3))
    residual=A@delta-B
    norms=np.linalg.norm(residual,axis=1)
    max_res=float(max(norms,default=0))
    return {"shifts":{k:(delta[cols[k]].tolist() if k in cols else [0.,0.,0.]) for k in ids},
            "constraints":len(constraints),"before_max":float(max(np.linalg.norm(B,axis=1),default=0)),
            "after_max":max_res,"consistent":bool(constraints) and max_res<=1e-7,
            "rank":int(np.linalg.matrix_rank(A)) if A.size else 0}

def anchor_projection(report):
    """Only renderer-measured rest poses and declared zero-gap anchor attachments.
    Bounding-box faces, missing anchors and intentional residual offsets are not
    inferred as point contacts. Do not change the recorded scene.
    """
    import numpy as np
    lib=report.get("scientific_library") or {}
    parts={x["id"]:x for x in (lib.get("graph") or {}).get("parts",[])}
    samples=report.get("scene_phase_samples") or []
    if not samples:return {"status":"unavailable","scientific_certification":False}
    frames={x["id"]:np.asarray(x["matrix_world"],dtype=float).reshape(4,4,order="F") for x in samples[0]["graph"].get("rest_frames",[]) if x.get("matrix_world")}
    rows=[]; skipped=[]
    for k,p in parts.items():
        a=p.get("attachment")
        if not a:continue
        t=a.get("target_id")
        reason=None
        if a.get("face")!="anchor":reason="not_explicit_point_contact"
        elif abs(a.get("gap",0))>1e-7 or any(abs(v)>1e-7 for v in p.get("local_offset",[])):reason="intentional_or_ambiguous_residual_offset"
        elif k not in frames or t not in frames or t not in parts:reason="missing_measured_frame"
        elif not all(isinstance(a.get(x),list) and len(a[x])==3 for x in ("child_anchor","target_anchor")):reason="missing_explicit_points"
        if reason:skipped.append({"id":k,"reason":reason});continue
        def world(cid,xyz):return (frames[cid]@np.array([*xyz,1.]))[:3].tolist()
        rows.append((k,t,world(k,a["child_anchor"]),world(t,a["target_anchor"])))
    # A paired semantic anchor carries a unique explicit contact ID, not
    # inferred nearest-neighbour proximity or generic functional connectivity.
    from collections import defaultdict
    named=defaultdict(list)
    import re
    for k,p in parts.items():
        for anchor in p.get("named_anchors",[]):
            role=anchor.get("functional_role","")
            if re.fullmatch(r"interface:[A-Za-z][A-Za-z0-9_]{0,47}",role) and anchor.get("justification","").strip():
                named[role].append((k,anchor["local_point"]))
    declared={tuple(sorted((c["id"],t))) for c in (lib.get("blueprint") or {}).get("components",[]) for t in c.get("connects_to",[]) if c["id"]!=t}
    for role,items in sorted(named.items()):
        if len(items)!=2 or items[0][0]==items[1][0]:
            skipped.append({"id":role,"reason":"ambiguous_pair"});continue
        (k,p),(t,q)=items
        if tuple(sorted((k,t))) not in declared or k not in frames or t not in frames:
            skipped.append({"id":role,"reason":"not_declared_or_unmeasured"});continue
        if any({r[0],r[1]}=={k,t} for r in rows):
            skipped.append({"id":role,"reason":"existing_pair_preserved"});continue
        def world(cid,xyz):return (frames[cid]@np.array([*xyz,1.]))[:3].tolist()
        rows.append((k,t,world(k,p),world(t,q)))
    ids={v for row in rows for v in row[:2]}; fixed=set();remaining=set(ids)
    # One gauge per connected component; root when available.
    while remaining:
        group={min(remaining)}
        while True:
            expanded=group|{v for row in rows if group.intersection(row[:2]) for v in row[:2]}
            if expanded==group:break
            group=expanded
        remaining-=group
        fixed.add(min(group,key=lambda k:(parts[k].get("parent_id") is not None,k)))
    result=solve_anchor_translations(ids,rows,fixed)
    result.update(status="proposal_only" if rows else "no_explicit_constraints",fixed=sorted(fixed),skipped=skipped,
                  pairs=[{"child":c,"target":t,"before_distance":math.dist(p,q)} for c,t,p,q in rows],
                  applied=False,scientific_certification=False)
    return result

def repeated_parent_offset_audit(report):
    """Advisory only: compare exact parent-local offsets and explicit anchors.
    Never reinterpret arbitrary face placements or modify accepted meshes.
    """
    import numpy as np
    lib=report.get("scientific_library") or {}
    parts={p["id"]:p for p in (lib.get("graph") or {}).get("parts",[])}
    samples=report.get("scene_phase_samples") or []
    frames={f["id"]:np.asarray(f["matrix_world"],dtype=float).reshape(4,4,order="F") for f in (samples[0]["graph"].get("rest_frames",[]) if samples else []) if f.get("matrix_world")}
    rows=[]
    for k,p in parts.items():
        a=p.get("attachment") or {};parent=p.get("parent_id");offset=p.get("local_offset",[])
        ca=a.get("child_anchor");ta=a.get("target_anchor")
        if not(parent and a.get("target_id")==parent and a.get("face") not in (None,"anchor") and a.get("gap",0)==0 and ca==[0,0,0] and offset==ta and len(offset)==3 and any(offset)):continue
        distance=None
        if k in frames and parent in frames:
            x=(frames[k]@np.array([*ca,1.]))[:3]
            y=(frames[parent]@np.array([*ta,1.]))[:3]
            distance=float(np.linalg.norm(x-y))
        rows.append({"child":k,"parent":parent,"face":a["face"],"repeated_offset":offset,"actual_rest_anchor_distance":distance,"candidate_only":True})
    return {"phase_count":len(samples),"candidates":rows,"applied":False,"scientific_certification":False}

def anchor_self_test():
    import numpy as np
    zero=[0.,0.,0.]; x=[1.,0.,0.]; y=[2.,0.,0.]
    a=solve_anchor_translations(["a","b","c"],[("b","a",zero,x),("c","b",zero,x)],{"a"})
    assert a["consistent"] and np.allclose(a["shifts"]["c"],y) and a["before_max"]==1
    b=solve_anchor_translations(["a","b","c"],[("b","a",zero,x),("c","b",zero,x),("a","c",zero,x)],{"a"})
    assert not b["consistent"] and b["after_max"]>0.9
    c=solve_anchor_translations([],[],set())
    assert not c["consistent"] and c["constraints"]==0
    return {"consistent_chain":True,"inconsistent_cycle_rejected":True,"empty_not_passed":True}

if __name__=="__main__":
    p=Path(sys.argv[1]);p.mkdir(exist_ok=True)
    src=p/"results.json"
    result=audit(json.loads(src.read_text())) if src.exists() else {"status":"unavailable","reason":"no result"}
    (p/"local-motion-integrity.json").write_text(json.dumps(result,indent=2));print(json.dumps(result))
    proposal=anchor_projection(json.loads(src.read_text())) if src.exists() else {"status":"unavailable"}
    proposal["self_tests"]=anchor_self_test()
    proposal["repeated_parent_offset_diagnostics"]=repeated_parent_offset_audit(json.loads(src.read_text())) if src.exists() else {"status":"unavailable"}
    (p/"anchor-translation-proposal.json").write_text(json.dumps(proposal,indent=2));print(json.dumps(proposal))
