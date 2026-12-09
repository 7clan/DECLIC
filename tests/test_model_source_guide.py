import unittest
from app.model_source_guide import SOURCE_GUIDE,ROUTING_GUIDANCE,validate_source,retrieve_candidates

class Native:
    def __init__(self,calls):self.calls=calls
    def search(self,q):
        self.calls.append(("menagerie",q))
        return {"curated_models":[{"id":"model/scene.xml"}]}
    def inspect(self,id):
        return {"id":id,"name":"native candidate","source_url":"https://example.org/native","license":"MIT","loadable":True}
class External:
    def __init__(self,calls):self.calls=calls
    def search(self,q,source):
        self.calls.append((source,q))
        rows=[{"id":"atlas:"+str(i),"name":"anatomical part","source":"BodyParts3D","kind":"static","source_url":"https://example.org/atlas","license":"CC BY 4.0"} for i in range(12)] if source in ("atlas","all") else []
        if source in ("commons","all"):rows.append({"id":"commons:1","name":"external candidate","source":"Wikimedia Commons","kind":"static","source_url":"https://example.org/commons","license":"CC BY 4.0"})
        return {"external_models":rows,"source_errors":{}}
class SourceGuideTests(unittest.TestCase):
    def test_guide_real_providers(self):
        self.assertEqual(set(SOURCE_GUIDE),{"menagerie","atlas","commons"})
        self.assertTrue(all(x["limits"] and x["search"] and x["representation"] for x in SOURCE_GUIDE.values()))
        self.assertIn("not by rigid subject keywords",ROUTING_GUIDANCE)
        self.assertIn("MuJoCo FIRST for all mechanical engineering and physical-system lessons",ROUTING_GUIDANCE)
        self.assertIn("use relevant external providers first",ROUTING_GUIDANCE)
        self.assertIn("Construction in this PDF retrieval route is not yet connected",ROUTING_GUIDANCE)
        self.assertIn("not a universal scientific solver",ROUTING_GUIDANCE)
        with self.assertRaises(ValueError):validate_source("invented-provider")
    def test_selected_source_only(self):
        for source in ("menagerie","atlas","commons"):
            with self.subTest(source=source):
                calls=[]
                d=retrieve_candidates("public object",source,lambda:Native(calls),lambda:External(calls))
                self.assertEqual(calls,[(source,"public object")])
                self.assertTrue(d["candidates"])
                self.assertIn("Original model retained",d["retrieval_status"])
                if source!="menagerie":self.assertTrue(all(x["loadable"] is None for x in d["candidates"]))
    def test_all_keeps_each_provider(self):
        calls=[]
        d=retrieve_candidates("object","all",lambda:Native(calls),lambda:External(calls))
        self.assertEqual(calls,[("menagerie","object"),("all","object")])
        self.assertEqual({x["source"] for x in d["candidates"]},{"MuJoCo Menagerie","BodyParts3D","Wikimedia Commons"})
        self.assertEqual(len(d["candidates"]),8)
    def test_independent_provider_failure(self):
        def fail():raise ValueError("unavailable")
        calls=[]
        d=retrieve_candidates("object","all",fail,lambda:External(calls))
        self.assertEqual(d["source_errors"],{"menagerie":"ValueError"})
        self.assertTrue(d["candidates"])
if __name__=="__main__":unittest.main()
