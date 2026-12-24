import math
from app.causal_diagnostics import summarize

def frame(p,angle,position,anchor):
    return {"progress":p,"states":{"theta":angle,"unused":p},"events":{},
            "components":{"driver":{"position":[0,0,0],"quaternion":[0,0,math.sin(angle/2),math.cos(angle/2)],"scale":[1,1,1]},
                          "follower":{"position":[0,position,0]},"fixed":{"position":[0,0,0]}},
            "anchor_positions":{"pin":anchor,"pivot":[0,0,0]}}

def fixture():
    data={"state_variables":[{"id":"theta"},{"id":"unused"}],"anchors":[{"id":"pin","component_id":"driver"},{"id":"pivot","component_id":"fixed"}],"constraints":[
        {"id":"turn","type":"driven_rotation","target_component_id":"driver","params":{"state_var_id":"theta"}},
        {"id":"slide","type":"guided_translation","target_component_id":"follower","params":{"driver_anchor_id":"pin"}}]}
    edges=[{"from":"turn","to":"slide","reasons":[{"anchor_id":"pin","field":"driver_anchor_id"}]}]
    return data,edges

def test_stationary_driver_reproduces_archived_failure_pattern():
    data,edges=fixture()
    frames=[frame(i/80,i/80*2*math.pi,0,[0,0,.15]) for i in range(81)]
    r=summarize(data,frames,edges)
    codes={x["code"] for x in r["diagnostics"]}
    assert {"zero_excursion_driver_anchor","blocked_transform_propagation","unused_state_variable"}<=codes
    assert r["anchor_excursion"]["pin"]==0
    assert r["component_excursion"]["driver"]["rotation"]>3

def test_working_linkage_and_fixed_pivot():
    data,edges=fixture()
    frames=[frame(i/80,i/80*2*math.pi,math.sin(i/80*2*math.pi),[math.cos(i/80*2*math.pi),math.sin(i/80*2*math.pi),0]) for i in range(81)]
    r=summarize(data,frames,edges)
    assert not any(x["code"] in ("zero_excursion_driver_anchor","blocked_transform_propagation") for x in r["diagnostics"])
    assert r["anchor_excursion"]["pivot"]==0

def test_indirect_state_and_electrical_material():
    data={"state_variables":[{"id":"t"}],"derived_state_variables":[{"id":"voltage","inputs":["t"]}],"events":[{"id":"lamp","effect":"emissive_pulse","target_component_id":"indicator","predicate":{"inputs":["voltage"]}}]}
    frames=[{"progress":0,"components":{"indicator":{"material":[0,0,0]}},"events":{"lamp":{"active":False}}},{"progress":1,"components":{"indicator":{"material":[1,0,0]}},"events":{"lamp":{"active":True}}}]
    probes=[{"source_id":"t","deltas":{"indicator":{"material":1}}}]
    r=summarize(data,frames,probes=probes)
    assert not r["diagnostics"]
    assert r["state_paths"]["t"]["observable_targets"]==["lamp"]

def test_missing_observables_are_not_zero():
    data={"state_variables":[{"id":"t"}],"constraints":[{"id":"wave","target_component_id":"mesh","type":"spatial_expression","params":{"inputs":["t"]}}]}
    r=summarize(data,[{"components":{"mesh":{"position":[0,0,0]}}}],probes=[{"source_id":"t","deltas":{"mesh":{"position":0}}}])
    assert "geometry.position" not in r["component_excursion"]["mesh"]
    assert not r["diagnostics"]


def test_ownership_inversion_and_stationary_chain_detected_even_without_anchor_edge_motion():
    data={"state_variables":[{"id":"theta","domain":[0,6.28]}],"constraints":[
        {"id":"turn","type":"driven_rotation","target_component_id":"driver","params":{"state_var_id":"theta"}},
        {"id":"slide","type":"guided_translation","target_component_id":"follower","params":{"driver_anchor_id":"pin"}},
        {"id":"join","type":"two_anchor_connection","target_component_id":"link","depends_on":["turn","slide"],"params":{}}],
        "anchors":[{"id":"pin","component_id":"link"}]}
    edges=[{"from":"join","to":"slide","reasons":[{"anchor_id":"pin","field":"driver_anchor_id"}]}]
    inf={"execution_status":"unresolved_preview","ownership_inversions":[{"constraint_id":"slide","target_component_id":"follower","anchor_id":"pin","owner_component_id":"link"}],"dependency_cycles":[{"cycle_constraint_ids":["slide","join"]}],"suppressed_preview_edges":edges}
    frames=[]
    for i in range(81):
        f=frame(i/80,i/80*6.28,0,[0,0,0])
        f["components"]["link"]={"position":[0,0,0],"quaternion":[0,0,0,1],"scale":[1,1,1]}
        frames.append(f)
    r=summarize(data,frames,edges,dependency_inference=inf)
    assert {x["constraint_id"] for x in r["diagnostics"] if x["code"]=="stationary_constrained_component"}=={"slide","join"}
    assert "blocked_by_ownership_inversion" in {x["code"] for x in r["diagnostics"]}
    assert r["dependency_status"]=="unresolved_preview"
    assert any(x["code"]=="unresolved_dependency_preview" for x in summarize(data,[],edges,dependency_inference=inf)["diagnostics"])

