import unittest
from scripts.native_repair_patch import apply_patch, inventory, revision, plan_delta
import xml.etree.ElementTree as ET

class NativeRepairPatchTest(unittest.TestCase):
    def setUp(self):
        self.plan = {"mjcf": '<mujoco><worldbody><body name="a"><geom name="g" size="1"/></body><body name="b"><geom name="h" size="2"/></body></worldbody></mujoco>', "source_page": 3, "duration": 2, "loads": []}
    def patch(self, edits, **updates):
        return {"base_revision": revision(self.plan), "edits": edits, "plan_updates": updates, "rationale": "test"}
    def id(self, name):
        return next(x["id"] for x in inventory(self.plan) if x["attributes"].get("name") == name)
    def test_preserve_unedited_geometry_and_plan(self):
        p = apply_patch(self.plan, self.patch([{"op":"set_attribute","id":self.id("g"),"key":"size","old":"1","value":"3"}]))
        root = ET.fromstring(p["mjcf"])
        self.assertEqual(root.find(".//geom[@name='h']").get("size"), "2")
        self.assertEqual(root.find(".//geom[@name='g']").get("size"), "3")
        self.assertEqual(p["source_page"], 3)
        self.assertEqual(plan_delta(self.plan,p), {})
        self.assertIn('size="1"', self.plan["mjcf"])
    def test_failed_patch_is_transactional(self):
        p = self.patch([{"op":"set_attribute","id":self.id("g"),"key":"size","old":"1","value":"3"},{"op":"set_attribute","id":self.id("h"),"key":"size","old":"wrong","value":"9"}])
        with self.assertRaises(ValueError): apply_patch(self.plan,p)
        self.assertIn('size="1"',self.plan["mjcf"])
    def test_stale_patch(self):
        p=self.patch([]); p["base_revision"]="stale"
        with self.assertRaises(ValueError): apply_patch(self.plan,p)
    def test_append_and_remove(self):
        p=apply_patch(self.plan,self.patch([{"op":"append_child","id":self.id("a"),"xml":'<site name="anchor" pos="0 0 0"/>'},{"op":"remove_element","id":self.id("h")}]))
        r=ET.fromstring(p["mjcf"])
        self.assertIsNotNone(r.find(".//site[@name='anchor']"))
        self.assertIsNone(r.find(".//geom[@name='h']"))
    def test_reject_source_replacement_and_declarations(self):
        with self.assertRaises(ValueError): apply_patch(self.plan,self.patch([],source_page=9))
        with self.assertRaises(ValueError): apply_patch(self.plan,self.patch([{"op":"append_child","id":self.id("a"),"xml":"<!DOCTYPE x><x/>"}]))
    def test_plan_only(self):
        p=apply_patch(self.plan,self.patch([],duration=3))
        self.assertEqual(p["mjcf"],self.plan["mjcf"])
        self.assertEqual(plan_delta(self.plan,p),{"duration":{"before":2,"after":3}})
if __name__ == "__main__": unittest.main()
