"""Gemini-only fallback for explicitly cloud-enabled experimental agents.
Never switch providers, API keys or projects; preserve the entire prompt.
Model availability and quotas depend on the configured Google project.
"""
import os,time,math,re,asyncio
import httpx
from app.providers import complete as _complete

DEFAULT_MODELS=("gemini-3.1-flash-lite","gemini-3.6-flash","gemini-3.8-flash","gemini-3-flash","gemini-2.5-flash-lite")
_FALLBACK_CODES={403,404,429,500,502,503,504}
_cooldowns={}
_last_errors={}

def models(primary):
    configured=os.getenv("DECLIC_GEMINI_FALLBACK_MODELS",",".join(DEFAULT_MODELS))
    return list(dict.fromkeys([primary]+[m.strip() for m in configured.split(",") if re.fullmatch(r"gemini-[A-Za-z0-9.-]+",m.strip())]))

def cooldown_delay(error):
    status=error.response.status_code
    if status in (403,404):return 300
    if status==429:
        try:delay=float(error.response.headers.get("Retry-After","60"))
        except (ValueError,TypeError):delay=60
        return max(60,min(86400,delay)) if math.isfinite(delay) else 60
    return 30

async def complete(client,provider,model,key,prompt,budget=3000):
    if provider!="gemini":raise ValueError("Experimental fallback is Gemini-only")
    last=None
    for candidate in models(model):
        if _cooldowns.get(candidate,0)>time.monotonic():
            last=_last_errors.get(candidate,last)
            continue
        print("Experimental Gemini attempt model="+candidate,flush=True)
        try:
            result=await asyncio.wait_for(_complete(client,"gemini",candidate,key,prompt,budget),timeout=90)
            print("Experimental Gemini success model="+candidate,flush=True)
            return result
        except httpx.HTTPStatusError as exc:
            status=exc.response.status_code
            if status not in _FALLBACK_CODES:raise
            _cooldowns[candidate]=time.monotonic()+cooldown_delay(exc)
            _last_errors[candidate]=exc;last=exc
            print(f"Experimental Gemini unavailable model={candidate} HTTP={status}; trying next eligible model",flush=True)
        except (httpx.TimeoutException,httpx.NetworkError,asyncio.TimeoutError) as exc:
            _cooldowns[candidate]=time.monotonic()+60
            _last_errors[candidate]=exc;last=exc
            print(f"Experimental Gemini unavailable model={candidate} error={type(exc).__name__}; trying next eligible model",flush=True)
    if last is not None:raise last
    raise RuntimeError("No eligible Gemini model")
