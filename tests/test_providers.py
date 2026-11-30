import asyncio
import httpx
import pytest
from app import providers

@pytest.fixture(autouse=True)
def isolate_routing_state(monkeypatch):
    monkeypatch.setattr(providers,"_cooldowns",{})
    monkeypatch.setattr(providers,"_last_good",{})
    monkeypatch.setattr(providers,"_catalog_cache",{})

def test_router_recovers_from_invalid_content_and_http_error(monkeypatch):
    async def options(client):
        return [("openrouter","bad","dummy"),("gemini","invalid","dummy"),("openrouter","good","dummy")]
    async def complete(client,provider,model,key,prompt,budget):
        if model=="bad":
            req=httpx.Request("POST","https://example.invalid")
            raise httpx.HTTPStatusError("quota",request=req,response=httpx.Response(402,request=req))
        if model=="invalid": return ""
        return "correct"
    def validate(raw):
        if raw!="correct": raise ValueError("invalid response")
        return raw
    monkeypatch.setattr(providers,"candidates",options)
    monkeypatch.setattr(providers,"complete",complete)
    assert asyncio.run(providers.route("question",validate))==("correct","openrouter","good")

def test_router_returns_none_if_no_usable_provider(monkeypatch):
    async def options(client): return []
    monkeypatch.setattr(providers,"candidates",options)
    assert asyncio.run(providers.route("question",lambda s:s)) is None


