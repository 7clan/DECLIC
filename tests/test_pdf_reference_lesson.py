import unittest,tempfile,os
from unittest.mock import patch, AsyncMock
import httpx
from scripts.pdf_reference_lesson import complete_explanation
from pathlib import Path
import json
from app.pdf_reference_lesson import source_pages,private_root,asset,resumable
class PDFLessonTests(unittest.TestCase):
    def test_selected_and_relevant_pages(self):
        rows=[{"page":i,"content":"shoulder elbow mechanics" if i==8 else "intro text"} for i in range(12)]
        pages=source_pages(rows,"explain shoulder elbow",10)
        self.assertLessEqual(len(pages),6)
        self.assertTrue({1,2,9,11}<={x["page"] for x in pages})
    def test_no_text(self):
        with self.assertRaises(ValueError):source_pages([{"page":0,"content":" "}],"question")
    def test_private_assets(self):
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{"DECLIC_PDF_REFERENCE_DIR":root}):
            self.assertNotEqual(private_root("one"),private_root("two"))
            with self.assertRaises(ValueError):asset("one","../escape","track")
            with self.assertRaises(ValueError):asset("one","a"*32,"track")
    def test_only_matching_incomplete_lesson_can_resume(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);folder=root/("a"*32);lib=folder/"library"/"focused";lib.mkdir(parents=True)
            req={"document_id":"a","question":"q","document_sha256":"abc","pages":[],"model":None}
            (folder/"request.json").write_text(json.dumps(req))
            (folder/"result.json").write_text(json.dumps({"status":"partial"}))
            self.assertIsNone(resumable(root,req))
            for n in ("model.glb","track.json"):(lib/n).write_bytes(b"example")
            self.assertEqual(resumable(root,req),folder)
            self.assertIsNone(resumable(root,dict(req,question="different")))
            (folder/"result.json").write_text(json.dumps({"status":"generated"}))
            self.assertIsNone(resumable(root,req))
class ExplanationRetryTests(unittest.IsolatedAsyncioTestCase):
    def error(self,status):
        request=httpx.Request("POST","https://example.invalid")
        return httpx.HTTPStatusError("provider unavailable",request=request,response=httpx.Response(status,request=request))
    async def test_transient_error_retries_identical_prompt(self):
        with patch("scripts.pdf_reference_lesson.complete",new_callable=AsyncMock) as call,patch("scripts.pdf_reference_lesson.asyncio.sleep",new_callable=AsyncMock) as sleep:
            call.side_effect=[self.error(503),self.error(503),"success"]
            self.assertEqual(await complete_explanation(None,"gemini-test","test-key","original PDF and motion"),"success")
            self.assertEqual(call.await_count,3)
            self.assertTrue(all(x==call.await_args_list[0] for x in call.await_args_list))
            self.assertEqual([x.args[0] for x in sleep.await_args_list],[5,15])
    async def test_permission_error_not_retried(self):
        with patch("scripts.pdf_reference_lesson.complete",new_callable=AsyncMock) as call,patch("scripts.pdf_reference_lesson.asyncio.sleep",new_callable=AsyncMock) as sleep:
            call.side_effect=self.error(403)
            with self.assertRaises(httpx.HTTPStatusError):
                await complete_explanation(None,"gemini-test","test-key","unchanged")
            self.assertEqual(call.await_count,1)
            sleep.assert_not_awaited()
    async def test_persistent_outage_bounded(self):
        with patch("scripts.pdf_reference_lesson.complete",new_callable=AsyncMock) as call,patch("scripts.pdf_reference_lesson.asyncio.sleep",new_callable=AsyncMock) as sleep:
            call.side_effect=self.error(503)
            with self.assertRaises(httpx.HTTPStatusError):
                await complete_explanation(None,"gemini-test","test-key","unchanged")
            self.assertEqual(call.await_count,5)
            self.assertEqual([x.args[0] for x in sleep.await_args_list],[5,15,30,60])
