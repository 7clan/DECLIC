import unittest,copy
from app.process_scene import compile_scene
from test_illustrative_motion import fixture

class ProcessSceneTests(unittest.TestCase):
    def sample(self):
        track,_,evidence=fixture()
        bounds={x:{"min":[-.5,-.5,-.5],"max":[.5,.5,.5]} for x in track["meshes"]}
        p={"decision":"scene","reason":"Illustrative change of a source-bound object","limitations":["No solver or validated route"],"evidence_ids":["p1"],"duration":6,
           "reveal":[{"component":"a","mode":"transparent","opacity":.2}],
           "actors":[{"id":"actor","label":"Illustrative material","anchor":"a","shape":"ellipsoid","size":[.04,.05,.06],"color":"#cc7722","count":3,"stagger":.1,"internal":True,"evidence_ids":["p1"],"keyframes":[{"phase":0,"position":[.5,.5,.9],"visible":True},{"phase":.5,"position":[.5,.5,.5],"visible":True},{"phase":1,"position":[.5,.5,.1],"visible":True}]}],
           "stages":[{"start":0,"label":"Beginning","actors":["actor"],"components":["a"],"evidence_ids":["p1"]},{"start":.5,"label":"Transport","actors":["actor"],"components":["a"],"evidence_ids":["p1"]}]}
        return track,bounds,p,evidence
    def test_stages_and_actor_motion_preserve_reference(self):
        t,b,p,e=self.sample();original=copy.deepcopy(t)
        out,r=compile_scene(t,b,p,e)
        self.assertEqual(t,original);self.assertEqual(r["actor_count"],1)
        self.assertEqual(len(out["phases"]),81);self.assertEqual(out["phases"][40]["process_stage"],1)
        self.assertEqual(out["phases"][0]["world_transforms"],out["phases"][-1]["world_transforms"])
        self.assertNotEqual(out["phases"][0]["process_instances"][0]["position"],out["phases"][40]["process_instances"][0]["position"])
        self.assertFalse(r["solver_executed"])
    def test_missing_anchor(self):
        t,b,p,e=self.sample();p["actors"][0]["anchor"]="nonexistent"
        with self.assertRaises(ValueError):compile_scene(t,b,p,e)
    def test_internal_actor_needs_reveal(self):
        t,b,p,e=self.sample();p["reveal"]=[]
        with self.assertRaisesRegex(ValueError,"reveal"):compile_scene(t,b,p,e)
    def test_unknown_evidence(self):
        t,b,p,e=self.sample();p["actors"][0]["evidence_ids"]=["not-found"]
        with self.assertRaises(ValueError):compile_scene(t,b,p,e)
    def test_no_movement(self):
        t,b,p,e=self.sample();a=p["actors"][0]
        for k in a["keyframes"]:k["position"]=[.5,.5,.5]
        with self.assertRaisesRegex(ValueError,"observable change"):compile_scene(t,b,p,e)
    def test_bound_instance_count(self):
        t,b,p,e=self.sample();p["actors"][0]["count"]=500
        with self.assertRaises(ValueError):compile_scene(t,b,p,e)
    def test_invalid_stage_reference(self):
        t,b,p,e=self.sample();p["stages"][1]["actors"]=["unknown"]
        with self.assertRaises(ValueError):compile_scene(t,b,p,e)
    def test_static_control(self):
        t,b,p,e=self.sample();p.update(decision="static",actors=[],reveal=[],stages=[])
        out,r=compile_scene(t,b,p,e);self.assertEqual(out,t);self.assertEqual(r["decision"],"static")
    def test_independent_region_distribution(self):
        t,b,p,e=self.sample()
        p["regions"]=[{"id":"environment","label":"Schematic space","center":[0,0,0],"extent":[1,1,1],"style":"box","evidence_ids":["p1"]}]
        a=p["actors"][0];a.update(anchor="environment",count=12,stagger=0,internal=False)
        for k in a["keyframes"]:k["position"]=[.5,.5,.5]
        a["keyframes"][-1]["spread"]=[.3,.3,.3]
        out,r=compile_scene(t,b,p,e)
        self.assertEqual(r["region_count"],1)
        self.assertGreaterEqual(r["particle_distribution"]["actor"]["max_spatial_rank"],3)
        self.assertGreater(r["particle_distribution"]["actor"]["max_pair_separation"],.3)
        self.assertEqual(out["meshes"],t["meshes"])
    def test_multi_anchor_path(self):
        t,b,p,e=self.sample()
        p["regions"]=[{"id":"environment","label":"Schematic space","center":[.7,0,0],"extent":[.3,.3,.3],"style":"box","evidence_ids":["p1"]}]
        a=p["actors"][0];a["keyframes"][-1]["anchor"]="environment"
        out,r=compile_scene(t,b,p,e)
        self.assertEqual(r["anchor_transition_count"],1)
        self.assertAlmostEqual(out["phases"][-1]["process_instances"][0]["position"][0],.7)
    def test_reject_invalid_region(self):
        t,b,p,e=self.sample();p["regions"]=[{"id":"space","label":"Unbounded space","center":[1.5,0,0],"extent":[1.5,1,1],"evidence_ids":["p1"]}]
        with self.assertRaises(ValueError):compile_scene(t,b,p,e)
    def test_invalid_keyframe_anchor(self):
        t,b,p,e=self.sample();p["actors"][0]["keyframes"][-1]["anchor"]="missing"
        with self.assertRaisesRegex(ValueError,"anchor"):compile_scene(t,b,p,e)
    def test_reject_outside_dispersion(self):
        t,b,p,e=self.sample();p["actors"][0]["keyframes"][-1]["spread"]=[.65,.65,.65]
        p["actors"][0]["keyframes"][-1]["position"]=[0,0,0]
        with self.assertRaisesRegex(ValueError,"dispersion"):compile_scene(t,b,p,e)
    def test_attached_actor_follows_exact_source_wave_at_all_phases(self):
        import numpy as np
        from app.process_geometry import deform_world
        t,b,p,e=self.sample()
        for mesh in t["meshes"].values():mesh["vertices"]=32
        p["motion"]={"groups":[],"waves":[dict(components=["a","b"],origin=[0,0,0],axis=[0,0,1],start=-.4,end=.4,width=.1,strength=-.2)]}
        a=p["actors"][0];a.update(count=1,stagger=0,follow_deformation=True)
        for k in a["keyframes"]:k["position"]=[.7,.5,.5]
        out,r=compile_scene(t,b,p,e)
        self.assertEqual(r["deformation_bound_actors"],["actor"])
        for f in out["phases"]:
            expected=deform_world([[.2,0,0]],"a",f)[0]
            np.testing.assert_allclose(f["process_instances"][0]["position"],expected,atol=1e-12)
        self.assertAlmostEqual(out["phases"][40]["process_instances"][0]["position"][0],.16)
        self.assertEqual(t["phases"][0]["world_transforms"],out["phases"][-1]["world_transforms"])
    def test_deformation_binding_requires_actual_field_and_one_anchor(self):
        t,b,p,e=self.sample();p["actors"][0]["follow_deformation"]=True
        with self.assertRaisesRegex(ValueError,"actual active deformation field"):
            compile_scene(t,b,p,e)
        for mesh in t["meshes"].values():mesh["vertices"]=32
        p["motion"]={"groups":[],"waves":[dict(components=["a","b"],origin=[0,0,0],axis=[0,0,1],start=-.4,end=.4,width=.1,strength=-.2)]}
        p["actors"][0]["keyframes"][-1]["anchor"]="b"
        p["reveal"].append({"component":"b","mode":"transparent","opacity":.2})
        with self.assertRaisesRegex(ValueError,"one exact source anchor"):
            compile_scene(t,b,p,e)
if __name__=="__main__":unittest.main()