def test_text_prefers_openrouter_and_review_preserves_gemini(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY","router-test")
    monkeypatch.setenv("GEMINI_API_KEY","gemini-test")
    monkeypatch.setattr(providers,"_cooldowns",{})
    calls=[]
    async def options(client):
        return [("gemini","g","gemini-test"),("openrouter","r","router-test")]
    async def complete(client,provider,model,key,prompt,budget):
        calls.append(provider)
        return "ok"
    monkeypatch.setattr(providers,"candidates",options)
    monkeypatch.setattr(providers,"complete",complete)
    assert asyncio.run(providers.route("q",lambda x:x,role="coach"))==("ok","openrouter","r")
    assert calls==["openrouter"]
    calls.clear()
    assert asyncio.run(providers.route("q",lambda x:x,role="review",exclude_model="r")) is None
    assert not calls

def test_model_cooldown_and_text_fallback(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY","router-test")
    monkeypatch.setenv("DECLIC_GEMINI_TEXT_FALLBACK","1")
    monkeypatch.setattr(providers,"_cooldowns",{})
    calls=[]
    async def options(client):return [("openrouter","r","router-test"),("gemini","g","gemini-test")]
    async def complete(client,provider,model,key,prompt,budget):
        calls.append(provider)
        if provider=="openrouter":
            req=httpx.Request("POST","https://example.invalid")
            raise httpx.HTTPStatusError("rate limit",request=req,response=httpx.Response(429,headers={"Retry-After":"120"},request=req))
        return "ok"
    monkeypatch.setattr(providers,"candidates",options)
    monkeypatch.setattr(providers,"complete",complete)
    assert asyncio.run(providers.route("q",lambda x:x))==("ok","gemini","g")
    assert asyncio.run(providers.route("q",lambda x:x))==("ok","gemini","g")
    assert calls==["openrouter","gemini","gemini"]
    monkeypatch.setenv("DECLIC_GEMINI_TEXT_FALLBACK","0")
    assert asyncio.run(providers.route("q",lambda x:x)) is None


def test_bazaarlink_free_only_request(monkeypatch):
    calls=[]
    class Client:
        async def post(self,url,headers,json):
            calls.append((url,headers,json))
            return httpx.Response(200,json={"choices":[{"message":{"content":"ok"}}]},request=httpx.Request("POST",url))
    result=asyncio.run(providers.complete(Client(),"bazaarlink","qwen/qwen3.7-flash","test-key","test",500))
    assert result=="ok"
    assert calls[0][0]=="https://api.bazaarlink.ai/v1/chat/completions"
    assert calls[0][1]["X-Free-Fallback"]=="false"
    assert calls[0][1]["Authorization"]=="Bearer test-key"

def test_three_provider_roles_and_shared_bazaar_quota(monkeypatch):
    monkeypatch.setenv("BAZAARLINK_API_KEY","bazaar-test")
    monkeypatch.setenv("OPENROUTER_API_KEY","router-test")
    monkeypatch.setattr(providers,"_cooldowns",{})
    calls=[]
    async def options(client):
        return [("bazaarlink","qwen","b"),("bazaarlink","deepseek","b"),("openrouter","gemma","r"),("gemini","g","g")]
    async def complete(client,provider,model,key,prompt,budget):
        calls.append((provider,model))
        return "ok"
    monkeypatch.setattr(providers,"candidates",options)
    monkeypatch.setattr(providers,"complete",complete)
    assert asyncio.run(providers.route("q",lambda x:x,role="lesson"))==("ok","bazaarlink","qwen")
    assert asyncio.run(providers.route("q",lambda x:x,role="coach"))==("ok","openrouter","gemma")
    assert asyncio.run(providers.route("q",lambda x:x,role="review",exclude_model="qwen"))==("ok","bazaarlink","deepseek")
    providers._limit("bazaarlink","qwen",httpx.Response(429,headers={"Retry-After":"60"}))
    assert not providers._ready("bazaarlink","deepseek")
    assert asyncio.run(providers.route("q",lambda x:x,role="lesson"))==("ok","openrouter","gemma")
    assert all(p!="gemini" for p,m in calls)


def test_quiz_prefers_validated_model_and_respects_cooldown(monkeypatch):
    monkeypatch.setenv("DECLIC_GEMINI_TEXT_FALLBACK","1")
    monkeypatch.setattr(providers,"_cooldowns",{})
    monkeypatch.setattr(providers,"_last_good",{})
    calls=[]
    async def options(client):
        return [("openrouter","r","dummy"),("bazaarlink","b","dummy"),("gemini","gemini-lite","dummy")]
    async def complete(client,provider,model,key,prompt,budget):
        calls.append(model)
        if model=="b":raise ValueError("Malformed")
        return "ok"
    monkeypatch.setattr(providers,"candidates",options)
    monkeypatch.setattr(providers,"complete",complete)
    assert asyncio.run(providers.route("q",lambda x:x,role="quiz"))==("ok","gemini","gemini-lite")
    assert calls==["b","gemini-lite"]
    calls.clear()
    assert asyncio.run(providers.route("q",lambda x:x,role="quiz"))[1]=="gemini"
    assert calls==["gemini-lite"]
    providers._limit("gemini","gemini-lite",httpx.Response(429))
    calls.clear()
    assert asyncio.run(providers.route("q",lambda x:x,role="quiz"))[1]=="openrouter"
    assert calls==["b","r"]

def test_hosted_candidates_and_privacy(monkeypatch):
    for name in ("GROQ_API_KEY","CLOUDFLARE_API_TOKEN","CLOUDFLARE_ACCOUNT_ID","NVIDIA_API_KEY","DECLIC_OLLAMA_MODEL","DECLIC_LOCAL_ONLY"):
        monkeypatch.delenv(name,raising=False)
    monkeypatch.setenv("GROQ_API_KEY","test")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN","test")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID","a"*32)
    monkeypatch.setenv("NVIDIA_API_KEY","test")
    monkeypatch.setenv("DECLIC_OLLAMA_MODEL","local-test")
    assert set(providers.hosted_config())=={"groq","cloudflare","nvidia"}
    assert providers.configured_modes()["cloud"]
    with providers.use_mode("cloud",False):
        assert asyncio.run(providers.candidates(None))==[]
    with providers.use_mode("local",False):
        assert asyncio.run(providers.candidates(None))==[("ollama","local-test","")]
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID","invalid")
    assert "cloudflare" not in providers.hosted_config()

def test_new_chat_endpoints_and_payload(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID","a"*32)
    calls=[]
    class Client:
        async def post(self,url,headers,json):
            calls.append((url,headers,json))
            return httpx.Response(200,json={"choices":[{"message":{"content":"OK"}}]},request=httpx.Request("POST",url))
    for p,m in [("groq","openai/gpt-oss-120b"),("cloudflare","@cf/openai/gpt-oss-20b"),("nvidia","openai/gpt-oss-20b")]:
        assert asyncio.run(providers.complete(Client(),p,m,"test-key","hello",128))=="OK"
    assert calls[0][0]=="https://api.groq.com/openai/v1/chat/completions"
    assert calls[0][2]["max_completion_tokens"]==128
    assert calls[1][0]=="https://api.cloudflare.com/client/v4/accounts/"+"a"*32+"/ai/v1/chat/completions"
    assert calls[2][0]=="https://integrate.api.nvidia.com/v1/chat/completions"
    assert all(h["Authorization"]=="Bearer test-key" for _,h,_ in calls)

def test_hosted_rotation_avoids_local_inference_in_cloud_mode(monkeypatch):
    monkeypatch.setenv("DECLIC_OLLAMA_MODEL","slow")
    monkeypatch.setattr(providers,"_cooldowns",{})
    calls=[]
    async def options(client):
        return [("groq","g1","g"),("groq","g2","g"),("cloudflare","c","c"),("nvidia","n","n")]
    async def complete(client,p,m,key,prompt,budget):
        calls.append(p)
        if p!="nvidia":
            req=httpx.Request("POST","https://example.invalid")
            raise httpx.HTTPStatusError("rate limit",request=req,response=httpx.Response(429,request=req))
        return "ok"
    monkeypatch.setattr(providers,"candidates",options)
    monkeypatch.setattr(providers,"complete",complete)
    with providers.use_mode("cloud",True):
        assert asyncio.run(providers.route("q",lambda x:x,role="experiment",max_candidates=4))==("ok","nvidia","n")
    assert calls==["groq","cloudflare","nvidia"]

def test_shared_router_quota_respects_long_reset(monkeypatch):
    import time
    monkeypatch.setattr(providers,"_cooldowns",{})
    providers._limit("openrouter","one",httpx.Response(429,headers={"x-ratelimit-limit":"50","x-ratelimit-remaining":"0","x-ratelimit-reset":str(int((time.time()+3600)*1000))}))
    assert not providers._ready("openrouter","two")
    assert providers._cooldowns[("openrouter","*")]-time.monotonic()>3500


def test_groq_compaction_preserves_question_primary_page_and_sources():
    import json
    original={"question":"Explain page 24; load = 12 kN","language":"English","history":[{"role":"tutor","text":"x"*1400}]*8,
              "excerpts":[{"page":23+i,"title":"MIT","excerpt":"beam reaction formula P / 2. "*180,"visual_description":"geometry "*200,
                          "local_visual_evidence":{"native_lines":[{"a":[0,0],"b":[500,200]}]*24,"coordinates":"PDF points","native_words":83}} for i in range(8)]}
    prompt="Create a lesson.\n"+json.dumps(original)
    packed,budget=providers.groq_request(prompt,6500)
    data=json.loads(packed.split("\n",1)[1])
    assert budget==3200 and len(packed)<len(prompt)
    assert data["question"]==original["question"] and data["excerpts"][0]["page"]==23
    assert data["excerpts"][0]["excerpt"].startswith("beam reaction formula P / 2.")
    assert [x["page"] for x in data["excerpts"]]==[x["page"] for x in original["excerpts"]]
    assert len(original["history"])==8
    assert providers.groq_request("short question",128)==("short question",128)

def test_groq_413_retries_reduced_request_not_response_validation(monkeypatch):
    import json
    monkeypatch.setattr(providers,"_cooldowns",{})
    calls=[]
    async def options(client):return [("groq","g","key")]
    async def complete(client,p,m,key,prompt,budget):
        calls.append((prompt,budget))
        if len(calls)==1:
            req=httpx.Request("POST","https://example.invalid")
            raise httpx.HTTPStatusError("too large",request=req,response=httpx.Response(413,request=req))
        return "usable answer"
    monkeypatch.setattr(providers,"candidates",options)
    monkeypatch.setattr(providers,"complete",complete)
    prompt="Create a lesson.\n"+json.dumps({"question":"page 24","excerpts":[{"page":23,"excerpt":"example "*2000}]})
    assert asyncio.run(providers.route(prompt,lambda x:x,6500))==("usable answer","groq","g")
    assert len(calls)==2 and calls[1][1]<calls[0][1]
    assert json.loads(calls[1][0].split("\n",1)[1])["question"]=="page 24"


@pytest.mark.parametrize("role",["lesson","experiment","narration","coach"])
def test_transient_provider_failure_and_role_reuse(monkeypatch,role):
    calls=[]
    async def options(client):
        return [("groq","slow","dummy"),("nvidia","healthy","dummy")]
    async def complete(client,provider,model,key,prompt,budget):
        calls.append(model)
        if model=="slow":raise httpx.ReadTimeout("temporary timeout")
        return "actual usable response"
    monkeypatch.setattr(providers,"candidates",options)
    monkeypatch.setattr(providers,"complete",complete)
    with providers.use_mode("cloud",True):
        assert asyncio.run(providers.route("first",lambda x:x,role=role))[1]=="nvidia"
        assert not providers._ready("groq","slow")
        # Even after temporary backoff expires, prefer the successful eligible model.
        providers._cooldowns.clear()
        assert asyncio.run(providers.route("second",lambda x:x,role=role))[1]=="nvidia"
    assert calls==["slow","healthy","healthy"]
    with providers.use_mode("local",False):
        assert asyncio.run(providers.route("private",lambda x:x,role=role)) is None

def test_catalog_reuses_names_and_falls_back_without_discovery(monkeypatch):
    calls=[]
    async def load():
        calls.append(1)
        return ["model-a","model-a","model-b"]
    assert asyncio.run(providers._catalog("example","identity",load))==["model-a","model-b"]
    assert asyncio.run(providers._catalog("example","identity",load))==["model-a","model-b"]
    assert len(calls)==1
    async def unavailable():raise httpx.ReadTimeout("temporary")
    assert asyncio.run(providers._catalog("example","other",unavailable,["configured"]))==["configured"]
    assert ("example","identity") not in providers._catalog_cache
