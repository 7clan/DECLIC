import unittest
import numpy as np
import trimesh
from app.process_geometry import loops_for,inspect_geometry,audit_scene,hits

def sample(positions,open_top=False):
    m=trimesh.creation.box()
    if open_top:
        m.update_faces(m.face_normals[:,2]<.9)
    data={"a":{"vertices":np.asarray(m.vertices),"faces":np.asarray(m.faces),"base":np.eye(4),"bounds":m.bounds,"loops":loops_for(m)}}
    actor={"id":"material","shape":"sphere","size":[.08,.08,.08],"anchor":"a","count":1}
    phases=[{"world_transforms":{"a":np.eye(4).tolist()},"process_instances":[{"id":"material:0","actor":"material","position":p,"scale":1,"visible":True}]} for p in positions]
    track={"process_scene":{"actors":[actor]},"phases":phases}
    plan={"actors":[{"id":"material","anchor":"a","internal":True,"keyframes":[{"anchor":"a"}]}]}
    return data,track,plan

class GeometryTests(unittest.TestCase):
    def test_real_opening(self):
        d,t,p=sample([[0,0,.7],[0,0,.55],[0,0,.4],[0,0,.2],[0,0,0]],True)
        self.assertEqual(len(d["a"]["loops"]),1)
        result=audit_scene(d,t,p)
        self.assertEqual(result["status"],"checked",result)
        self.assertTrue(result["paths"][0]["geometric_opening_transitions"])
    def test_wall_crossing(self):
        d,t,p=sample([[.7,0,0],[.55,0,0],[.4,0,0],[0,0,0]],True)
        r=audit_scene(d,t,p)
        self.assertEqual(r["status"],"rejected")
        self.assertTrue(r["paths"][0]["surface_crossings"])
    def test_radius_intersects_wall(self):
        d,t,p=sample([[.48,0,.1],[.48,0,0],[.48,0,-.1]])
        r=audit_scene(d,t,p)
        self.assertEqual(r["status"],"rejected")
        self.assertGreater(r["paths"][0]["clearance_failure_count"],0)
    def test_interior_motion(self):
        d,t,p=sample([[0,0,.2],[0,0,.1],[0,0,0]])
        self.assertEqual(audit_scene(d,t,p)["status"],"checked")
    def test_outside_not_interior(self):
        d,t,p=sample([[0,0,.8],[0,0,.7],[0,0,.6]])
        self.assertEqual(audit_scene(d,t,p)["status"],"rejected")
    def test_hidden_actor_not_accepted_as_entry(self):
        d,t,p=sample([[0,0,.8],[0,0,.7],[0,0,.6]])
        for phase in t["phases"]:phase["process_instances"][0]["visible"]=False
        self.assertEqual(audit_scene(d,t,p)["status"],"rejected")
    def test_geometry_inventory(self):
        d,t,p=sample([[0,0,0]],True)
        r=inspect_geometry(d)["a"]
        self.assertTrue(r["envelope_classifiable"])
        self.assertEqual(len(r["boundary_loops"]),1)
        self.assertGreater(len(r["interior_envelope_samples"]),0)
if __name__=="__main__":unittest.main()
