import unittest,json,urllib.error,tempfile,time
from pathlib import Path
from unittest.mock import patch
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
    def test_rate_limited_rest_uses_git_revision_and_local_catalogue(self):
        calls=[]
        def fetch(url):
            calls.append(url)
            if url.endswith("/commits/main"):raise urllib.error.HTTPError(url,403,"rate limit",{},None)
            if url.endswith("/README.md"):return GALLERY
            raise AssertionError(url)
        d=Discovery(fetch,revision_fetch=lambda:"b"*40)
        self.assertEqual(d.search("example robot")["catalogue_origin"],"Git protocol revision")
        self.assertEqual(d.search("example")["curated_models"][0]["revision"],"b"*40)
        self.assertEqual(len(calls),2)
    def test_cache_avoids_network_for_curated_search(self):
        with tempfile.TemporaryDirectory() as folder:
            cache=Path(folder)/"catalogue.json"
            cache.write_text(json.dumps({"saved_at":time.time(),"revision":"a"*40,"readme":GALLERY}))
            d=Discovery(lambda url:self.fail("Unexpected network call"),cache_path=cache)
            self.assertEqual(d.search("example")["catalogue_origin"],"cached immutable public catalogue")
    def test_external_search_limit_does_not_block_curated_results(self):
        calls=[]
        def fetch(url):
            calls.append(url)
            if url.endswith("/commits/main"):return json.dumps({"sha":"a"*40})
            if url.endswith("/README.md"):return GALLERY
            raise urllib.error.HTTPError(url,429,"rate limit",{},None)
        d=Discovery(fetch)
        self.assertEqual(d.search("unrelated")["external_search_error"],"HTTP 429")
        self.assertTrue(d.search("example")["curated_models"])
        d.search("different unrelated")
        self.assertEqual(len(calls),3)
    def test_auth_only_on_github_api(self):
        from app.online_model_discovery import get
        requests=[]
        class Response:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,n):return b'{}'
        def open_url(req,timeout):requests.append(req);return Response()
        with patch.dict("os.environ",{"DECLIC_GITHUB_READ_TOKEN":"test-token"}),patch("urllib.request.urlopen",open_url):
            get("https://api.github.com/repos/example/test")
            get("https://raw.githubusercontent.com/example/test/main/README.md")
            get("https://api.github.com.example.org/test")
        self.assertEqual(requests[0].get_header("Authorization"),"Bearer test-token")
        self.assertFalse(any(r.get_header("Authorization") for r in requests[1:]))
if __name__=="__main__":unittest.main()