class FocusLabelTests(unittest.TestCase):
    def setUp(self):
        from scripts.focused_reference import check_focus_labels,validate_focus_ids
        self.check=check_focus_labels;self.validate=validate_focus_ids
        self.meshes={f"geom-{i}":{"source_body_name":f"body-{i}"} for i in range(16)}
        self.ids=list(self.meshes)
        self.labels=[{"geom":g,"label":"Moving component "+str(i),"explanation":"Source body attached to its parent"} for i,g in enumerate(self.ids)]
    def test_more_than_five_and_ten_labels_are_retained(self):
        labels,errors=self.check(self.labels,self.ids,self.meshes)
        self.assertEqual(len(labels),16)
        self.assertFalse(errors)
    def test_invalid_labels_do_not_discard_valid_ones(self):
        labels,errors=self.check(self.labels+[{"geom":"unknown","label":"Fake","explanation":"Fake"},self.labels[0],None],self.ids,self.meshes)
        self.assertEqual(len(labels),16)
        self.assertEqual(len(errors),3)
    def test_empty_labels_and_unknown_focus(self):
        self.assertEqual(self.check([],self.ids,self.meshes)[0],[])
        self.assertTrue(self.check([],self.ids,self.meshes)[1])
        for invalid in ([],["not-existing"],[self.ids[0],self.ids[0]],[{}]):
            with self.assertRaises(ValueError):self.validate(invalid,self.meshes)
    def test_label_repair_preserves_existing_focus(self):
        import mujoco
        from scripts.focused_reference import choose_focus
        model=mujoco.MjModel.from_xml_string('<mujoco><worldbody><body name="part"><geom type="sphere" size=".1"/></body></worldbody></mujoco>')
        meshes={g:dict(v,source_mesh_name=None,body_index=1) for g,v in self.meshes.items()}
        responses=[json.dumps({"focus_geoms":self.ids,"labels":[self.labels[0],{"geom":"bad"}]}),json.dumps({"focus_geoms":self.ids,"labels":self.labels})]
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"DECLIC_AUTHOR_MODEL":"gemini-test","GEMINI_API_KEY":"test"}),patch("scripts.focused_reference.complete",new_callable=AsyncMock) as call:
            out=Path(tmp);(out/"control-plan.json").write_text("{}")
            call.side_effect=responses
            result=choose_focus(model,meshes,"test task",out)
            self.assertEqual(result["focus_geoms"],self.ids)
            self.assertEqual(len(result["labels"]),16)
            self.assertEqual(result["label_status"],"generated")
            self.assertEqual(call.await_count,2)
            self.assertIn("Keep these already validated focus_geoms unchanged",call.await_args_list[1].args[4])
            self.assertTrue((out/"focus-attempt-0.txt").exists())
    def test_missing_annotations_do_not_discard_motion_focus(self):
        import mujoco
        from scripts.focused_reference import choose_focus
        model=mujoco.MjModel.from_xml_string('<mujoco><worldbody><body name="part"><geom type="sphere" size=".1"/></body></worldbody></mujoco>')
        meshes={g:dict(v,source_mesh_name=None,body_index=1) for g,v in self.meshes.items()}
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"DECLIC_AUTHOR_MODEL":"gemini-test","GEMINI_API_KEY":"test"}),patch("scripts.focused_reference.complete",new_callable=AsyncMock) as call:
            out=Path(tmp);(out/"control-plan.json").write_text("{}")
            call.return_value=json.dumps({"focus_geoms":self.ids[:3],"labels":[]})
            result=choose_focus(model,meshes,"test task",out)
            self.assertEqual(result["focus_geoms"],self.ids[:3])
            self.assertEqual(result["labels"],[])
            self.assertEqual(result["label_status"],"unavailable")
            self.assertEqual(call.await_count,4)
class NarratedLessonTests(unittest.TestCase):
    def test_existing_voice_contract_and_bound_motion(self):
        from scripts.pdf_reference_lesson import validate_lesson
        pages=[{"page":1,"text":"The source describes a moving component in its assembly."}]
        inv={"bodies":["a","b"]}
        steps=[{"title":"Overview","narration":"The source identifies a moving component and its assembly.","phase_range":[0,0],"focus_bodies":["a"]},{"title":"Motion","narration":"The recorded solver states show its movement over time.","phase_range":[0,1],"focus_bodies":["b"]}]
        p={"title":"Scientific lesson","steps":steps,"source_evidence":[{"page":1,"quote":"The source describes a moving component in its assembly."}],"components":[{"body":"a","name":"Component","function":"Moves in the assembly"}]}
        result=validate_lesson(p,pages,inv)
        self.assertEqual(result["explanation"],"\n\n".join(s["narration"] for s in steps))
        for field,invalid in (("narration","x"*451),("phase_range",[.8,.2]),("focus_bodies",["missing"])):
            bad=dict(p,steps=[dict(steps[0],**{field:invalid})])
            with self.assertRaises(ValueError):validate_lesson(bad,pages,inv)
    def test_equivalence_groups_preserve_individual_anchors(self):
        from scripts.focused_reference import check_focus_labels
        meshes={"g1":{"source_body_name":"a"},"g2":{"source_body_name":"b"}}
        labels=[{"geom":g,"label":name,"explanation":"The source part moves.","display_group":"equivalent","display_name":"Moving part"} for g,name in (("g1","Part A"),("g2","Part B"))]
        checked,errors=check_focus_labels(labels,list(meshes),meshes)
        self.assertFalse(errors)
        self.assertEqual([r["geom"] for r in checked],["g1","g2"])
        self.assertEqual({r["display_group"] for r in checked},{"equivalent"})
        self.assertEqual(len({r["label"] for r in checked}),2)
