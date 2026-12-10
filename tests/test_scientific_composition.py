import unittest
from types import SimpleNamespace
from app.scientific_composition import selected_ids,inspect_selection,selection_receipt

class FakeAtlas:
    def __init__(self):
        self.seen={"atlas:one":{"id":"atlas:one","source":"BodyParts3D"},
                   "atlas:two":{"id":"atlas:two","source":"BodyParts3D"},
                   "atlas:three":{"id":"atlas:three","source":"BodyParts3D"},
                   "commons:other":{"id":"commons:other","source":"Wikimedia Commons"}}
        self.inspected={"external:base":[self.seen["atlas:one"],self.seen["atlas:two"]]}
    def inspect(self,ids):
        mid="external:"+",".join(sorted(ids))
        self.inspected[mid]=[self.seen[x] for x in ids]
        return {"id":mid}

class CompositionTests(unittest.TestCase):
    def setUp(self):
        self.atlas=FakeAtlas()
        self.mol=SimpleNamespace(seen={"pubchem:42":{},"pubchem:43":{}},inspected={})
        self.args={"base_id":"external:base","component_ids":["atlas:three"],"reason":"Complementary component from the same source frame","edits_needed":["No dynamics"]}
    def select(self):return selected_ids(self.args,self.atlas,self.mol,{})
    def test_extend_preserves_base_members(self):
        plan=self.select()
        self.assertEqual(plan["members"],["atlas:one","atlas:two","atlas:three"])
        self.assertEqual(len(self.atlas.inspected["external:base"]),2)
    def test_duplicate_base_component_not_reimported(self):
        self.args["component_ids"]=["atlas:two","atlas:three"]
        self.assertEqual(len(self.select()["members"]),3)
    def test_unseen_ids_rejected(self):
        self.args["component_ids"]=["atlas:unknown"]
        with self.assertRaises(ValueError):self.select()
    def test_cross_source_fusion_rejected(self):
        for candidate in ("commons:other","pubchem:42"):
            self.args["component_ids"]=[candidate]
            with self.assertRaises(ValueError):self.select()
    def test_multiple_conformers_not_fused(self):
        self.args.update(base_id=None,component_ids=["pubchem:42","pubchem:43"])
        with self.assertRaises(ValueError):self.select()
    def test_independent_commons_allowed(self):
        self.args.update(base_id=None,component_ids=["commons:other"])
        self.assertEqual(self.select()["source"],"Wikimedia Commons")
    def test_inspected_union_is_explicit(self):
        p,provider,mid,metadata=inspect_selection(self.args,self.atlas,self.mol,{})
        self.assertIs(provider,self.atlas)
        self.assertEqual({r["id"] for r in provider.inspected[mid]},set(p["members"]))
    def test_receipt_rejects_missing_or_extra_components(self):
        p=self.select()
        inventory={"external_static":True,"retrieval":{"components":[{"source_id":x} for x in p["members"]]}}
        self.assertEqual(selection_receipt(p,inventory)["members"],p["members"])
        inventory["retrieval"]["components"].pop()
        with self.assertRaises(ValueError):selection_receipt(p,inventory)
    def test_missing_behavior_record_preserved(self):
        p=self.select()
        self.assertEqual(p["edits_needed"],["No dynamics"])
    def test_no_implicit_selection(self):
        self.args.update(base_id=None,component_ids=[])
        with self.assertRaises(ValueError):self.select()
if __name__=="__main__":unittest.main()
