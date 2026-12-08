import unittest,json
from app.online_model_discovery import Discovery,parse_gallery
GALLERY="| <a href='https://live.mujoco.org/?model=github:google-deepmind/mujoco_menagerie/main/example/scene.xml'>x</a> | Example Robot | 2 | [MIT](example/LICENSE) |"
class DiscoveryTest(unittest.TestCase):
    def test_dynamic_index_and_identity(self):
        def fetch(url):
            if url.endswith("/commits/main"):return json.dumps({"sha":"a"*40})
            if url.endswith("/"+("a"*40)+"/README.md"):return GALLERY
            if url.endswith("/example/README.md"):return "Example robot documentation"
            if url.endswith("/example/LICENSE"):return "MIT License"
            return '{"items":[]}'
        d=Discovery(fetch)
        with self.assertRaises(ValueError):d.inspect("example/scene.xml")
        self.assertEqual(d.search("unrelated plant")["curated_models"],[])
        hits=d.search("example robot")["curated_models"]
        self.assertEqual(hits[0]["id"],"example/scene.xml")
        self.assertTrue(d.inspect(hits[0]["id"])["loadable"])
        self.assertEqual(d.revision,"a"*40)
    def test_no_catalogue_substitution(self):
        self.assertEqual(parse_gallery("No model data"),[])
if __name__=="__main__":unittest.main()
