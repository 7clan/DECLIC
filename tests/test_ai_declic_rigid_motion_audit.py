"""Synthetic transform fixtures: these test the audit, not generated geometry."""
import math
import numpy as np
from scripts.ai_declic_rigid_motion_audit import audit

def trace(tilt=False):
    phases=np.linspace(0,1,81);theta=math.pi/3*np.sin(2*math.pi*phases);x=.04*theta
    rows=[]
    for p,t,d in zip(phases,theta,x):
        c,s=math.cos(t),math.sin(t)
        R=np.array([[c,0,s],[0,1,0],[-s,0,c]]) if tilt else np.array([[c,-s,0],[s,c,0],[0,0,1]])
        a=np.eye(4);a[:3,:3]=R
        b=np.eye(4);b[0,3]=d
        def mesh(id,m,lo,hi):
            return {"id":id,"name":id,"vertices":100,"visible":True,"matrix_world":m.flatten(order="F").tolist(),"local_bounds":{"min":lo,"max":hi}}
        rows.append({"progress":float(p),"graph":{"transforms":[mesh("disk",a,[-.04,-.04,0],[.04,.04,.02]),mesh("slider",b,[-.15,-.01,0],[.15,.01,.02])],"truncated":False}})
    return rows,theta.tolist(),x.tolist()

def test_correct_axial_rotation_and_translation():
    assert audit(*trace())["status"]=="passed"

def test_correct_scalar_angle_about_wrong_axis_is_rejected():
    out=audit(*trace(tilt=True))
    assert out["status"]=="rejected"
    assert out["rotating_candidates"][0]["angle_error_rad"]<1e-6
    assert out["rotating_candidates"][0]["face_normal_tilt_rad"]>1

def test_wrong_displacement_is_rejected():
    r,t,x=trace()
    for f in r:f["graph"]["transforms"][1]["matrix_world"][12]*=2
    assert audit(r,t,x)["status"]=="rejected"
