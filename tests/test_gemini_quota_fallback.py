import asyncio
import httpx
from scripts.gemini_quota_fallback import GeminiFallback,MODELS,classify,eligible_models
from app.library_structural import stage_identity

def error(status,details=None,message="",headers=None):
    request=httpx.Request("POST","https://example.invalid/")
    response=httpx.Response(status,request=request,headers=headers,json={"error":{"message":message,"details":details or []}})
    return httpx.HTTPStatusError("test",request=request,response=response)

def exercise(status,details=None,message="",headers=None):
    events=[];calls=[];clock=[0]
    router=GeminiFallback(clock=lambda:clock[0])
    async def complete(model):
        calls.append(model)
        if model==MODELS[0]:raise error(status,details,message,headers)
        return "ok"
    async def run():
        a=await router.route(complete,lambda x:x,events.append)
        b=await router.route(complete,lambda x:x,events.append)
        return a,b
    return asyncio.run(run()),calls,events,router

def test_model_quota_switch_and_cooldown():
    a,c,e,r=exercise(429,headers={"Retry-After":"120"})
    assert a==(("ok","gemini",MODELS[1]),)*2
    assert c==[MODELS[0],MODELS[1],MODELS[1]]
    assert r.cooldowns[MODELS[0]]==120

def test_shared_quota_stops_all_models():
    a,c,e,r=exercise(429,message="Project spend cap exceeded")
    assert a==(None,None) and c==[MODELS[0]] and r.shared_until>0

def test_daily_model_quota_and_structured_delay():
    d=[{"violations":[{"quotaId":"GenerateRequestsPerDayPerProjectPerModel-FreeTier","quotaDimensions":{"model":MODELS[0]}}]},{"retryDelay":"180s"}]
    a,c,e,r=exercise(429,d)
    assert a[0][2]==MODELS[1] and e[0]["outcome"]=="daily_quota" and r.cooldowns[MODELS[0]]>=180

def test_outage_switch_and_request_failure_not_retried():
    a,c,e,r=exercise(503)
    assert a[0][2]==MODELS[1] and e[0]["outcome"]=="transient"
    a,c,e,r=exercise(400)
    assert a==(None,None) and c==[MODELS[0],MODELS[0]]

def test_validation_failure_preserves_repair_path():
    calls=[];events=[]
    async def complete(model):calls.append(model);return "bad"
    def reject(raw):raise ValueError("schema")
    result=asyncio.run(GeminiFallback().route(complete,reject,events.append))
    assert result is None and calls==[MODELS[0]] and events[0]["outcome"]=="validation_failed"

def test_exhaustion_and_recovery():
    clock=[0];calls=[];events=[];router=GeminiFallback(clock=lambda:clock[0])
    async def complete(model):
        calls.append(model)
        if clock[0]==0:raise error(429)
        return "ok"
    async def run():
        assert await router.route(complete,lambda x:x,events.append) is None
        assert calls==list(MODELS)
        assert await router.route(complete,lambda x:x,events.append) is None
        clock[0]=61
        assert await router.route(complete,lambda x:x,events.append)==("ok","gemini",MODELS[0])
    asyncio.run(run())

def test_opt_in_same_provider_stage_identity_only():
    a=("gemini",MODELS[0]);b=("gemini",MODELS[1])
    assert stage_identity(None,a)==a
    assert stage_identity(a,b) is None
    assert stage_identity(a,b,True)==b
    assert stage_identity(a,("groq","other"),True) is None


def test_catalog_rechecks_historical_404_model():
    assert MODELS[:4]==("gemini-3.5-flash-lite","gemini-3.1-flash-lite","gemini-3.6-flash","gemini-3.8-flash")
    assert "gemini-2.5-flash" not in eligible_models({"status":"discovery_failed"})
    assert "gemini-2.5-flash" in eligible_models({"status":"listed","models":[{"id":"gemini-2.5-flash"},{"id":"gemini-unapproved"}]})
    assert "gemini-unapproved" not in eligible_models({"status":"listed","models":[{"id":"gemini-unapproved"}]})

def test_second_lite_quota_uses_flash():
    calls=[];events=[]
    async def complete(model):
        calls.append(model)
        if model in MODELS[:2]:raise error(429)
        return "ok"
    result=asyncio.run(GeminiFallback().route(complete,lambda x:x,events.append))
    assert result==("ok","gemini","gemini-3.6-flash") and calls==list(MODELS[:3])
