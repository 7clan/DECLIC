import copy,unittest
import numpy as np
from test_process_scene import ProcessSceneTests
from app.process_scene_recovery import compile_recovered,point_on_path,prefer_revision

class RecoveryTests(unittest.TestCase):
    def sample(self):
        t,b,p,e=ProcessSceneTests().sample()
        p.update(representation="schematic",reveal=[],regions=[{"id":"space","label":"Functional schematic","center":[0,0,0],"extent":[1,1,1],"style":"hidden","evidence_ids":["p1"]}],
          conduits=[{"id":"route","label":"Conceptual passage","points":[[-.4,0,0],[-.1,.3,0],[.4,.3,0]],"radius":.12,"color":"#ba7777","evidence_ids":["p1"],"pulse":{"stage":1,"strength":.25,"width":.2}}])
        a=p["actors"][0];a.update(anchor="space",route="route",count=2,stagger=.1,internal=True)
        for k,u in zip(a["keyframes"],[0,.5,1]):k.pop("position");k["progress"]=u
        for s in p["stages"]:s["components"]=[]
        return t,b,p,e
    def test_schematic_route_preserves_reference(self):
        t,b,p,e=self.sample();before=copy.deepcopy(t)
        out,r=compile_recovered(t,b,p,e,{})
        self.assertEqual(before,t);self.assertEqual(r["representation"],"schematic")
        self.assertEqual(r["conduit_count"],1);self.assertEqual(r["conduit_pulse_count"],1)
        self.assertEqual(r["geometry_guard"]["status"],"constructed_route_checked")
        self.assertEqual(len(out["phases"]),81)
        self.assertTrue(np.allclose(out["phases"][40]["process_instances"][0]["position"],point_on_path(p["conduits"][0]["points"],.5)))
        self.assertTrue(np.allclose(out["phases"][-1]["process_instances"][0]["position"],[.4,.3,0]))
        self.assertEqual(out["phases"][-1]["world_transforms"],t["phases"][0]["world_transforms"])
    def test_no_shortcut_at_corner(self):
        t,b,p,e=self.sample()
        p["actors"][0]["keyframes"]=[{"phase":0,"progress":0},{"phase":1,"progress":1}]
        out,r=compile_recovered(t,b,p,e,{})
        for phase in out["phases"]:
            pos=phase["process_instances"][0]["position"]
            self.assertTrue(np.allclose(pos,point_on_path(p["conduits"][0]["points"],phase["progress"])))
    def test_reject_too_large_for_constriction(self):
        t,b,p,e=self.sample();p["conduits"][0]["radius"]=.035
        with self.assertRaisesRegex(ValueError,"clearance"):compile_recovered(t,b,p,e,{})
    def test_reject_reference_mixing(self):
        t,b,p,e=self.sample();p["actors"][0]["anchor"]="a"
        with self.assertRaisesRegex(ValueError,"schematic region"):compile_recovered(t,b,p,e,{})
    def test_reject_unbound_conduit(self):
        t,b,p,e=self.sample();p["conduits"].append(dict(p["conduits"][0],id="unused"))
        with self.assertRaisesRegex(ValueError,"carry"):compile_recovered(t,b,p,e,{})
    def test_static_to_scene_recovery(self):
        self.assertTrue(prefer_revision({"decision":"static"},{"coverage":"partial"},{"decision":"scene"},{"coverage":"partial"}))
        self.assertFalse(prefer_revision({"decision":"scene"},{"coverage":"partial"},{"decision":"static"},{"coverage":"adequate"}))
        self.assertFalse(prefer_revision({"decision":"scene"},{"coverage":"partial"},{"decision":"scene"},{"coverage":"partial"}))
        self.assertFalse(prefer_revision({"decision":"static"},{"coverage":"adequate"},{"decision":"scene"},{"coverage":"partial"}))
if __name__=="__main__":unittest.main()
