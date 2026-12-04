"""Continuation diagnostics; synthetic test, not a PDF benchmark."""
import numpy as np
from scipy.spatial.transform import Rotation
from app.declarative_rigid import solve_rigid_sequence

def test_continuation_diagnostics():
    rest={"ground":{"position":[0,0,0],"quaternion":[0,0,0,1]},"moving":{"position":[1,0,0],"quaternion":[0,0,0,1]}}
    frames=[]
    for theta in np.linspace(0,2*np.pi,81):
        frames.append([{"id":"ground","kind":"fixed","body":"ground","pose":rest["ground"]},{"id":"joint","kind":"coincident","a":"ground","b":"moving","local_a":[0,0,0],"local_b":[-1,0,0]},{"id":"driver","kind":"relative_rotation","a":"ground","b":"moving","quaternion":Rotation.from_rotvec([0,0,theta]).as_quat().tolist()}])
    rows=solve_rigid_sequence(rest,frames)
    assert len(rows)==81 and all(r["satisfied"] for r in rows)
    assert all(not r["continuation_recovery"]["used"] for r in rows)
    assert all(r["continuation_pose_delta"]["max_rotation_radians"]<.1 for r in rows[1:])
    assert all(not r["continuation_pose_delta"]["continuous_branch_certified"] for r in rows[1:])
if __name__=="__main__":
    test_continuation_diagnostics()
    print("81 phase rigid continuation diagnostic check passed")
