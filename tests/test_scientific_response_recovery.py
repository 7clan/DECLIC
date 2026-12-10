import json,unittest
from app.scientific_response_recovery import single_plan,static_finish,native_focus,alternate_public_queries

class ResponseRecoveryTests(unittest.TestCase):
    def test_single_object_array_preserves_plan(self):
        p={"duration":6,"controls":[{"name":"actual","knots":[0,1,1,0,0,0]}],"observation":{"endpoint":"actual"}}
        self.assertEqual(single_plan(json.dumps([p])),p)
        self.assertEqual(single_plan(json.dumps(p)),p)
    def test_multiple_plans_and_invalid_shapes_rejected(self):
        for v in ([],[{},{}],[None],None,"x",42):
            with self.subTest(v=v),self.assertRaises(ValueError):single_plan(json.dumps(v))
    def test_omitted_static_joints_are_known_empty(self):
        a={"focus_bodies":["external_0"],"reason":"partial reference"}
        self.assertEqual(static_finish(a,{"external_static":True,"joints":[]}),{**a,"focus_joints":[]})
        self.assertNotIn("focus_joints",a)
    def test_invalid_static_joint_claim_still_rejected(self):
        for a,inv in [({"focus_joints":["fake"]},{"external_static":True,"joints":[]}),({},{"external_static":True,"joints":["real"]}),({},{"joints":[]})]:
            with self.assertRaises(ValueError):static_finish(a,inv)
    def test_actuator_identity_is_preserved_not_mapped_to_joint(self):
        inv={"bodies":["part"],"joints":["hinge"],"actuators":["drive","hinge"]}
        a={"focus_bodies":["part"],"focus_joints":["hinge","drive"],"reason":"movement"}
        self.assertEqual(native_focus(a,inv),{"focus_bodies":["part"],"focus_joints":["hinge"],"focus_actuators":["drive"],"reason":"movement"})
    def test_unknown_native_names_still_rejected(self):
        inv={"bodies":["part"],"joints":["hinge"],"actuators":["drive"]}
        for bodies,joints in [(["invented"],["hinge"]),(["part"],["invented"])]:
            with self.assertRaises(ValueError):native_focus({"focus_bodies":bodies,"focus_joints":joints},inv)
    def test_alternate_search_reuses_only_actual_failed_queries(self):
        h=[{"action":{"tool":"search_atlas","arguments":{"query":q}},"result":{"external_models":rows}} for q,rows in [("part A",[{}]),("part B",[]),("part B",[]),("part C",[]),("part D",[]),("part E",[])]]
        self.assertEqual(alternate_public_queries(h),["part B","part C","part D"])
        h.append({"action":{"tool":"search_commons","arguments":{"query":"part B"}}})
        self.assertEqual(alternate_public_queries(h),[])
if __name__=="__main__":unittest.main()