class WorkspaceTests(unittest.TestCase):
    def test_validated_existing_component_operations(self):
        from app.scientific_workspace import validate_plan
        ids={"geom-1","geom-2"}
        for action in ("focus","isolate","transparent","section","explain"):
            value=validate_plan({"action":action,"geoms":["geom-1","geom-1"],"narration":"The selected existing component is visible."},ids)
            self.assertEqual(value["geoms"],["geom-1"])
            self.assertEqual(value["action"],action)
        for invalid in ("invented","geom-3",{"script":"code"}):
            with self.assertRaises(ValueError):validate_plan({"action":"focus","geoms":[invalid],"narration":"A component is visible."},ids)
        with self.assertRaises(ValueError):validate_plan({"action":"arbitrary_code","geoms":[],"narration":"Execute an unknown operation."},ids)
    def test_missing_detail_and_motion_are_explicit(self):
        from app.scientific_workspace import validate_plan
        base={"geoms":[],"narration":"The current model is preserved for this operation."}
        self.assertEqual(validate_plan(dict(base,action="retrieve",query="motor section"),set())["query"],"motor section")
        self.assertEqual(validate_plan(dict(base,action="motion",task="Move the existing joint"),set())["task"],"Move the existing joint")
        with self.assertRaises(ValueError):validate_plan(dict(base,action="motion"),set())
    def test_workspace_requires_owner_and_matching_document(self):
        from app.scientific_workspace import load_context
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{"DECLIC_PDF_REFERENCE_DIR":root}):
            folder=private_root("owner")/("a"*32);folder.mkdir(parents=True)
            (folder/"request.json").write_text(json.dumps({"document_id":"original"}))
            with self.assertRaises(ValueError):load_context("owner","a"*32,"other")
            with self.assertRaises(OSError):load_context("other","a"*32,"original")
class CompiledBindingRepairTests(unittest.TestCase):
    def test_direct_actuator_joint_binding_preserves_control_values(self):
        from scripts.coordinated_control import bind_plan
        joints=[{"name":"actual_joint","id":3},{"name":"second_joint","id":7}]
        actuators=[{"name":"drive","transmission_type":0,"transmission_ids":[3,-1]}]
        p={"target_joint":"drive","controls":[{"name":"drive","knots":[0,.1,.2,.1,0,0]}],"observation":{"expected_moving_joints":["drive",7]}}
        controls=json.loads(json.dumps(p["controls"]))
        result=bind_plan(p,actuators,joints)
        self.assertEqual(result["target_joint"],"actual_joint")
        self.assertEqual(result["observation"]["expected_moving_joints"],["actual_joint","second_joint"])
        self.assertEqual(result["controls"],controls)
    def test_non_joint_and_unknown_bindings_are_not_guessed(self):
        from scripts.coordinated_control import resolve_joint
        joints=[{"name":"actual_joint","id":3}]
        for kind in (2,3,4,5):
            with self.assertRaises(ValueError):resolve_joint("drive",[{"name":"drive","transmission_type":kind,"transmission_ids":[3,-1]}],joints)
        with self.assertRaises(ValueError):resolve_joint("nonexistent",[],joints)
    def test_followup_annotations_bound_to_selected_geometry(self):
        from app.scientific_workspace import validate_plan
        p={"action":"focus","geoms":["geom-1"],"narration":"A specific existing source component.","labels":[{"geom":"geom-1","label":"Moving part","display_name":"Part","display_group":"part","explanation":"The visible component of the assembly."}]}
        self.assertEqual(validate_plan(p,{"geom-1","geom-2"})["labels"],p["labels"])
        p["labels"][0]["geom"]="geom-2"
        with self.assertRaises(ValueError):validate_plan(p,{"geom-1","geom-2"})
class VisualDirectorTests(unittest.TestCase):
    def test_view_action_is_bound_to_declared_bodies(self):
        from scripts.pdf_reference_lesson import validate_lesson
        pages=[{"page":1,"text":"The component is described in the source paper."}]
        inv={"bodies":["part"]}
        base={"title":"Directed lesson","source_evidence":[{"page":1,"quote":pages[0]["text"]}],"components":[{"body":"part","name":"Part","function":"A source component."}]}
        step={"title":"Part","narration":"Inspect the existing source component.","phase_range":[0,1],"focus_bodies":["part"],"visual_action":"isolate"}
        self.assertEqual(validate_lesson(dict(base,steps=[dict(step)]),pages,inv)["steps"][0]["visual_action"],"isolate")
        for changes in ({"visual_action":"execute_code"},{"focus_bodies":[]},{"focus_bodies":["missing"]}):
            with self.assertRaises(ValueError):validate_lesson(dict(base,steps=[dict(step,**changes)]),pages,inv)
