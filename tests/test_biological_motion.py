import copy,unittest
import numpy as np
from app.biological_motion import compile_motion,wave_displacement
from test_illustrative_motion import fixture

class GlobalMotionTests(unittest.TestCase):
    def prepare(self):
        t,p,e=fixture()
        for x in t["meshes"].values():x["vertices"]=32
        return t,p,e
    def test_rotation_and_exact_return(self):
        t,p,e=self.prepare()
        g=p["groups"][0];g["rotation_axis"]=[0,1,0]
        g["keyframes"][1].update(scale=[1,1,1],angle_deg=45)
        out,r=compile_motion(t,p,e)
        self.assertAlmostEqual(out["phases"][40]["world_transforms"]["a"][0][2],2**-.5)
        self.assertEqual(out["phases"][-1]["world_transforms"],t["phases"][0]["world_transforms"])
    def test_wave_and_source_preservation(self):
        t,p,e=self.prepare();original=copy.deepcopy(t);p["groups"]=[]
        p["waves"]=[dict(components=["a","b"],origin=[0,0,0],axis=[0,0,1],start=-.4,end=.4,width=.1,strength=-.2)]
        out,r=compile_motion(t,p,e)
        self.assertEqual(t,original);self.assertEqual(r["wave_count"],1)
        self.assertEqual(len(out["phases"]),81)
        self.assertEqual(out["phases"][0]["wave_fields"][0]["strength"],0)
        self.assertEqual(out["phases"][-1]["wave_fields"][0]["strength"],0)
        mid=out["phases"][40]["wave_fields"][0]
        delta=wave_displacement([[.2,0,0],[.2,0,.4]],mid["origin"],mid["axis"],mid["center"],mid["width"],mid["strength"])
        self.assertAlmostEqual(delta[0][0],-.04);self.assertLess(abs(delta[1][0]),.001)
    def test_shared_wave_conflict(self):
        t,p,e=self.prepare();p["groups"]=[];p["waves"]=[dict(components=["a"],origin=[0,0,0],axis=[0,0,1],start=-.4,end=.4,width=.1,strength=-.2)]
        with self.assertRaisesRegex(ValueError,"Shared surfaces"):compile_motion(t,p,e)
    def test_signal_order(self):
        t,p,e=self.prepare();p["groups"]=[];p["signals"]=[dict(components=["a","b"],label="Illustrative activation")]
        out,r=compile_motion(t,p,e)
        self.assertEqual(out["phases"][10]["signals"][0]["component"],"a")
        self.assertEqual(out["phases"][70]["signals"][0]["component"],"b")
        self.assertFalse(out["phases"][0]["signals"][0]["active"])
        self.assertFalse(out["phases"][-1]["signals"][0]["active"])
        self.assertEqual(r["signal_count"],1)
    def test_static_rejects_effects(self):
        t,p,e=self.prepare();p.update(decision="static",groups=[],signals=[dict(components=["a","b"],label="Illustrative activation")])
        with self.assertRaises(ValueError):compile_motion(t,p,e)
    def test_missing_component(self):
        t,p,e=self.prepare();p["groups"]=[];p["signals"]=[dict(components=["a","absent"],label="Illustrative activation")]
        with self.assertRaises(ValueError):compile_motion(t,p,e)
    def test_vertex_budget(self):
        t,p,e=self.prepare();t["meshes"]["a"]["vertices"]=180001;p["groups"]=[];p["waves"]=[dict(components=["a","b"],origin=[0,0,0],axis=[0,0,1],start=-.4,end=.4,width=.1,strength=-.2)]
        with self.assertRaisesRegex(ValueError,"vertex budget"):compile_motion(t,p,e)
if __name__=="__main__":unittest.main()
