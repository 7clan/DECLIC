"""Replay-only compiler for visual relationships alongside solved rigid poses.

Do not run archived module_code in Node. A measured-frame Object3D replay is
distinct from rendering the authored meshes and inspecting a real video.
"""
from .mechanism_compiler import MechanismGraph,compile_relationships
from copy import deepcopy
from hashlib import sha256

VISUAL={"continuous_stage_motion","prescribed_motion","deformation_field","transport_path","visual_indicator","elastic_member"}

def build_runtime_behavior(raw,report,semantic=False):
    meta=report["runtime_metadata"]
    raw=deepcopy(raw)
    if semantic:
        from .unified_semantics import reconcile_declaration
        raw,_=reconcile_declaration(raw)
    anchors=deepcopy(meta["anchors"]);known={a["id"]:a for a in anchors}
    waypoint_receipts=[]
    for r in raw.get("relationships",[]):
        if r["kind"]!="transport_path":continue
        for i,key in enumerate(r["waypoint_anchor_ids"]):
            if key in known or key not in meta["parents"] or key==r["component_id"]:continue
            candidates=[a for a in anchors if a["component_id"]==key and all(abs(x)<=1e-12 for x in a["local_point"])]
            if len(candidates)>1:continue
            aid=candidates[0]["id"] if candidates else "u_waypoint_"+sha256(key.encode()).hexdigest()[:24]
            if aid not in known:
                a={"id":aid,"component_id":key,"local_point":[0.,0.,0.]};anchors.append(a);known[aid]=a
            r["waypoint_anchor_ids"][i]=aid
            waypoint_receipts.append({"id":r["id"],"status":"unverified_schematic_waypoint","kind":"transport_path","detail":"Exact structural origin "+key+" used as schematic waypoint; physical flow port not verified","anchor_id":aid})
    # The existing compiled runtime consumes only the declared safe IR.
    # Each nonrigid relationship is independently compiled so one malformed
    # relationship cannot conceal the others. Cross-writer conflicts are
    # reported and excluded, not silently accepted.
    base={**{k:v for k,v in raw.items() if k!="geometric_parameter_bindings"},
        "governing_equations":[]}
    # Validate the nonempty source relationships before extracting state metadata.
    d=MechanismGraph.model_validate(base)
    states=[s.model_dump(mode="json") for s in d.state_variables]
    data={"state_variables":states,"derived_state_variables":[],"constraints":[],"events":[],
          "anchors":anchors,"execution_order":[s["id"] for s in states],
          "clock_mode":d.clock_mode,"duration_seconds":d.duration_seconds}
    rigid_pulses={r["id"]:r for r in report.get("rigid_pulse_receipts",[])}
    receipts=list(waypoint_receipts)+list(rigid_pulses.values());written=set();pulse_groups={}
    for r in raw.get("relationships",[]):
        if r["kind"] not in VISUAL or r["id"] in rigid_pulses:continue
        try:
            declaration=MechanismGraph.model_validate({**base,"relationships":[r]})
            _,ir,_=compile_relationships(declaration,anchors,meta["parents"],meta["rest_frames"])
            # A relationship may require extra bound anchors or derived
            # states. Such cases must have an executable binding first.
            known={a["id"] for a in data["anchors"]}
            if any(a["id"] not in known for a in ir.get("anchors",[])):raise ValueError("Additional visual interface unresolved")
            if ir.get("derived_state_variables"):raise ValueError("Visual relationship requires separately compiled derived states")
            if r["kind"] in ("continuous_stage_motion","prescribed_motion","elastic_member","deformation_field","transport_path") and r["component_id"] in meta["pose_ids"]:
                raise ValueError("Visual transform conflicts with rigid solver ownership")
            nodes=[*ir.get("constraints",[]),*ir.get("events",[])]
            new_ids={n["id"] for n in nodes}
            if new_ids & set(data["execution_order"]):raise ValueError("Duplicate visual execution node")
            channels={(n["target_component_id"],n.get("params",{}).get("target_property") or n.get("effect_params",{}).get("property") or n.get("type") or n.get("effect")) for n in nodes}
            if r["kind"]=="continuous_stage_motion":
                key=(r["component_id"],r["channel"])
                group=pulse_groups.get(key)
                profile=(r["coordinate_space"],r.get("state_id"),r["rest_value"])
                intervals=[tuple(x) for x in r["active_intervals"]]
                if group is not None:
                    if profile!=group["profile"]:raise ValueError("Incompatible stage clocks or rest values")
                    for a,b in intervals:
                        if any(max(a,c)<min(b,d) for c,d in group["intervals"]):raise ValueError("Overlapping stage pulses")
                if channels & written and group is None:raise ValueError("Overlapping visual writers")
                if group is None:group=pulse_groups[key]={"profile":profile,"intervals":[],"event_ids":[]}
                group["intervals"].extend(intervals)
                group["event_ids"].extend(e["id"] for e in ir.get("events",[]))
            elif channels & written:raise ValueError("Overlapping visual writers")
            written|=channels
            for k in ("constraints","events"):data[k].extend(ir.get(k,[]))
            data["execution_order"].extend(x for x in ir["execution_order"] if x in new_ids)
            receipts.append({"id":r["id"],"status":"compiled","kind":r["kind"]})
        except (ValueError,KeyError,TypeError,ArithmeticError) as e:
            receipts.append({"id":r["id"],"status":"unverified_visual_relationship","kind":r["kind"],"detail":str(e)})
    data["replay_pulse_groups"]=[g["event_ids"] for g in pulse_groups.values() if len(g["event_ids"])>1]
    report["runtime_visual_diagnostics"]=receipts
    return data
