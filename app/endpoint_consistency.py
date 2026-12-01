"""World-space interface consistency and advisory comparative residuals.

No mesh, anchor, state or declared physical length is modified. A projected
local AABB is an upper bound on the mesh span, not an exact surface or joint.
"""
from itertools import product
import math
import numpy as np
from .spatial_interfaces import matrix, point

ABS_TOL = 1e-7
REL_TOL = 1e-3

def tolerance(length):
    return ABS_TOL + REL_TOL * abs(length)

def pair(a,b):
    return tuple(sorted((a,b)))

def length_sources(data):
    sources={}
    for c in data.get("constraints",[]):
        p=c["params"]
        if c["type"]=="guided_translation" and p.get("driver_anchor_id"):
            key=pair(p["driver_anchor_id"],p["target_anchor_id"])
            value=p["link_length"]
        elif c["type"]=="fixed_distance":
            key=pair(p["anchor_a_id"],p["anchor_b_id"])
            value=p["distance"]
        else:continue
        sources.setdefault(key,[]).append({"constraint_id":c["id"],"length":value,"type":c["type"]})
    return sources

def endpoint_audit(data,frames):
    """Evaluate affine rest frames from the actual assembled renderer."""
    anchor_map={a["id"]:a for a in data.get("anchors",[])}
    frame_map={f["id"]:f for f in frames}
    sources=length_sources(data)
    records=[];flags=[]
    def world(i):
        a=anchor_map[i]
        return np.asarray(point(matrix(frame_map[a["component_id"]]),a["local_point"]))
    for c in data.get("constraints",[]):
        if c["type"]!="two_anchor_connection":continue
        p=c["params"];cid=c["id"];target=c["target_component_id"]
        entry={"constraint_id":cid,"target_component_id":target,"stretch_mode":p["stretch_mode"],
               "anchor_ids":[p["anchor_a_id"],p["anchor_b_id"]],
               "local_endpoints":[p["local_endpoint_a"],p["local_endpoint_b"]],
               "declared_lengths":sources.get(pair(p["anchor_a_id"],p["anchor_b_id"]),[])}
        records.append(entry)
        try:
            m=matrix(frame_map[target]);a,b=world(p["anchor_a_id"]),world(p["anchor_b_id"])
            ea,eb=(np.asarray(point(m,p[k])) for k in ("local_endpoint_a","local_endpoint_b"))
            span=float(np.linalg.norm(eb-ea));rest=float(np.linalg.norm(b-a))
            entry.update({"world_anchor_points":[a.tolist(),b.tolist()],"world_endpoint_points":[ea.tolist(),eb.tolist()],
                          "world_endpoint_span":span,"rest_anchor_distance":rest,
                          "rest_joint_separation":[float(np.linalg.norm(a-ea)),float(np.linalg.norm(b-eb))]})
            bounds=frame_map[target].get("local_bounds")
            if span>ABS_TOL and bounds is not None:
                axis=(eb-ea)/span
                corners=[np.asarray(point(m,q)) for q in product(*zip(bounds["min"],bounds["max"]))]
                projections=[float(np.dot(q-ea,axis)) for q in corners]
                lo,hi=min(projections),max(projections)
                entry.update({"projected_aabb_span_upper_bound":hi-lo,"projected_aabb_interval_from_endpoint_a":[lo,hi],
                              "endpoint_axial_outside_aabb":[max(0.,lo,-hi),max(0.,lo-span,span-hi)]})
            else:entry["mesh_extent_status"]="unavailable_or_degenerate"
            # Rest gaps may be corrected by runtime posing. Do not grade them as dynamic residuals.
            if p["stretch_mode"]!="rigid":continue
            if span<=ABS_TOL:flags.append({"code":"degenerate_world_endpoint_span","constraint_id":cid})
            lengths=entry["declared_lengths"]
            if lengths and max(s["length"] for s in lengths)-min(s["length"] for s in lengths)>tolerance(max(s["length"] for s in lengths)):
                flags.append({"code":"conflicting_declared_link_lengths","constraint_id":cid,"sources":lengths})
            for source in lengths:
                required=source["length"];error=abs(span-required)
                common={"constraint_id":cid,"target_component_id":target,"length_source":source,"world_endpoint_span":span,
                        "required_length":required,"anchor_ids":entry["anchor_ids"],"local_endpoints":entry["local_endpoints"]}
                if error>tolerance(required):
                    flags.append({"code":"rigid_endpoint_span_mismatch",**common,"absolute_error":error})
                bound=entry.get("projected_aabb_span_upper_bound")
                if bound is not None and required-bound>tolerance(required):
                    flags.append({"code":"rigid_mesh_span_insufficient",**common,"projected_aabb_span_upper_bound":bound,"shortfall":required-bound,
                                  "note":"Virtual extensions may be legitimate; verify the source and physical interface."})
        except (KeyError,ValueError,TypeError) as exc:
            entry["measurement_error"]=str(exc)
    return {"connections":records,"diagnostics":flags,
            "tolerance":{"absolute_scene_units":ABS_TOL,"relative_fraction":REL_TOL},
            "note":"Rest pose distances and projected AABB upper bounds are advisory. They do not prove geometry occupancy or correct physical length. No automatic rescaling."}