class WorkspaceRetryTests(unittest.IsolatedAsyncioTestCase):
    async def test_transient_failure_retries_identical_context(self):
        from app.scientific_workspace import route_workspace
        def fail_then_success():
            calls=[]
            async def mock(prompt,validator,**kwargs):
                calls.append(prompt)
                if len(calls)<3:
                    kwargs["diagnostics"].append({"status":503,"retryable":True})
                    return None
                return ({"action":"restore"},"gemini","test")
            return mock,calls
        mock,calls=fail_then_success()
        with patch("app.scientific_workspace.route",side_effect=mock),patch("app.scientific_workspace.asyncio.sleep",new_callable=AsyncMock) as sleep:
            self.assertEqual((await route_workspace("full context",set()))[0]["action"],"restore")
            self.assertEqual(calls,["full context"]*3)
            self.assertEqual([x.args[0] for x in sleep.await_args_list],[20,45])
    async def test_permanent_failure_is_not_retried(self):
        from app.scientific_workspace import route_workspace
        async def mock(*args,**kwargs):
            kwargs["diagnostics"].append({"status":403,"retryable":False});return None
        with patch("app.scientific_workspace.route",side_effect=mock) as call,patch("app.scientific_workspace.asyncio.sleep",new_callable=AsyncMock) as sleep:
            with self.assertRaises(RuntimeError):await route_workspace("full context",set())
            self.assertEqual(call.await_count,1);sleep.assert_not_awaited()
    async def test_persistent_failure_is_bounded(self):
        from app.scientific_workspace import route_workspace
        with patch("app.scientific_workspace.route",new_callable=AsyncMock,return_value=None) as call,patch("app.scientific_workspace.asyncio.sleep",new_callable=AsyncMock) as sleep:
            with self.assertRaises(RuntimeError):await route_workspace("full context",set())
            self.assertEqual(call.await_count,4)
            self.assertEqual([x.args[0] for x in sleep.await_args_list],[20,45,60])
class IsolatedSectionTests(unittest.TestCase):
    def test_composed_section_preserves_selected_source_ids(self):
        from app.scientific_workspace import validate_plan
        p={"action":"section","geoms":["geom-1"],"isolate_section":True,"narration":"Inspect the original cut surface only."}
        self.assertTrue(validate_plan(p,{"geom-1","geom-2"})["isolate_section"])
        for change in ({"isolate_section":"true"},{"action":"focus"}):
            with self.assertRaises(ValueError):validate_plan(dict(p,**change),{"geom-1","geom-2"})
if __name__=="__main__":unittest.main()

class IndependentCutViewTests(unittest.TestCase):
    def test_optional_views_and_validation(self):
        from app.scientific_workspace import validate_plan
        p={"action":"section","geoms":["g"],"narration":"Show only existing geometry in the cut."}
        normal=validate_plan(p,{"g"})
        self.assertFalse(normal["isolate_section"])
        self.assertEqual(normal["section_view"]["side"],"positive")
        view={"axis":"z","position":.35,"side":"both","transparent":True}
        self.assertEqual(validate_plan(dict(p,section_view=view,isolate_view=True),{"g"})["section_view"],view)
        for bad in ({"axis":"w"},{"position":2},{"position":True},{"side":"invent"},{"transparent":"yes"}):
            with self.assertRaises(ValueError):validate_plan(dict(p,section_view=bad),{"g"})
        with self.assertRaises(ValueError):validate_plan(dict(p,action="restore",section_view=view),{"g"})

class ExplicitVisibilityTests(unittest.TestCase):
    def test_independent_visibility(self):
        from app.scientific_workspace import validate_plan
        p={"action":"section","geoms":["g"],"narration":"Inspect the source geometry."}
        for choice in ("assembly","selected_only"):
            for side in ("positive","negative","both"):
                out=validate_plan(dict(p,visibility=choice,section_view={"side":side}),{"g"},require_visibility=True)
                self.assertEqual(out["visibility"],choice)
                self.assertEqual(out["isolate_section"],choice=="selected_only")
                self.assertEqual(out["section_view"]["side"],side)
        for bad in ({},{"visibility":"unknown"},{"visibility":"assembly","isolate_section":True}):
            with self.assertRaises(ValueError):validate_plan(dict(p,**bad),{"g"},require_visibility=True)
    def test_transparency_visibility(self):
        from app.scientific_workspace import validate_plan
        p={"action":"transparent","geoms":["g"],"narration":"Inspect the translucent geometry.","visibility":"selected_only"}
        self.assertTrue(validate_plan(p,{"g"},require_visibility=True)["isolate_view"])