def test_stationary_observe_only_constant_state_and_zero_amplitude_excluded():
    data={"state_variables":[{"id":"t","domain":[0,1]}],"constraints":[
        {"id":"measure","type":"fixed_distance","target_component_id":"fixed","depends_on":["t"],"params":{"mode":"observe"}},
        {"id":"hold","type":"guided_translation","target_component_id":"fixed","params":{"mode":"direct_state","state_var_id":"t","amplitude":0}},
        {"id":"move","type":"guided_translation","target_component_id":"fixed","params":{"mode":"direct_state","state_var_id":"t","amplitude":1}}]}
    f=[{"states":{"t":0},"components":{"fixed":{"position":[0,0,0]}}},{"states":{"t":0},"components":{"fixed":{"position":[0,0,0]}}}]
    assert not any(x["code"]=="stationary_constrained_component" for x in summarize(data,f)["diagnostics"])
    f[1]["states"]["t"]=1
    flags=[x["constraint_id"] for x in summarize(data,f)["diagnostics"] if x["code"]=="stationary_constrained_component"]
    assert flags==["move"]

def test_missing_spatial_channel_is_not_stationarity():
    data={"state_variables":[{"id":"t"}],"constraints":[{"id":"bridge","type":"two_anchor_connection","target_component_id":"link","depends_on":["t"],"params":{}}]}
    frames=[{"states":{"t":i},"components":{"link":{"position":[0,0,0]}}} for i in (0,1)]
    assert not any(x["code"]=="stationary_constrained_component" for x in summarize(data,frames)["diagnostics"])


def test_moving_guide_source_conflict_not_blanket_stationary_requirement():
    from app.causal_diagnostics import moving_guide_reference_audit
    data={"anchors":[{"id":"guide","component_id":"carrier"},{"id":"fixed_guide","component_id":"base"},{"id":"tip","component_id":"slider"}],
          "constraints":[{"id":"slide","type":"guided_translation","target_component_id":"slider","params":{"guide_origin":"guide","driver_anchor_id":"guide","guide_axis":[0,1,0],"guide_space":"world","target_anchor_id":"tip"}}]}
    frames=[{"progress":i/80,"components":{"carrier":{"position":[i/80,0,0],"quaternion":[0,0,0,1]},
        "base":{"position":[0,0,0],"quaternion":[0,0,0,1]},"slider":{"position":[i/80,i/80,0]}},
        "anchor_positions":{"guide":[i/80,0,0],"fixed_guide":[0,0,0],"tip":[i/80,i/80,0]}} for i in range(81)]
    rows,flags=moving_guide_reference_audit(data,frames)
    assert rows[0]["status"]=="moving_reference_observed" and not flags
    check={"component_id":"slider","status":"contradicted","direction_measurement":{"axis":[0,1,0],"reference_component_id":None}}
    rows,flags=moving_guide_reference_audit(data,frames,[check])
    assert flags[0]["code"]=="moving_guide_reference" and flags[0]["target_world_lateral_excursion"]==1
    assert flags[0]["stationary_anchor_candidates"][0]["anchor_id"]=="fixed_guide"
    check["direction_measurement"]["reference_component_id"]="carrier"
    assert not moving_guide_reference_audit(data,frames,[check])[1]
    data["constraints"][0]["params"]["guide_origin"]="fixed_guide"
    assert not moving_guide_reference_audit(data,frames,[check])[1]

def test_self_referential_bridge_is_not_external_joint_evidence():
    from app.causal_diagnostics import moving_guide_reference_audit
    data={"anchors":[{"id":"a","component_id":"bridge"},{"id":"b","component_id":"bridge"}],
        "constraints":[{"id":"join","type":"two_anchor_connection","target_component_id":"bridge","params":{"anchor_a_id":"a","anchor_b_id":"b"}}]}
    _,flags=moving_guide_reference_audit(data,[])
    assert flags[0]["code"]=="self_referential_bridge_endpoints"
    data["anchors"][1]["component_id"]="external"
    assert not moving_guide_reference_audit(data,[])[1]
