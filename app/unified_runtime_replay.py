"""Replay-only compiler for visual relationships alongside solved rigid poses.

Do not run archived module_code in Node. A measured-frame Object3D replay is
distinct from rendering the authored meshes and inspecting a real video.
"""
from .mechanism_compiler import MechanismGraph,compile_relationships

VISUAL={"continuous_stage_motion","prescribed_motion","deformation_field","transport_path","visual_indicator","elastic_member"}

def build_runtime_behavior(raw,report):
    meta=report["runtime_metadata"]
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
          "anchors":meta["anchors"],"execution_order":[s["id"] for s in states],
          "clock_mode":d.clock_mode,"duration_seconds":d.duration_seconds}
    receipts=[];written=set()
    for r in raw.get("relationships",[]):
        if r["kind"] not in VISUAL:continue
        try:
            declaration=MechanismGraph.model_validate({**base,"relationships":[r]})
            _,ir,_=compile_relationships(declaration,meta["anchors"],meta["parents"],meta["rest_frames"])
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
            if channels & written:raise ValueError("Overlapping visual writers")
            written|=channels
            for k in ("constraints","events"):data[k].extend(ir.get(k,[]))
            data["execution_order"].extend(x for x in ir["execution_order"] if x in new_ids)
            receipts.append({"id":r["id"],"status":"compiled","kind":r["kind"]})
        except (ValueError,KeyError,TypeError,ArithmeticError) as e:
            receipts.append({"id":r["id"],"status":"unverified_visual_relationship","kind":r["kind"],"detail":str(e)})
    report["runtime_visual_diagnostics"]=receipts
    return data
