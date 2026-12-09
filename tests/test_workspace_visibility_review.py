"""Regression for independent, current-turn visibility intent verification."""
import json
import unittest
from unittest.mock import AsyncMock,patch

from app.scientific_workspace import (validate_visibility_review,review_visual_visibility,
    checked_workspace_plan,route_workspace)

def raw_plan(visibility,action="section"):
    return {"action":action,"geoms":["g"],"visibility":visibility,
            "narration":"Inspect the existing geometry.", "section_view":{"axis":"z","side":"both"}}

def selected(visibility,action="section"):
    return (raw_plan(visibility,action),"gemini","test")

class VisibilityReviewTests(unittest.TestCase):
    def test_evidence_grounded_in_current_request(self):
        q="Show only the component and hide all surrounding parts."
        self.assertEqual(validate_visibility_review({"visibility":"selected_only","evidence":"hide all surrounding parts"},q),"selected_only")
        for invalid in ({"visibility":"assembly","evidence":"keep everything visible"},
                        {"visibility":"selected_only","evidence":""},
                        {"visibility":None,"evidence":"hide"},
                        {"visibility":"unknown","evidence":"hide"},
                        {"visibility":None,"evidence":"","action":"restore"}):
            with self.assertRaises(ValueError):validate_visibility_review(invalid,q)
        self.assertIsNone(validate_visibility_review({"visibility":None,"evidence":""},q))

class WorkspaceReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_conflicting_history_cannot_override_current_isolation(self):
        q="Show only the index finger, cut through the middle and hide the rest of the model."
        prompt="Prior request: keep entire assembly visible. Current: "+q
        with patch("app.scientific_workspace.route_workspace",new_callable=AsyncMock,side_effect=[selected("assembly"),selected("selected_only")]) as planner,patch("app.scientific_workspace.review_visual_visibility",new_callable=AsyncMock,return_value="selected_only") as reviewer:
            result=await checked_workspace_plan(prompt,{"g"},q)
        self.assertEqual(result[0]["visibility"],"selected_only")
        reviewer.assert_awaited_once_with(q)
        self.assertEqual(planner.await_args.kwargs,{"required_visibility":"selected_only","required_action":"section"})
        self.assertEqual(planner.await_args.args[1],{"g"})
    async def test_reverse_transition_can_restore_surroundings(self):
        q="Keep the rest of the assembly visible while cutting only the shaft."
        with patch("app.scientific_workspace.route_workspace",new_callable=AsyncMock,side_effect=[selected("selected_only"),selected("assembly")]) as planner,patch("app.scientific_workspace.review_visual_visibility",new_callable=AsyncMock,return_value="assembly"):
            self.assertEqual((await checked_workspace_plan(q,{"g"},q))[0]["visibility"],"assembly")
        self.assertEqual(planner.await_args.kwargs["required_visibility"],"assembly")
    async def test_independent_review_has_no_previous_proposal(self):
        q="أخف باقي الأجزاء وأظهر المقطع وحده."
        async def route(prompt,validator,**kwargs):
            self.assertNotIn("Prior request",prompt)
            self.assertIn(q,prompt)
            return validator(json.dumps({"visibility":"selected_only","evidence":"أخف باقي الأجزاء"})),"gemini","test"
        with patch("app.scientific_workspace.route",side_effect=route):
            self.assertEqual(await review_visual_visibility(q),"selected_only")
    async def test_unspecified_visibility_preserves_plan(self):
        q="Cut the left component at its midpoint."
        with patch("app.scientific_workspace.route_workspace",new_callable=AsyncMock,return_value=selected("assembly")) as planner,patch("app.scientific_workspace.review_visual_visibility",new_callable=AsyncMock,return_value=None):
            self.assertEqual((await checked_workspace_plan(q,{"g"},q))[0]["visibility"],"assembly")
        planner.assert_awaited_once()
    async def test_nonvisual_action_not_replanned(self):
        result=({"action":"restore","geoms":[],"narration":"Restore the entire model."},"gemini","test")
        with patch("app.scientific_workspace.route_workspace",new_callable=AsyncMock,return_value=result),patch("app.scientific_workspace.review_visual_visibility",new_callable=AsyncMock) as reviewer:
            self.assertEqual(await checked_workspace_plan("Restore",{"g"},"Restore"),result)
        reviewer.assert_not_awaited()
    async def test_unavailable_review_does_not_apply_unverified_view(self):
        with patch("app.scientific_workspace.route_workspace",new_callable=AsyncMock,return_value=selected("assembly")),patch("app.scientific_workspace.route",new_callable=AsyncMock,return_value=None):
            with self.assertRaisesRegex(RuntimeError,"current model preserved"):
                await checked_workspace_plan("question",{"g"},"Hide the other parts.")
    async def test_repair_validator_rejects_wrong_visibility_or_action(self):
        calls=[]
        async def route(prompt,validator,**kwargs):
            calls.append(prompt)
            if len(calls)==1:
                with self.assertRaises(ValueError):validator(json.dumps(raw_plan("assembly")))
                wrong=raw_plan("selected_only","focus");wrong.pop("section_view")
                with self.assertRaises(ValueError):validator(json.dumps(wrong))
                return None
            return validator(json.dumps(raw_plan("selected_only"))),"gemini","test"
        with patch("app.scientific_workspace.route",side_effect=route),patch("app.scientific_workspace.asyncio.sleep",new_callable=AsyncMock):
            result=await route_workspace("repair",{"g"},required_visibility="selected_only",required_action="section")
        self.assertEqual(result[0]["visibility"],"selected_only")
        self.assertTrue(result[0]["isolate_section"])
        self.assertEqual(result[0]["section_view"]["side"],"both")
        self.assertEqual(len(calls),2)
