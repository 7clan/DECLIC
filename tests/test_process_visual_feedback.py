import unittest
from scripts.process_visual_feedback import acceptance,improvement,validate_review

class VisualAcceptanceTests(unittest.TestCase):
    def review(self,coverage="adequate"):
        return {"coverage":coverage,"shown":["Visible mechanism"],"missing":[] if coverage=="adequate" else ["Missing interaction"],"reason":"Rendered evidence","visual_evidence":True}
    def proof(self):
        return {"browser_errors":[],"source_model_unchanged":True,"browser_phase_count":81,"changed_model_canvas_frames":79}
    def report(self,peak=0.):
        return {"decision":"scene","required_motion":True,"compiled_actor_metrics":{"a":{"peak_bounding_sphere_overlap_fraction":peak}}}
    def test_reject_plan_only_and_incomplete(self):
        r=self.review();r["visual_evidence"]=False
        self.assertFalse(acceptance(r,self.report(),self.proof())["accepted"])
        self.assertFalse(acceptance(self.review("partial"),self.report(),self.proof())["accepted"])
        r=self.review();r["missing"]=["Essential structure"]
        with self.assertRaises(ValueError):validate_review(r)
    def test_reject_static_for_required_motion(self):
        report=self.report();report["decision"]="static"
        self.assertFalse(acceptance(self.review(),report,self.proof())["accepted"])
    def test_positive_is_provisional(self):
        r=acceptance(self.review(),self.report(),self.proof())
        self.assertTrue(r["accepted"])
        self.assertIn("human scientific inspection",r["reason"])
    def test_refinement_cannot_add_severe_overlap(self):
        self.assertFalse(improvement(self.review("partial"),self.review(),self.report(.1),self.report(.7)))
        self.assertTrue(improvement(self.review("partial"),self.review(),self.report(.7),self.report(.1)))
        self.assertFalse(improvement(self.review(),self.review("partial"),self.report(),self.report()))

if __name__=="__main__":unittest.main()
