import unittest,copy
from app.illustrative_motion import compile_motion
def fixture():
    I=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
    track={"meshes":{"a":{},"b":{}},"surface_ranges":{"a":[["shared",0,1]],"b":[["shared",0,1]]},"phases":[{"progress":0,"time":0,"world_transforms":{"a":I,"b":I}}]}
    evidence={"p1":{"page":1,"quote":"A source process passage."}}
    plan={"decision":"animate","reason":"Qualitative motion supported by source","limitations":["No physical solver"],"evidence_ids":["p1"],"duration":4,"groups":[{"components":["a","b"],"pivot":[0,0,0],"keyframes":[{"phase":0,"scale":[1,1,1],"shift":[0,0,0]},{"phase":.5,"scale":[1.1,1.1,1.1],"shift":[0,0,0]},{"phase":1,"scale":[1,1,1],"shift":[0,0,0]}]}]}
    return track,plan,evidence
class MotionTests(unittest.TestCase):
    def test_rest_and_source_preserved(self):
        t,p,e=fixture();orig=copy.deepcopy(t);out,r=compile_motion(t,p,e)
        self.assertEqual(t,orig);self.assertEqual(len(out["phases"]),81)
        self.assertEqual(out["phases"][0]["world_transforms"],t["phases"][0]["world_transforms"])
        self.assertEqual(out["phases"][-1]["world_transforms"],t["phases"][0]["world_transforms"])
        self.assertGreater(r["max_transform_change"],0);self.assertFalse(r["solver_executed"])
    def test_shared_surfaces(self):
        t,p,e=fixture();p["groups"][0]["components"]=["a"]
        with self.assertRaises(ValueError):compile_motion(t,p,e)
    def test_invented_component(self):
        t,p,e=fixture();p["groups"][0]["components"]=["a","b","missing"]
        with self.assertRaises(ValueError):compile_motion(t,p,e)
    def test_missing_evidence(self):
        t,p,e=fixture();p["evidence_ids"]=["unknown"]
        with self.assertRaises(ValueError):compile_motion(t,p,e)
    def test_invalid_endpoint(self):
        t,p,e=fixture();p["groups"][0]["keyframes"][-1]["scale"]=[1.1,1,1]
        with self.assertRaises(ValueError):compile_motion(t,p,e)
    def test_no_motion(self):
        t,p,e=fixture();p["groups"][0]["keyframes"][1]["scale"]=[1,1,1]
        with self.assertRaises(ValueError):compile_motion(t,p,e)
    def test_static_allowed(self):
        t,p,e=fixture();p.update(decision="static",groups=[])
        out,r=compile_motion(t,p,e);self.assertEqual(out,t);self.assertEqual(r["decision"],"static")
if __name__=="__main__":unittest.main()
