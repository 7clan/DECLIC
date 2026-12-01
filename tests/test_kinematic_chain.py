from app.kinematic_chain import downstream_motion_gain

def scan(moving=False):
    return [{"progress":i/80,"anchor_positions":{"joint":[i/80 if moving else 0,0,0]},
             "components":{"follower":{"position":[i/80 if moving else 0,0,0]}}} for i in range(81)]

def test_chain_gain_requires_driver_probe_and_measured_spatial_motion():
    scope={"follower_targets":{"follower":{"constraint_id":"slide","channels":["position"]}},"driver_candidates":{"joint":[{"constraint_id":"driver","transfer_request":{"to_component_id":"rotor"}}]}}
    base={"counterfactual_probes":[{"source_kind":"state","source_id":"theta","target_responses":{"driver":{"rotation":.1}}}]}
    changed={"counterfactual_probes":[{"source_kind":"state","source_id":"theta","target_responses":{"driver":{"rotation":.1}},"deltas":{"follower":{"position":.05}}}]}
    transferred={"joint":"rotor"}
    assert downstream_motion_gain(scope,scan(),scan(True),base,changed,transferred)["passed"]
    assert not downstream_motion_gain(scope,scan(),scan(),base,changed,transferred)["passed"]
    assert not downstream_motion_gain(scope,scan(),scan(True),base,base,transferred)["passed"]
    assert not downstream_motion_gain(scope,scan(),scan(True),base,changed,{"joint":"other"})["passed"]
    assert not downstream_motion_gain(scope,scan(),scan(True)[:-1],base,changed,transferred)["passed"]
    assert not downstream_motion_gain(scope,scan(),scan(True),base,{**changed,"diagnostics":[{"code":"blocked_by_ownership_inversion"}]},transferred)["passed"]