def dynamic_audit(data,frames):
    """Actual sampled rigid-connection residuals, independent of rest assumptions."""
    records=[];flags=[]
    for c in data.get("constraints",[]):
        if c["type"]!="two_anchor_connection" or c["params"]["stretch_mode"]!="rigid":continue
        cid=c["id"];observed=[]
        for f in frames:
            v=f.get("measurements",{}).get(cid,{})
            required=v.get("required_link_length")
            if not isinstance(required,(int,float)) or not math.isfinite(required) or required<=ABS_TOL:continue
            for metric in ("joint_separation_a","joint_separation_b","length_residual"):
                x=v.get(metric)
                if isinstance(x,(int,float)) and math.isfinite(x):
                    observed.append({"phase":f["progress"],"metric":metric,"absolute_error":abs(x),"required_length":required,"relative_error":abs(x)/required})
        metrics={}
        for metric in ("joint_separation_a","joint_separation_b","length_residual"):
            vals=[v for v in observed if v["metric"]==metric]
            if not vals:continue
            absolute=max(vals,key=lambda v:v["absolute_error"])
            relative=max(vals,key=lambda v:v["relative_error"])
            metrics[metric]={"peak_absolute":absolute["absolute_error"],"peak_relative":relative["relative_error"],
                             "absolute_peak_phase":absolute["phase"],"relative_peak_phase":relative["phase"],"samples":len(vals)}
            if any(v["absolute_error"]>tolerance(v["required_length"]) for v in vals):
                flags.append({"code":"sampled_rigid_connection_residual","constraint_id":cid,"metric":metric,**metrics[metric]})
        records.append({"constraint_id":cid,"target_component_id":c["target_component_id"],"metrics":metrics})
    return {"sample_count":len(frames),"connections":records,"diagnostics":flags,
            "note":"Only observed finite values with positive required length are measured; missing measurements are not a zero residual."}

def connection_signature(c):
    p=c["params"]
    # Ordered endpoints: swapping A/B changes the meaning of joint residuals.
    return (c["target_component_id"],c["type"],p.get("stretch_mode"),p.get("anchor_a_id"),p.get("anchor_b_id"))

def compare_residuals(before_data,after_data,before,after):
    """Compare uniquely matched rigid interfaces at identical normalized phases.

    Both absolute and relative errors are exposed; relative error is used for
    regression classification because regenerated scenes may differ in scale.
    """
    def index(data):
        out={}
        for c in data.get("constraints",[]):
            if c["type"]=="two_anchor_connection" and c["params"]["stretch_mode"]=="rigid":
                out.setdefault(connection_signature(c),[]).append(c["id"])
        return out
    a,b=index(before_data),index(after_data)
    earlier={round(f["progress"],9):f for f in before};later={round(f["progress"],9):f for f in after}
    phases=sorted(earlier.keys()&later.keys())
    complete=len(phases)==81 and len(earlier)==len(later)==81 and phases[0]==0 and phases[-1]==1
    matched=[];unmatched=[];regressions=[];improvements=[]
    for key in sorted(a.keys()|b.keys()):
        if len(a.get(key,[]))!=1 or len(b.get(key,[]))!=1:
            unmatched.append({"signature":list(key),"original_ids":a.get(key,[]),"refined_ids":b.get(key,[])})
            continue
        aid,bid=a[key][0],b[key][0];entry={"original_constraint_id":aid,"refined_constraint_id":bid,"signature":list(key),"metrics":{}}
        matched.append(entry)
        for metric in ("joint_separation_a","joint_separation_b","length_residual"):
            series=[]
            for t in phases:
                va=earlier[t].get("measurements",{}).get(aid,{});vb=later[t].get("measurements",{}).get(bid,{})
                vals=[va.get(metric),vb.get(metric),va.get("required_link_length"),vb.get("required_link_length")]
                if not all(isinstance(x,(int,float)) and math.isfinite(x) for x in vals) or min(vals[2:])<=ABS_TOL:continue
                x,y,ra,rb=vals;series.append((t,abs(x),abs(y),abs(x)/ra,abs(y)/rb))
            if not series:continue
            oa=max(series,key=lambda q:q[1]);ob=max(series,key=lambda q:q[2]);na=max(series,key=lambda q:q[3]);nb=max(series,key=lambda q:q[4])
            delta=nb[4]-na[3]
            status="incomplete" if not complete or len(series)!=len(phases) else "regressed" if delta>REL_TOL else "improved" if delta<-REL_TOL else "unchanged"
            value={"status":status,"original_peak_absolute":oa[1],"refined_peak_absolute":ob[2],
                   "original_peak_relative":na[3],"refined_peak_relative":nb[4],"relative_error_delta":delta,
                   "original_peak_phase":na[0],"refined_peak_phase":nb[0],"matched_samples":len(series)}
            entry["metrics"][metric]=value
            detail={"original_constraint_id":aid,"refined_constraint_id":bid,"metric":metric,**value}
            if status=="regressed":regressions.append(detail)
            elif status=="improved":improvements.append(detail)
    preference="original_for_matched_rigid_metrics" if regressions and not improvements else "refined_for_matched_rigid_metrics" if improvements and not regressions else "no_unambiguous_preference"
    return {"matched_phases":len(phases),"complete_phase_alignment":complete,"matched_connections":matched,"unmatched_connections":unmatched,
            "regressions":regressions,"improvements":improvements,"mechanical_preference":preference,
            "retained_candidates":["original","refined"],"scientific_verification":"not_performed",
            "note":"Relative residual peaks compare matching normalized phases, not necessarily identical physical time or source stages. Preference is limited to measured rigid interfaces, never an overall model verdict. Preserve both artifacts."}
