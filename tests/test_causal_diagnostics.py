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
