"""Actual authenticated hosted inference checks, with no credential logging."""
import asyncio,json,os
from pathlib import Path
import httpx
from app.providers import complete,hosted_config
async def main():
    results=[]
    configured=hosted_config()
    async with httpx.AsyncClient(timeout=httpx.Timeout(25,connect=6),trust_env=False) as client:
        for provider in ("groq","cloudflare","nvidia"):
            if provider not in configured:
                results.append({"provider":provider,"status":"not_configured"})
                continue
            key,models=configured[provider]
            for model in models:
                try:
                    text=await complete(client,provider,model,key,'Return exactly the JSON object {"answer": 42}.',256)
                    try:correct=json.loads(text.strip().removeprefix("```json").removesuffix("```").strip()).get("answer")==42
                    except (ValueError,AttributeError):correct=False
                    results.append({"provider":provider,"model":model,"status":200,"nonempty":bool(text.strip()),"structured_response":correct})
                except httpx.HTTPStatusError as e:
                    results.append({"provider":provider,"model":model,"status":e.response.status_code})
                except (httpx.HTTPError,ValueError,KeyError,IndexError,TypeError,AttributeError) as e:
                    results.append({"provider":provider,"model":model,"status":type(e).__name__})
    Path("hosted-provider-results.json").write_text(json.dumps(results,indent=2))
    print("HOSTED_RESULTS "+json.dumps(results),flush=True)
    for p in ("groq","cloudflare"):
        if p in configured and not any(x.get("provider")==p and x.get("structured_response") for x in results):
            raise SystemExit("No verified structured response from "+p)
    if not all(p in configured for p in ("groq","cloudflare")):raise SystemExit("Required test credentials missing or account ID invalid")
if __name__=="__main__":asyncio.run(main())
