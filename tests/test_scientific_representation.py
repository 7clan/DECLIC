import unittest
from app.scientific_representation import cards,index,read_cards,check_contract
class GuideTests(unittest.TestCase):
    def test_catalogue(self):
        self.assertGreaterEqual(len(cards()),20)
        self.assertEqual(len(index()),len(cards()))
        for k,r in cards().items():
            self.assertTrue(all(r[x] for x in ("representations","invariants","avoid","tools","reference")))
            self.assertTrue(r["reference"].startswith("https://"))
        self.assertEqual(read_cards(["architecture","structures"])[1]["id"],"structures")
    def test_unknown(self):
        with self.assertRaises(ValueError):read_cards(["not_a_guide"])
        with self.assertRaises(ValueError):check_contract({})
if __name__=="__main__":unittest.main()
