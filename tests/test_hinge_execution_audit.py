import math,pytest
from app.hinge_execution_audit import *
def test_child_relative_rotation_is_not_inherited_world_motion():
    parts=[{"id":"root","parent_id":None},{"id":"joint","parent_id":"root"}]
    actions=[{"kind":"hinge","target":"joint","params":{"local_axis":[0,0,1]}}]
    samples=[]
    for i in range(81):
        p=i/80;q=axisangle([0,0,1],p);r=mul(q,axisangle([0,0,1],2*p))
        samples.append({"progress":p,"graph":{"transforms":[{"id":"root","quaternion":q,"scale":[1,1,1]},{"id":"joint","quaternion":r,"scale":[1,1,1]}],"behavior":{"measurements":{"motion0":{"commanded_angle_rad":2*p}}}}})
    assert audit_hinges(parts,actions,samples)["hinges"][0]["status"]=="matches_declared_relative_rotation"
    samples[40]["graph"]["transforms"][1]["quaternion"]=(0,0,0,1)
    assert audit_hinges(parts,actions,samples)["hinges"][0]["status"]=="rotation_mismatch"
    samples[40]["graph"]["transforms"][0]["scale"]=[1,2,1]
    assert audit_hinges(parts,actions,samples)["hinges"][0]["status"]=="unverified"
