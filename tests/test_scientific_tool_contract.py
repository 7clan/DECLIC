import json,unittest
from types import SimpleNamespace
from app.scientific_tool_contract import parse_actions,resolve_id,resolve_list,normalize_action

TOOLS={"search_atlas","search_molecule","inspect_atlas","inspect_molecule","load","finish"}
def action(tool,**args):return {"tool":tool,"arguments":args}

class ToolContractTests(unittest.TestCase):
    def setUp(self):
        self.atlas=SimpleNamespace(seen={"atlas:FMA7088":{}, "atlas:FMA7166":{}, "atlas:FMA7165":{}},inspected={"external:531206152728c7dbaaf15bac":[{"id":"atlas:FMA7088"},{"id":"atlas:FMA7166"}]})
        self.molecule=SimpleNamespace(seen={"pubchem:222":{}},inspected={"pubchem:222":{}})
        self.loaded={"pubchem:222":{"bodies":["external_0","external_1"],"retrieval":{"components":[{"id":"external_0","source_id":"pubchem:222:atom_0"},{"id":"external_1","source_id":"pubchem:222:bond_0"}]}}}
    def test_singleton_array(self):
        a=action("inspect_molecule",id="222")
        self.assertEqual(parse_actions(json.dumps([a]),TOOLS),([a],0))
    def test_batch_searches_defer_dependent_finish(self):
        searches=[action("search_atlas",query=q) for q in ["lung","trachea","diaphragm"]]
        self.assertEqual(parse_actions(json.dumps(searches+[action("finish",decision="unresolved")]),TOOLS),(searches,1))
    def test_inspect_load_not_batched(self):
        a=action("inspect_molecule",id="222")
        self.assertEqual(parse_actions(json.dumps([a,action("load",id="222")]),TOOLS),([a],1))
    def test_actual_atlas_string(self):
        a=normalize_action(action("inspect_atlas",ids="FMA7088, FMA7166, FMA7165"),self.atlas,self.molecule,self.loaded)
        self.assertEqual(a["arguments"]["ids"],["atlas:FMA7088","atlas:FMA7166","atlas:FMA7165"])
    def test_compound_suffix_or_number(self):
        for value in ("222",222,"pubchem:222"):
            a=normalize_action(action("inspect_molecule",id=value),self.atlas,self.molecule,self.loaded)
            self.assertEqual(a["arguments"]["id"],"pubchem:222")
    def test_reject_ambiguous_or_invented_id(self):
        for value,known in [("222",["pubchem:222","other:222"]),("123",["pubchem:222"]),("wrong:222",["pubchem:222"]),(True,["x:True"])]:
            with self.assertRaises(ValueError):resolve_id(value,known)
    def test_load_does_not_broaden_component_to_assembly(self):
        with self.assertRaisesRegex(ValueError,"external:531206152728c7dbaaf15bac"):
            normalize_action(action("load",id="atlas:FMA7088"),self.atlas,self.molecule,self.loaded)
    def test_load_only_inspected(self):
        self.molecule.inspected.clear()
        with self.assertRaises(ValueError):normalize_action(action("load",id="222"),self.atlas,self.molecule,self.loaded)
    def test_focus_exact_source_id(self):
        a=normalize_action(action("finish",decision="reuse",id="222",focus_bodies=["pubchem:222:atom_0","bond_0"]),self.atlas,self.molecule,self.loaded)
        self.assertEqual(a["arguments"]["focus_bodies"],["external_0","external_1"])
    def test_compound_id_is_not_atom(self):
        with self.assertRaises(ValueError):normalize_action(action("finish",decision="reuse",id="222",focus_bodies=["222"]),self.atlas,self.molecule,self.loaded)
    def test_duplicate_components_rejected(self):
        with self.assertRaises(ValueError):resolve_list(["FMA7088","atlas:FMA7088"],self.atlas.seen)
    def test_malformed_or_unapproved_actions(self):
        for raw in ["not JSON",json.dumps([action("unknown")]),json.dumps([action("load",id="x")]*7),json.dumps({"tool":"load","arguments":[]})]:
            with self.assertRaises(ValueError):parse_actions(raw,TOOLS)

if __name__=="__main__":unittest.main()
