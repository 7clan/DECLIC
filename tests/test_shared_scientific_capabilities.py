import unittest
from types import SimpleNamespace
from app.scientific_capabilities import route_guide,next_stage
from app.scientific_tool_contract import preflight_selection,normalize_limits,normalize_action

class SharedCapabilityTests(unittest.TestCase):
    def setUp(self):
        self.atlas=SimpleNamespace(seen={"atlas:a":{},"atlas:b":{}},inspected={})
        self.mol=SimpleNamespace(seen={"pubchem:222":{}},inspected={})
        self.loaded={}
        self.selection={"tool":"finish","arguments":{"decision":"reuse","id":"atlas:a","reason":"Useful static geometry","focus_bodies":["atlas:a","atlas:b"],"focus_joints":[],"edits_needed":"No dynamics."}}
    def test_catalogue_only_advertises_connected_tools(self):
        g=route_guide("specialist",{"search_atlas","inspect_atlas","search_molecule","inspect_molecule","load"})
        self.assertEqual(set(g["providers"]),{"atlas","pubchem"})
        self.assertIn("linear_elastic",g["construction_catalogue_not_callable_here"])
        self.assertIn("commons",g["other_provider_not_callable_here"])
        with self.assertRaises(ValueError):route_guide("specialist",{"search_atlas"})
    def test_native_and_workspace_scope(self):
        self.assertEqual(set(route_guide("native",{"search_cached","search_models","inspect_model","load_model"})["providers"]),{"menagerie"})
        self.assertEqual(route_guide("workspace",{"retrieve"})["providers"]["menagerie"]["tools"],["retrieve"])
    def test_advance_only_exact_explicit_selection(self):
        self.assertEqual(preflight_selection(self.selection,self.atlas,self.mol,self.loaded),{"stage":"inspect_atlas","ids":["atlas:a","atlas:b"]})
        self.atlas.inspected["external:ab"]=[{"id":"atlas:b"},{"id":"atlas:a"}]
        self.assertEqual(preflight_selection(self.selection,self.atlas,self.mol,self.loaded),{"stage":"load","id":"external:ab"})
        self.loaded["external:ab"]={"bodies":["external_0","external_1"],"retrieval":{"components":[{"id":"external_0","source_id":"atlas:a"},{"id":"external_1","source_id":"atlas:b"}]}}
        self.assertEqual(preflight_selection(self.selection,self.atlas,self.mol,self.loaded),{"stage":"bind_loaded","id":"external:ab"})
        bound={"tool":"finish","arguments":{**self.selection["arguments"],"id":"external:ab"}}
        self.assertEqual(normalize_action(bound,self.atlas,self.mol,self.loaded)["arguments"]["focus_bodies"],["external_0","external_1"])
    def test_no_unseen_mixed_or_broadened_geometry(self):
        for focus in [["atlas:unseen"],["pubchem:222"],["atlas:b","atlas:unseen"]]:
            self.selection["arguments"]["focus_bodies"]=focus
            self.assertIsNone(preflight_selection(self.selection,self.atlas,self.mol,self.loaded))
        self.selection["arguments"]["focus_bodies"]=["atlas:a"]
        self.atlas.inspected["external:ab"]=[{"id":"atlas:a"},{"id":"atlas:b"}]
        self.assertEqual(preflight_selection(self.selection,self.atlas,self.mol,self.loaded),{"stage":"inspect_atlas","ids":["atlas:a"]})
    def test_unresolved_never_converted_into_reuse(self):
        self.selection["arguments"]["decision"]="unresolved"
        self.assertIsNone(preflight_selection(self.selection,self.atlas,self.mol,self.loaded))
    def test_preserve_limitation_text(self):
        self.assertEqual(normalize_limits(self.selection["arguments"])["edits_needed"],["No dynamics."])
        with self.assertRaises(ValueError):normalize_limits({"edits_needed":[False]})
    def test_stage_state_matches_actual_inventory(self):
        self.atlas.inspected["external:ab"]=[{"id":"atlas:a"},{"id":"atlas:b"}]
        s=next_stage(self.atlas,self.mol,self.loaded)
        self.assertEqual(s["inspected"]["atlas"],[{"id":"external:ab","members":["atlas:a","atlas:b"]}])
        self.assertEqual(s["loaded"],{})
    def test_compound_load_only_after_inspection(self):
        self.selection["arguments"].update(id="222",focus_bodies=[])
        self.assertEqual(preflight_selection(self.selection,self.atlas,self.mol,self.loaded),{"stage":"inspect_molecule","id":"pubchem:222"})
        self.mol.inspected["pubchem:222"]={}
        self.assertEqual(preflight_selection(self.selection,self.atlas,self.mol,self.loaded),{"stage":"load","id":"pubchem:222"})
if __name__=="__main__":unittest.main()
