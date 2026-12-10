import unittest,copy
import numpy as np
from test_process_reference_composition import ReferenceCompositionTests as Fixture
from app.process_authoring_contract import compile_authored

class ParticleMetricsTests(unittest.TestCase):
    def sample(self):
        t,b,p,e,d=Fixture().sample()
        p.update(representation="schematic",regions=[{"id":"box","label":"Separate illustrative environment","center":[0,0,0],"extent":[1,1,1],"style":"box","evidence_ids":["p1"]}],conduits=[])
        a=p["actors"][0];a.pop("route",None);a.update(anchor="box",count=4,stagger=.1,wander=.08)
        a["keyframes"]=[{"phase":0,"position":[.3,.5,.5],"spread":[.04,.04,.04]},{"phase":1,"position":[.6,.5,.5],"spread":[.2,.2,.2]}]
        return t,b,p,e,d
    def test_bounded_independent_repeatable_wander(self):
        t,b,p,e,d=self.sample()
        out,r,_=compile_authored(t,b,p,e,d,{}, {},True)
        other,_,_=compile_authored(t,b,p,e,d,{}, {},True)
        self.assertEqual(out,other)
        self.assertEqual(r["illustrative_wander_actors"],["actor"])
        self.assertEqual(r["geometry_guard"]["status"],"separate_schematic_no_source_route")
        for f in out["phases"]:
            for x in f["process_instances"]:self.assertTrue(np.all(np.abs(x["position"])<=.47+1e-8))
        q=copy.deepcopy(p);q["actors"][0].pop("wander")
        base,_,_=compile_authored(t,b,q,e,d,{}, {},True)
        self.assertNotEqual(out["phases"][40]["process_instances"],base["phases"][40]["process_instances"])
        np.testing.assert_allclose([x["position"] for x in out["phases"][0]["process_instances"]],[x["position"] for x in base["phases"][0]["process_instances"]])
        self.assertGreater(r["compiled_actor_metrics"]["actor"]["max_visible_sample_path_length"],0)
    def test_reject_base_particle_outside_region(self):
        t,b,p,e,d=self.sample();p["actors"][0]["keyframes"][-1]["position"]=[1.1,.5,.5]
        with self.assertRaises(ValueError):compile_authored(t,b,p,e,d,{}, {},True)
    def test_reject_wander_in_hybrid(self):
        t,b,p,e,d=self.sample();p.update(representation="hybrid",envelope_component="a")
        with self.assertRaisesRegex(ValueError,"wander"):compile_authored(t,b,p,e,d,{}, {},True)
if __name__=="__main__":unittest.main()
