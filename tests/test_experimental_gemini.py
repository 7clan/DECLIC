import os,unittest
from unittest.mock import AsyncMock,patch
import httpx
from app import experimental_gemini as g

def error(status):
    req=httpx.Request("POST","https://generativelanguage.googleapis.com/v1beta/test")
    return httpx.HTTPStatusError("test",request=req,response=httpx.Response(status,request=req))

class FallbackTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        g._cooldowns.clear();g._last_errors.clear()
        self.env=patch.dict(os.environ,{"DECLIC_GEMINI_FALLBACK_MODELS":"gemini-3.1-flash-lite,gemini-3.6-flash"})
        self.env.start();self.addCleanup(self.env.stop)
    async def invoke(self,prompt="same prompt"):
        return await g.complete(None,"gemini","gemini-3.5-flash-lite","test-key",prompt,7000)
    async def test_primary_success(self):
        with patch.object(g,"_complete",AsyncMock(return_value="ok")) as api:
            self.assertEqual(await self.invoke(),"ok");self.assertEqual(api.await_count,1)
    async def test_quota_and_permission_fallback(self):
        with patch.object(g,"_complete",AsyncMock(side_effect=[error(429),error(403),"ok","next"])) as api:
            self.assertEqual(await self.invoke(),"ok")
            self.assertEqual([c.args[2] for c in api.await_args_list],["gemini-3.5-flash-lite","gemini-3.1-flash-lite","gemini-3.6-flash"])
            self.assertEqual(await self.invoke(),"next")
            self.assertEqual(api.await_args.args[2],"gemini-3.6-flash")
            self.assertTrue(all(c.args[3]=="test-key" for c in api.await_args_list))
    async def test_image_prompt_identity(self):
        class Image(str):pass
        prompt=Image("image prompt");prompt.declic_images=[{"page":1,"data":"example"}]
        with patch.object(g,"_complete",AsyncMock(side_effect=[error(503),"ok"])) as api:
            self.assertEqual(await self.invoke(prompt),"ok")
            self.assertTrue(all(c.args[4] is prompt and c.args[5]==7000 for c in api.await_args_list))
    async def test_all_denied(self):
        with patch.object(g,"_complete",AsyncMock(side_effect=[error(403),error(403),error(403)])) as api:
            with self.assertRaises(httpx.HTTPStatusError):await self.invoke()
            self.assertEqual(api.await_count,3)
            with self.assertRaises(httpx.HTTPStatusError):await self.invoke()
            self.assertEqual(api.await_count,3)
    async def test_bad_request_not_retried(self):
        with patch.object(g,"_complete",AsyncMock(side_effect=error(400))) as api:
            with self.assertRaises(httpx.HTTPStatusError):await self.invoke()
            self.assertEqual(api.await_count,1)
    async def test_not_found_fallback(self):
        with patch.object(g,"_complete",AsyncMock(side_effect=[error(404),"ok"])) as api:
            self.assertEqual(await self.invoke(),"ok")
            self.assertEqual(api.await_args.args[2],"gemini-3.1-flash-lite")
    async def test_read_timeout_fallback(self):
        with patch.object(g,"_complete",AsyncMock(side_effect=[httpx.ReadTimeout("test"),"ok","next"])) as api:
            self.assertEqual(await self.invoke(),"ok")
            self.assertEqual(api.await_args.args[2],"gemini-3.1-flash-lite")
            self.assertEqual(await self.invoke(),"next")
            self.assertEqual(api.await_args.args[2],"gemini-3.1-flash-lite")
    async def test_transient_outage_not_masked_by_missing_models(self):
        now=[100.]
        async def sleep(seconds):now[0]+=seconds
        with patch.object(g,"_now",side_effect=lambda:now[0]),patch.object(g.asyncio,"sleep",side_effect=sleep),patch.object(g,"_complete",AsyncMock(side_effect=[error(503),error(404),error(404),"recovered"])) as api:
            self.assertEqual(await self.invoke(),"recovered")
            self.assertEqual(api.await_count,4)
            self.assertEqual(api.await_args.args[2],"gemini-3.5-flash-lite")
            self.assertGreaterEqual(now[0],130.)
    async def test_long_retry_after_preserved(self):
        quota=error(429);quota.response.headers["Retry-After"]="600"
        with patch.object(g,"_complete",AsyncMock(side_effect=[quota,error(404),error(404)])) as api:
            with self.assertRaises(httpx.HTTPStatusError) as ctx:await self.invoke()
            self.assertEqual(ctx.exception.response.status_code,429)
            self.assertEqual(api.await_count,3)
    async def test_no_cross_provider(self):
        with patch.object(g,"_complete",AsyncMock()) as api:
            with self.assertRaises(ValueError):
                await g.complete(None,"other","model","key","prompt")
            api.assert_not_called()

if __name__=="__main__":unittest.main()
