import copy,unittest
import numpy as np
from test_process_reference_composition import ReferenceCompositionTests as Fixture
from app.process_authoring_contract import normalize_plan,compile_authored,evidence_catalog,prompt_for

class AuthorContractTests(unittest.TestCase):
    def sample(self):
        t,b,p,e,d=Fixture().sample()
        return t,b,p,e,d
    def hybrid(self):
        t,b,p,e,d=self.sample()
        p.update(representation="hybrid",envelope_component="a",regions=[],conduits=[])
        a=p["actors"][0];a.pop("route",None);a.update(anchor="a",count=1,stagger=0)
        a["keyframes"]=[{"phase":0,"position":[.4,.5,.5]},{"phase":1,"position":[.6,.5,.5]}]
        for stage in p["stages"]:stage["components"]=["a"]
        p["reveal"]=[{"component":"a","mode":"transparent","opacity":.2}]
        return t,b,p,e,d
    def test_exact_hybrid_anchor_no_duplicate_region(self):
        t,b,p,e,d=self.hybrid();before=copy.deepcopy(p)
        out,r,normalized=compile_authored(t,b,p,e,d,{}, {},True)
        self.assertEqual(p,before)
        self.assertEqual(r["geometry_guard"]["status"],"hybrid_envelope_checked")
        self.assertEqual(out["process_scene"]["stages"][0]["components"],["a"])
        self.assertEqual(normalized["regions"][0]["id"],"__source_frame_a")
        np.testing.assert_allclose(out["phases"][0]["process_instances"][0]["position"],np.array(b["a"]["min"])+.0+(np.array(b["a"]["max"])-b["a"]["min"])*np.array([.4,.5,.5]))
    def test_anchor_conversion_cannot_bypass_collision(self):
        t,b,p,e,d=self.hybrid()
        # Actual source bounds are deliberately larger than physical fixture.
        b["a"]={"min":[-1,-.5,-.5],"max":[.5,.5,.5]}
        p["actors"][0]["keyframes"][0]["position"]=[0,.5,.5]
        with self.assertRaisesRegex(ValueError,"outside|intersects|clearance"):
            compile_authored(t,b,p,e,d,{}, {},True)
    def test_explicit_schematic_inference(self):
        t,b,p,e,d=self.sample();p.pop("representation",None)
        out,r,normalized=compile_authored(t,b,p,e,d,{}, {},True)
        self.assertEqual(normalized["representation"],"schematic")
        self.assertEqual(r["reference_layout"],"comparison")
    def test_evidence_alias_and_precise_error(self):
        t,b,p,e,d=self.sample()
        p["evidence_ids"]=["E01"]
        normalized,_=normalize_plan(p,b,e,{"E01":"p1"})
        self.assertEqual(normalized["evidence_ids"],["p1"])
        p["actors"][0]["evidence_ids"]=["E99"]
        with self.assertRaisesRegex(ValueError,r"actors\[0\] unknown evidence ID 'E99'"):
            normalize_plan(p,b,e,{"E01":"p1"})
    def test_catalog_keeps_source_identity(self):
        e={"original":{"page":2,"quote":"Some transport process."}}
        a,c=evidence_catalog(e,"show transport")
        self.assertEqual(a,{"E01":"original"})
        self.assertEqual(c["E01"]["page"],2)
    def test_static_still_not_allowed_for_dynamic(self):
        t,b,p,e,d=self.sample();p={"decision":"static","reason":"test","limitations":["test"],"evidence_ids":["p1"]}
        with self.assertRaisesRegex(ValueError,"Animation is required"):compile_authored(t,b,p,e,d,{}, {},True)
    def test_closed_source_does_not_authorize_entry(self):
        t,b,p,e,d=self.hybrid()
        p["actors"][0]["keyframes"][0]["position"]=[1.25,.5,.5]
        with self.assertRaisesRegex(ValueError,"outside|intersects|clearance"):
            compile_authored(t,b,p,e,d,{}, {},True)
    def test_hybrid_cannot_silently_drop_source_motion(self):
        t,b,p,e,d=self.hybrid();p["motion"]={"groups":[{}]}
        with self.assertRaisesRegex(ValueError,"must not move"):compile_authored(t,b,p,e,d,{}, {},True)
    def test_explicit_world_position_preserves_geometry(self):
        t,b,p,e,d=self.hybrid()
        a=p["actors"][0];a["color"]="rgb(255, 0, 0)"
        a["shape"]="sphere";a["size"]=.04
        for k in a["keyframes"]:
            lo=np.asarray(b["a"]["min"]);hi=np.asarray(b["a"]["max"])
            k["position_world"]=(lo+(hi-lo)*np.asarray(k.pop("position"))).tolist()
        out,r,q=compile_authored(t,b,p,e,d,{}, {},True)
        self.assertEqual(q["actors"][0]["color"],"#ff0000")
        self.assertEqual(q["actors"][0]["size"],[.04]*3)
        np.testing.assert_allclose(q["actors"][0]["keyframes"][0]["position"],[.4,.5,.5])
        self.assertEqual(r["source_motion_metrics"]["pose_changed_components"],[])
    def test_no_coordinate_guessing(self):
        t,b,p,e,d=self.hybrid()
        k=p["actors"][0]["keyframes"][0]
        k["position_world"]=[0,0,0]
        with self.assertRaisesRegex(ValueError,"exactly one"):normalize_plan(p,b,e,{})
        k.pop("position_world");k["position"]=[0,0]
        with self.assertRaisesRegex(ValueError,r"actors\[0\].keyframes\[0\].position"):normalize_plan(p,b,e,{})
    def test_named_color_and_invalid_color(self):
        t,b,p,e,d=self.hybrid()
        p["actors"][0]["color"]="blue"
        q,_=normalize_plan(p,b,e,{})
        self.assertEqual(q["actors"][0]["color"],"#0000ff")
        p["actors"][0]["color"]="rgb(300,0,0)"
        with self.assertRaisesRegex(ValueError,"actors"):normalize_plan(p,b,e,{})
    def test_passive_passage_is_explicit(self):
        t,b,p,e,d=self.sample()
        from app.process_scene_recovery import compile_recovered
        route=copy.deepcopy(p["conduits"][0]);route["id"]="passive";route.pop("pulse",None);route["structural_only"]=True
        p["conduits"].append(route)
        out,r=compile_recovered(t,b,p,e,d)
        self.assertEqual(r["structural_only_conduits"],["passive"])
        p["conduits"][-1]["structural_only"]=False
        with self.assertRaisesRegex(ValueError,"carry"):compile_recovered(t,b,p,e,d)
    def test_singleton_sphere_size_and_no_ellipsoid_guess(self):
        t,b,p,e,d=self.hybrid()
        a=p["actors"][0];a.update(shape="sphere",size=[.04])
        q,_=normalize_plan(p,b,e,{})
        self.assertEqual(q["actors"][0]["size"],[.04]*3)
        a["shape"]="ellipsoid"
        with self.assertRaisesRegex(ValueError,"actors"):
            normalize_plan(p,b,e,{})
    def test_fraction_bounds_exact_diagnostic(self):
        t,b,p,e,d=self.hybrid()
        p["actors"][0]["keyframes"][0]["position"]=[-.6,0,0]
        with self.assertRaisesRegex(ValueError,r"actors\[0\].keyframes\[0\].position must be anchor fractions"):
            normalize_plan(p,b,e,{})
    def test_targeted_repair_keeps_unrelated_instructions(self):
        from app.process_authoring_contract import apply_plan_repairs
        t,b,p,e,d=self.hybrid();before=copy.deepcopy(p)
        p["actors"][0]["keyframes"][0]["position"]=[-.6,0,0]
        expected=copy.deepcopy(p)
        expected["actors"][0]["keyframes"][0]["position"]=[.4,.5,.5]
        result=apply_plan_repairs(p,{"repairs":[{"op":"replace","path":["actors",0,"keyframes",0,"position"],"value":[.4,.5,.5]}]})
        self.assertEqual(result,expected)
        self.assertNotEqual(result,p)
        self.assertEqual(p["actors"][0]["keyframes"][0]["position"],[-.6,0,0])
        self.assertEqual(result,before)
        compile_authored(t,b,result,e,d,{}, {},True)
    def test_invalid_repair_is_atomic_and_cannot_change_mode(self):
        from app.process_authoring_contract import apply_plan_repairs
        t,b,p,e,d=self.hybrid();before=copy.deepcopy(p)
        with self.assertRaises(ValueError):
            apply_plan_repairs(p,{"repairs":[{"op":"replace","path":["actors",0,"size"],"value":[.05]*3},{"op":"replace","path":["representation"],"value":"schematic"}]})
        self.assertEqual(p,before)
        with self.assertRaises(ValueError):
            apply_plan_repairs(p,{"repairs":[{"op":"remove","path":["actors",-1]}]})
        self.assertEqual(p,before)
if __name__=="__main__":unittest.main()
