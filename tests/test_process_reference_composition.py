import copy,unittest
import numpy as np
import trimesh
from test_process_scene_recovery import RecoveryTests
from app.process_geometry import loops_for
from app.process_reference_composition import compile_reference_scene

class ReferenceCompositionTests(unittest.TestCase):
    def sample(self):
        t,b,p,e=RecoveryTests().sample()
        t['meshes'].pop('b');t['surface_ranges'].pop('b');t['phases'][0]['world_transforms'].pop('b');b.pop('b')
        m=trimesh.creation.box(extents=[1.4,1.4,1.4])
        d={"a":{"vertices":np.asarray(m.vertices),"faces":np.asarray(m.faces),"base":np.eye(4),"bounds":m.bounds,"loops":loops_for(m)}}
        return t,b,p,e,d
    def test_checked_overlay_preserves_shape(self):
        t,b,p,e,d=self.sample()
        p.update(representation="hybrid",envelope_component="a")
        before=copy.deepcopy(t)
        out,r=compile_reference_scene(t,b,p,e,d)
        self.assertEqual(before,t)
        self.assertEqual(r["geometry_guard"]["status"],"hybrid_envelope_checked")
        self.assertEqual(out["process_scene"]["reference_layout"],"overlay")
        self.assertIn("a",out["process_scene"]["reveal"])
        self.assertEqual(out["meshes"],t["meshes"])
        self.assertEqual(out["phases"][-1]["world_transforms"],t["phases"][0]["world_transforms"])
    def test_reject_hybrid_outside_real_mesh(self):
        t,b,p,e,d=self.sample()
        p.update(representation="hybrid",envelope_component="a")
        p["conduits"][0]["points"]=[[-.4,0,0],[.65,0,0]]
        with self.assertRaisesRegex(ValueError,"intersects|outside|clearance"):compile_reference_scene(t,b,p,e,d)
    def test_reject_intermediate_wall(self):
        t,b,p,e,d=self.sample()
        p.update(representation="hybrid",envelope_component="a")
        m=trimesh.creation.box(extents=[.04,1,1])
        d["other"]={"vertices":np.asarray(m.vertices),"faces":np.asarray(m.faces),"base":np.eye(4),"bounds":m.bounds,"loops":loops_for(m)}
        t["meshes"]["other"]={}
        t["surface_ranges"]["other"]=[["distinct",0,1]]
        t["phases"][0]["world_transforms"]["other"]=np.eye(4).tolist()
        b["other"]={"min":m.bounds[0].tolist(),"max":m.bounds[1].tolist()}
        with self.assertRaisesRegex(ValueError,"intersects|crosses|clearance"):compile_reference_scene(t,b,p,e,d)
    def test_comparison_remains_explicitly_unregistered(self):
        t,b,p,e,d=self.sample()
        out,r=compile_reference_scene(t,b,p,e,d)
        self.assertEqual(r["representation"],"schematic")
        self.assertEqual(r["reference_layout"],"comparison")
        self.assertEqual(out["process_scene"]["reference_layout"],"comparison")
        self.assertFalse(out["process_scene"]["reveal"])
    def test_no_unchecked_overlay_for_unknown_envelope(self):
        t,b,p,e,d=self.sample()
        p.update(representation="hybrid",envelope_component="missing")
        with self.assertRaisesRegex(ValueError,"exact loaded"):compile_reference_scene(t,b,p,e,d)
if __name__=="__main__":unittest.main()
