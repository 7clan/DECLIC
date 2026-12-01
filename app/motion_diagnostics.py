"""Measured, dimensionless guide response. No subject-specific assumptions."""
import math

EPS=1e-7
# An advisory investigation threshold, not a universal physical law.
LOW_GAIN=.01
LOW_PROJECTION=.01

def sub(a,b):
    return [x-y for x,y in zip(a,b)]

def norm(a):return math.hypot(*a)
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def finite_vector(a):return isinstance(a,(tuple,list)) and len(a)==3 and all(isinstance(x,(int,float)) and math.isfinite(x) for x in a)
def max_excursion(points):return max((math.dist(points[0],x) for x in points),default=0.)

def guide_motion(data,frames,edges=()):
    """Compare guide-relative anchor displacements in common length units.

    For a moving guide, longitudinal coordinates use the measured instantaneous
    world axis. Relative spatial excursion still includes changes of frame
    orientation; flagging is advisory. A curved or perpendicular driver may
    legitimately produce motion through the nonlinear link equation.
    """
    rows=[];flags=[]
    for c in data.get("constraints",[]):
        p=c.get("params",{});cid=c["id"]
        if c.get("type")!="guided_translation" or not p.get("driver_anchor_id"):continue
        aid=p["driver_anchor_id"];origin=p.get("guide_origin");target=p.get("target_anchor_id")
        if origin is None or target is None:
            rows.append({"constraint_id":cid,"status":"unverified","reason":"guide_or_target_anchor_not_declared"})
            continue
        source=[];dest=[];projections=[];target_projections=[];axis_count=0
        for f in frames:
            a=f.get("anchor_positions",{});v=[a.get(i) for i in (aid,origin,target)]
            if not all(finite_vector(x) for x in v):continue
            s,t=sub(v[0],v[1]),sub(v[2],v[1])
            source.append(s);dest.append(t)
            axis=f.get("guide_axes",{}).get(cid)
            if axis is None and p.get("guide_space")=="world":axis=p.get("guide_axis")
            if finite_vector(axis) and norm(axis)>EPS:
                u=[x/norm(axis) for x in axis];axis_count+=1
                projections.append(dot(s,u));target_projections.append(dot(t,u))
        writers=sorted({e["from"] for e in edges if e["to"]==cid and any(r.get("anchor_id")==aid and r.get("field")=="driver_anchor_id" for r in e.get("reasons",[]))})
        entry={"constraint_id":cid,"target_component_id":c["target_component_id"],"driver_anchor_id":aid,"target_anchor_id":target,"guide_origin":origin,"upstream_driver_constraint_ids":writers,
               "samples":len(source),"axis_samples":axis_count,"status":"unverified","gain_threshold":LOW_GAIN,"projection_threshold":LOW_PROJECTION}
        rows.append(entry)
        if len(source)<2 or len(source)!=len(frames):continue
        sx,tx=max_excursion(source),max_excursion(dest)
        entry.update({"driver_relative_excursion":sx,"target_relative_excursion":tx,"gain":tx/sx if sx>EPS else None})
        if axis_count==len(source):
            sp=max(projections)-min(projections);tp=max(target_projections)-min(target_projections)
            # Span and max excursion both in length units; span/diameter is
            # bounded by one for a fixed axis. Moving frames may exceed one.
            diameter=max(math.dist(x,y) for x in source for y in source)
            entry.update({"driver_axis_projection_span":sp,"target_axis_projection_span":tp,
                          "driver_path_diameter":diameter,"projection_efficiency":sp/diameter if diameter>EPS else None})
        if sx<=EPS:entry["status"]="no_measurable_driver_excursion";continue
        gain=tx/sx
        entry["status"]="suspected_negligible_propagation" if gain<LOW_GAIN else "measurable_response"
        if gain<LOW_GAIN:
            flags.append({"code":"negligible_motion_propagation",**entry,"note":"Review source intent and relative mechanism scale. Small transmission ratios can be physically legitimate; not a scientific rejection."})
            if entry.get("projection_efficiency") is not None and entry["projection_efficiency"]<LOW_PROJECTION:
                flags.append({"code":"low_guide_axis_projection",**entry,"note":"Driver displacement has little axial projection and measured response is negligible. Inspect actual world/local axis alignment and nonlinear linkage; orthogonal motion alone is not an error."})
    return rows,flags
