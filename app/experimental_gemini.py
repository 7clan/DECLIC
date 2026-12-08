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

def _now():return time.monotonic()

def transient(exc):
    if isinstance(exc,httpx.HTTPStatusError):return exc.response.status_code in (429,500,502,503,504)
    return isinstance(exc,(httpx.TimeoutException,httpx.NetworkError,asyncio.TimeoutError))

async def complete(client,provider,model,key,prompt,budget=3000):
    if provider!="gemini":raise ValueError("Experimental fallback is Gemini-only")
    candidates=models(model)
    for sweep in range(2):
        for candidate in candidates:
            if _cooldowns.get(candidate,0)>_now():continue
            print("Experimental Gemini attempt model="+candidate,flush=True)
            try:
                result=await asyncio.wait_for(_complete(client,"gemini",candidate,key,prompt,budget),timeout=90)
                _cooldowns.pop(candidate,None);_last_errors.pop(candidate,None)
                print("Experimental Gemini success model="+candidate,flush=True)
                return result
            except httpx.HTTPStatusError as exc:
                status=exc.response.status_code
                if status not in _FALLBACK_CODES:raise
                _cooldowns[candidate]=_now()+cooldown_delay(exc)
                _last_errors[candidate]=exc
                print(f"Experimental Gemini unavailable model={candidate} HTTP={status}; trying next eligible model",flush=True)
            except (httpx.TimeoutException,httpx.NetworkError,asyncio.TimeoutError) as exc:
                _cooldowns[candidate]=_now()+60
                _last_errors[candidate]=exc
                print(f"Experimental Gemini unavailable model={candidate} error={type(exc).__name__}; trying next eligible model",flush=True)
        # Prefer transient failures over absent/denied models so the last 404
        # cannot mask a recoverable outage. Respect all retry-after cooldowns.
        retryable=[c for c in candidates if transient(_last_errors.get(c))]
        if sweep==0 and retryable:
            delay=max(0,min(_cooldowns.get(c,0)-_now() for c in retryable))
            if delay<=65:
                print(f"Experimental Gemini transient outage; retrying after {delay:.1f}s cooldown",flush=True)
                await asyncio.sleep(delay+.1)
                continue
        errors=[_last_errors[c] for c in candidates if c in _last_errors]
        if errors:
            raise next((e for e in errors if transient(e)),errors[-1])
        raise RuntimeError("No eligible Gemini model")
