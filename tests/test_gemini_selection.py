"""Credential-safe discovery and strict request-local manual Gemini selection."""
import asyncio
import httpx
import pytest
from fastapi.testclient import TestClient
from app import providers, main, whiteboard, studio_context

@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.delenv("DECLIC_LOCAL_ONLY",raising=False)
    monkeypatch.setenv("GEMINI_API_KEY","test-secret")
    monkeypatch.setattr(providers,"_verified_gemini_catalog",{})
    monkeypatch.setattr(providers,"_cooldowns",{})

def test_paginated_discovery_and_failure_do_not_invent_aliases(monkeypatch):
    calls=[]
    real=httpx.AsyncClient
    def handler(request):
        assert request.headers["x-goog-api-key"]=="test-secret"
        assert request.url.host=="generativelanguage.googleapis.com"
        calls.append(request.url.params.get("pageToken"))
        if len(calls)==1:
            return httpx.Response(200,json={"models":[{"name":"models/gemini-future-1","supportedGenerationMethods":["generateContent"]},{"name":"models/gemini-embedding-only","supportedGenerationMethods":["embedContent"]}],"nextPageToken":"next"})
        if len(calls)==2:return httpx.Response(200,json={"models":[{"name":"models/gemini-other","displayName":"Other","supportedGenerationMethods":["generateContent"]}]})
        return httpx.Response(429)
    monkeypatch.setattr(providers.httpx,"AsyncClient",lambda **kw:real(transport=httpx.MockTransport(handler),**kw))
    result=asyncio.run(providers.list_gemini_models(refresh=True))
    assert result["status"]=="listed" and not result["generation_verified"]
    assert [m["id"] for m in result["models"]]==["gemini-future-1","gemini-other"]
    assert "test-secret" not in str(result)
    assert calls==[None,"next"]
    assert asyncio.run(providers.list_gemini_models())==result
    failed=asyncio.run(providers.list_gemini_models(refresh=True))
    assert failed["status"]=="discovery_failed" and failed["models"]==[] and failed["http_status"]==429

@pytest.mark.parametrize("fail",[False,True])
def test_manual_route_never_calls_other_candidates(monkeypatch,fail):
    seen=[]
    async def candidates(client):raise AssertionError("manual route must not discover alternatives")
    async def complete(client,provider,model,key,prompt,budget):
        seen.append((provider,model))
        if fail:
            request=httpx.Request("POST","https://example.invalid")
            raise httpx.HTTPStatusError("limited",request=request,response=httpx.Response(429,request=request))
        return "valid"
    monkeypatch.setattr(providers,"candidates",candidates)
    monkeypatch.setattr(providers,"complete",complete)
    async def run():
        with providers.use_mode("hybrid",True,"gemini-new-test") as effective:
            assert effective=="cloud"
            return await providers.route("question",str)
    result=asyncio.run(run())
    assert seen==[("gemini","gemini-new-test")]
    assert result==(None if fail else ("valid","gemini","gemini-new-test"))
    assert providers.pinned_gemini_model() is None

def test_pin_cannot_override_privacy(monkeypatch):
    for mode,consent in [("local",True),("cloud",False),("ollama_cloud",True)]:
        with pytest.raises(ValueError):
            with providers.use_mode(mode,consent,"gemini-new-test"):pass
    monkeypatch.setenv("DECLIC_LOCAL_ONLY","1")
    assert asyncio.run(providers.list_gemini_models())["status"]=="local_only"

def test_api_authenticated_selection_and_no_offline_substitution(tmp_path,monkeypatch):
    monkeypatch.setenv("DECLIC_DB_PATH",str(tmp_path/"db.sqlite3"))
    calls=[]
    async def list_models(refresh=False):
        return {"status":"listed","models":[{"id":"gemini-new-test","display_name":"Test"}],"generation_verified":False}
    async def generate(*args,**kwargs):
        calls.append(providers.pinned_gemini_model())
        return None
    monkeypatch.setattr(main,"list_gemini_models",list_models)
    monkeypatch.setattr(whiteboard,"generate",generate)
    with TestClient(main.app) as client:
        assert client.get("/api/providers/gemini/models").status_code==401
        token=client.post("/api/auth/demo").json()["token"]
        auth={"Authorization":"Bearer "+token}
        assert client.get("/api/providers/gemini/models",headers=auth).json()["models"][0]["id"]=="gemini-new-test"
        base={"question":"Explain this mechanism","lang":"en","generative":True,"ai_mode":"cloud","consent_external":True}
        assert client.post("/api/studio",headers=auth,json={**base,"gemini_model":"gemini-unknown"}).status_code==422
        assert client.post("/api/studio",headers=auth,json={**base,"gemini_model":"gemini-new-test","consent_external":False}).status_code==403
        r=client.post("/api/studio",headers=auth,json={**base,"gemini_model":"gemini-new-test"})
        assert r.status_code==503
        assert calls==["gemini-new-test"]

def test_pinned_image_analysis_skips_groq_and_other_gemini_models(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY","groq-test")
    real=httpx.AsyncClient
    seen=[]
    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(200,json={"candidates":[{"content":{"parts":[{"text":"observed figure"}]}}]})
    monkeypatch.setattr(studio_context.httpx,"AsyncClient",lambda **kw:real(transport=httpx.MockTransport(handler),**kw))
    async def run():
        with providers.use_mode("cloud",True,"gemini-new-test"):
            return await studio_context.analyze_page_image(b"test","question")
    result=asyncio.run(run())
    assert result["model"]=="gemini-new-test"
    assert seen==["https://generativelanguage.googleapis.com/v1beta/models/gemini-new-test:generateContent"]
