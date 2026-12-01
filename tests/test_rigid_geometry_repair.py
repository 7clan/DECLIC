import math
from app.rigid_geometry_repair import unchanged_motion,select_geometry_candidate

def scan(delta=0):
    return [{"progress":i/80,"states":{"clock":i/80},"events":{},"components":{"driver":{"position":[delta,0,0],"quaternion":[0,0,0,1],"scale":[1,1,1],"visible":True},"connector":{"position":[delta,0,0],"quaternion":[0,0,0,1],"scale":[1,1,1],"visible":True}}} for i in range(81)]

def test_geometry_repair_requires_unchanged_driver_and_full_motion_scan():
    assert unchanged_motion(scan(),scan(),["connector"])["passed"]
    assert not unchanged_motion(scan(),scan(.1),["connector"])["passed"]
    assert not unchanged_motion(scan(),scan()[:-1],["connector"])["passed"]

def test_geometry_selection_requires_actual_closure_and_source_non_regression():
    common={"complete_81_phase_scan":True,"measurement_errors":0,"missing_rigid_measurements":[],"required_rigid_connections":[["join","connector"]]}
    old={**common,"max_relative_joint_separation":2/3,"max_relative_rigid_link_residual":2/3}
    new={**common,"max_relative_joint_separation":0.0001,"max_relative_rigid_link_residual":0.0001}
    cov={"checks":[{"requirement_id":"rotation","status":"supported_by_samples","stage_id":None}]}
    good={"passed":True,"reasons":[]}
    compare={"complete_phase_alignment":True,"matched_connections":[{"metrics":{k:{"matched_samples":81} for k in ("joint_separation_a","joint_separation_b","length_residual")}}],"unmatched_connections":[],"regressions":[]}
    def selection(s,c=cov):return select_geometry_candidate(old,s,cov,c,{}, {},good,good,compare)
    assert selection(new)["selected"]
    assert not selection({**new,"max_relative_joint_separation":.01})["selected"]
    assert not selection({**new,"max_relative_rigid_link_residual":.01})["selected"]
    assert not selection(new,{"checks":[{"requirement_id":"rotation","status":"contradicted","stage_id":None}]})["selected"]
