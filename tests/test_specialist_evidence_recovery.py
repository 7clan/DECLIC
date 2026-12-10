import unittest
from app.source_evidence_index import build_index,resolve_evidence
from scripts.pdf_reference_lesson import normalized,validate_lesson
from scripts.specialist_model_agent import unresolved_review

class SourceEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.pages=[{"page":2,"text":"A demand curve links prices to quantities.\nA change in price moves along the curve. "*10},
                    {"page":7,"text":"A circuit contains an electrical source and resistance. Current depends on applied voltage and resistance."}]
        self.index=build_index(self.pages)
    def test_every_passage_literal_and_bounded(self):
        originals={p["page"]:p["text"] for p in self.pages}
        self.assertTrue(self.index)
        for x in self.index.values():
            self.assertIn(x["quote"],originals[x["page"]])
            self.assertTrue(15<=len(x["quote"])<=300)
    def test_resolve_preserves_source_page(self):
        eid=next(x for x in self.index if x.startswith("p7-"))
        p=resolve_evidence({"source_evidence_ids":[eid]},self.index)
        self.assertEqual(p["source_evidence"],[self.index[eid]])
    def test_reject_unknown_or_duplicate_ids(self):
        eid=next(iter(self.index))
        for ids in [["invented"],[eid,eid],[],[True]]:
            with self.subTest(ids=ids),self.assertRaises(ValueError):
                resolve_evidence({"source_evidence_ids":ids},self.index)
    def test_reject_model_authored_quote(self):
        with self.assertRaises(ValueError):
            resolve_evidence({"source_evidence_ids":[next(iter(self.index))],"source_evidence":[{"page":2,"quote":"Invented text"}]},self.index)
    def test_old_validator_still_enforces_actual_pdf(self):
        eid=next(iter(self.index))
        p={"title":"A useful illustration","steps":[{"title":"Overview","narration":"This is an illustrative source representation, not a simulation.","phase_range":[0,0],"focus_bodies":["source"],"visual_action":"focus"}],"components":[{"body":"source","name":"Source object","function":"An independently identifiable source component."}],"source_evidence_ids":[eid]}
        p=resolve_evidence(p,self.index)
        validate_lesson(p,self.pages,{"bodies":["source"]})
        p["source_evidence"][0]["quote"]="This quotation was never present in the input."
        with self.assertRaises(ValueError):validate_lesson(p,self.pages,{"bodies":["source"]})
    def test_no_source_text_rejected(self):
        with self.assertRaises(ValueError):build_index([{"page":1,"text":" "}])

class DiscoveryReviewTests(unittest.TestCase):
    def test_review_when_candidates_exist(self):
        for key in ("external_models","candidates","components"):
            self.assertTrue(unresolved_review({"decision":"unresolved"},[{"result":{key:[{"id":"a"}]}}],False))
    def test_no_forced_reuse_or_unbounded_retry(self):
        history=[{"result":{"candidates":[{"id":"a"}]}}]
        self.assertFalse(unresolved_review({"decision":"reuse"},history,False))
        self.assertFalse(unresolved_review({"decision":"unresolved"},history,True))
        self.assertFalse(unresolved_review({"decision":"unresolved"},[{"result":{"candidates":[]}}],False))
        self.assertFalse(unresolved_review({"decision":"unresolved"},[{"result":"no result"}],False))

if __name__=="__main__":unittest.main()
