import unittest
from app.reference_retrieval import retrieve
class TestReferenceRetrieval(unittest.TestCase):
    def setUp(self):
        self.catalogue=[{"id":"a","search_names":["double pendulum","coupled pendulum"]},{"id":"b","search_names":["thermal diffusion"]}]
    def test_identity(self):
        r=retrieve([{"page":0,"content":"A double-pendulum system"}],self.catalogue)
        self.assertEqual(r["selected"]["id"],"a")
    def test_unknown(self):
        self.assertIsNone(retrieve([{"page":0,"content":"A semiconductor junction"}],self.catalogue)["selected"])
    def test_ambiguous(self):
        self.assertIsNone(retrieve([{"page":0,"content":"Double pendulum and thermal diffusion"}],self.catalogue)["selected"])
    def test_no_filename(self):
        self.assertIsNone(retrieve([{"page":0,"content":"A general model","title":"double pendulum"}],self.catalogue)["selected"])
if __name__=="__main__":unittest.main()
