import unittest
import numpy as np
from app.native_presentation import canonical_scene,centerline,presentation_policy
class PresentationTests(unittest.TestCase):
    def setup_case(self,policy):
        return {"up_axis":"Y","load_policy":policy,"coordinates":[{"id":"q","mass":1,"axis":[1,0,0],"origin":[0,1,0]}],"stiffness":[[1]],"force":[1],"duration":4,"solids":[{"center":[0,1,0],"half_size":[1,.1,.2]}],"members":[{"start":{"owner":"ground","point":[0,0,0]},"end":{"owner":"q","point":[0,1,0]}}]}
    def test_frame(self):
        p,a=canonical_scene(self.setup_case("source_exact"))
        self.assertTrue(np.allclose(p["coordinates"][0]["origin"],[0,0,1]))
        self.assertAlmostEqual(np.linalg.det(a["rotation"]),1)
    def test_connected(self):
        points=centerline([0,0,0],[0,0,1],[0,0,0],[.7,0,0],12)
        self.assertTrue(np.allclose(points[0],[0,0,0]))
        self.assertTrue(np.allclose(points[-1],[.7,0,1]))
        self.assertTrue(np.all(np.linalg.norm(np.diff(points,axis=0),axis=1)>0))
    def test_preserve_source_force(self):
        p,a=presentation_policy(self.setup_case("source_exact"))
        self.assertEqual(p["force"],[1])
        self.assertLess(a["display_displacement_factor"],1)
    def test_normalize_only_illustrative(self):
        p,a=presentation_policy(self.setup_case("illustrative_normalized"))
        self.assertLess(p["force"][0],1)
        self.assertLessEqual(a["physical_relative_member_displacement_bound"],.050000001)
        self.assertGreater(a["display_displacement_factor"],1)
    def test_spring_ends(self):
        from app.native_presentation import springline
        pts=springline([0,0,0],[1,0,0],[.1,0,0],[.2,0,0],32,4,.08)
        self.assertTrue(np.allclose(pts[0],[.1,0,0]))
        self.assertTrue(np.allclose(pts[-1],[1.2,0,0]))
        self.assertGreater(np.max(abs(pts[:,1:])),.07)
        self.assertTrue(np.all(np.linalg.norm(np.diff(pts,axis=0),axis=1)>0))
    def test_enum_explanations(self):
        from app.native_presentation import enum_value
        self.assertEqual(enum_value("Z (native vertical axis; right-handed coordinate convention)",("X","Y","Z"),"up_axis"),"Z")
        self.assertEqual(enum_value("beam (bending)",("beam","spring","straight"),"kind"),"beam")
        with self.assertRaises(ValueError):enum_value("beam or spring",("beam","spring","straight"),"kind")
if __name__=="__main__":unittest.main()
