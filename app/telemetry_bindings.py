"""Resolve optional measurement references without changing executable physics."""
from copy import deepcopy

METRIC_TYPES={
    "joint_separation":{"two_anchor_connection","fixed_distance"},
    "axis_deviation":{"guided_translation"},
    "link_length_variance":{"two_anchor_connection","fixed_distance"},
    "angular_displacement":{"driven_rotation"},
}
def resolve_telemetry(raw,component_ids):
    """Return normalized copy, audit records, and quarantined probe warnings.

    Match compatible actor IDs or exactly one compatible actor targeting a
    component. Never guess from the mere presence of a single unrelated actor.
    Preserve the original probes in the plan; only compiler IR excludes warnings.
    """
    out=deepcopy(raw);records=[];warnings=[]
    components=set(component_ids)
    states={x["id"] for x in out.get("state_variables",[])+out.get("derived_state_variables",[])}
    for i,t in enumerate(out.get("telemetry_targets",[])):
        source=t["source_id"];metric=t["metric"]
        actors=out.get("events",[]) if metric=="event_activation_count" else [c for c in out.get("constraints",[]) if c.get("type") in METRIC_TYPES.get(metric,set())]
        if metric=="link_length_variance":
            actors=[a for a in actors if not (a.get("type")=="fixed_distance" and a.get("params",{}).get("distance")==0)]
        valid={a["id"] for a in actors}
        if source in valid:continue
        matches=[];status="unresolved_telemetry_reference"
        if source in components:
            matches=[a["id"] for a in actors if a["target_component_id"]==source]
            status="normalized_unique_component_constraint" if metric!="event_activation_count" else "normalized_unique_component_event"
            # Angular displacement has historically supported direct world
            # component rotation. Keep that valid measurement if no driver is
            # declared; multiple drivers are ambiguous for actor telemetry.
            if metric=="angular_displacement" and not matches:continue
        elif metric=="angular_displacement" and source in states:
            matches=[a["id"] for a in actors if a.get("params",{}).get("state_var_id")==source]
            status="normalized_unique_rotation_driver"
        if len(matches)==1:
            t["source_id"]=matches[0]
            records.append({"index":i,"metric":metric,"status":status,"before":source,"after":matches[0]})
        else:
            reason="ambiguous_or_missing_rotation_driver" if metric=="angular_displacement" and source in states else "ambiguous_or_missing_compatible_actor"
            records.append({"index":i,"metric":metric,"status":reason,"before":source,"candidate_ids":matches})
            warnings.append({"owner":"telemetry","field":metric,"value":source,"index":i,"allowed_ids":sorted(valid),
                             "reason":reason,"candidate_ids":matches,"status":"quarantined_from_runtime",
                             "hint":"Reference an exact compatible constraint or event measuring the intended quantity. Unrelated actors are not substitutes."})
    return out,records,warnings
