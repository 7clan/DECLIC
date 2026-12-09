"""Test the adapter with a real existing native compiler; no Gemini or fake solver."""
import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from app.native_authored_lesson import adapt,bind_labels,source_page,existing,prepare,digest,write
from app.pdf_reference_lesson import generate

class NativeBridgeTests(unittest.TestCase):
    def test_source_page(self):
        req={"question":"Explain rotating shaft","pages":[{"page":1,"text":"Introduction"},{"page":7,"text":"rotating shaft and bearing"}]}
        self.assertEqual(source_page(req),7)
        req["selected_source_page"]=1
        self.assertEqual(source_page(req),1)
    def test_missing_source_never_calls_author(self):
        with tempfile.TemporaryDirectory() as tmp,patch("app.native_authored_lesson.subprocess.run") as call:
            with self.assertRaisesRegex(ValueError,"Original owner-scoped PDF"):prepare({"document_sha256":"invalid"},Path(tmp),{})
            call.assert_not_called()
    def test_real_compiler_and_adapter(self):
        # Test-only fixture, not an application fallback or subject template.
        from scripts.native_mjcf_author import native_model
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);motion=out/"motion";author=motion/"native-authoring";selected=author/"attempt-0";selected.mkdir(parents=True)
            plan={"title":"Compiler fixture","mjcf":'<mujoco model="fixture"><compiler angle="radian"/><option timestep="0.002" gravity="0 0 -9.81"/><worldbody><geom name="support" type="box" pos="0 0 0.5" size=".1 .1 .05"/><body name="moving" pos="0 0 .5"><joint name="pivot" type="hinge" axis="0 1 0"/><geom name="member" type="box" pos=".2 0 0" size=".2 .03 .03" mass="1" contype="0" conaffinity="0"/></body></worldbody></mujoco>',"duration":"0.4","loads":[],"controls":[],"assumptions":["Synthetic unit test only"],"source_page":2,"camera":{"azimuth":140,"elevation":-20,"distance_factor":2.3}}
            write(selected/"plan.json",plan)
            actual=native_model(plan,selected)
            numeric=out/"numeric-duration";numeric.mkdir()
            native_model(dict(plan,duration=.4),numeric)
            self.assertEqual(json.loads((selected/"track.json").read_text())["phases"],json.loads((numeric/"track.json").read_text())["phases"])
            self.assertEqual(plan["duration"],"0.4")
            req={"document_sha256":"fixture-digest","document_id":"fixture","pages":[{"page":2,"text":"fixture text"}]}
            write(author/"result.json",{"descriptor":{"id":"native","label":"fixture","scope":"fixture","animated":True,"native_authored":True,"selected_attempt":"attempt-0","source_sha256":"fixture-digest"}})
            inv,report,mid=adapt(req,author,motion,out/"library")
            self.assertEqual(report["source_phase_count"],81)
            self.assertGreater(max(actual["qpos_span"]),0)
            self.assertEqual(set(inv["bodies"]),{"moving","world_geom:support"})
            self.assertTrue(mid.startswith("native-authored:"))
            track=json.loads((out/"library/focused/track.json").read_text())
            self.assertEqual(len(track["visual_scene"]["frames"]),81)
            self.assertEqual(track["phases"],json.loads((selected/"track.json").read_text())["phases"])
            self.assertEqual(existing(out)[2],mid)
            labels=bind_labels(track,[{"body":"moving","name":"Moving member","function":"Native compiled test member"}])
            self.assertEqual([r["geom"] for r in labels],["member"])
            self.assertEqual(digest((selected/"model.glb").read_bytes()),actual["rest_glb_sha256"])
            (selected/"model.xml").write_text("<mujoco/>")
            with self.assertRaisesRegex(ValueError,"evidence mismatch"):adapt(req,author,motion,out/"library")
if __name__=="__main__":unittest.main()
