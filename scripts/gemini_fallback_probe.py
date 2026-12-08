"""One real alternate-model preflight; original test runs only if valid JSON returns."""
import asyncio,json,os
import httpx
from app.experimental_gemini import complete
from app.library_structural import object_json
async def main():
    async with httpx.AsyncClient(timeout=60,trust_env=False) as client:
        raw=await complete(client,"gemini","gemini-3.1-flash-lite",os.environ["GEMINI_API_KEY"],'Return exactly the JSON object {"answer":4} for 2+2.',1000)
        assert object_json(raw)=={"answer":4},"Unexpected live probe response"
        print("Live Gemini alternate-model preflight passed",flush=True)
if __name__=="__main__":asyncio.run(main())
