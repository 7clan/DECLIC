"""Discover available models and route bounded requests without logging credentials."""
import os
import json
import asyncio
import logging
import time
import math
import re
import hashlib
import httpx
from contextvars import ContextVar
from contextlib import contextmanager

log=logging.getLogger(__name__)

# In-memory process-wide rate-limit state; never store or log secret values.
_cooldowns={}
# Last validated model by task role, not by user or prompt. Never retain credentials here.
_last_good={}
# Model catalogs contain names and expiry only, never credentials or prompts.
_catalog_cache={}

def _ready(provider,model):
    now=time.monotonic()
    return max(_cooldowns.get((provider,"*"),0),_cooldowns.get((provider,model),0))<=now

def _cooldown(provider,model,seconds):
    key=(provider,model)
    _cooldowns[key]=max(_cooldowns.get(key,0),time.monotonic()+seconds)

def _transient_failure(provider,model,error):
    if isinstance(error,(httpx.TimeoutException,httpx.NetworkError,asyncio.TimeoutError)):
        _cooldown(provider,model,25)
    elif isinstance(error,httpx.HTTPStatusError) and 500<=error.response.status_code<600:
        _cooldown(provider,model,20)

async def _catalog(provider,identity,loader,fallback=()):
    """Cache model discovery, not user responses. A failed discovery must not disable configured aliases."""
    key=(provider,identity)
    now=time.monotonic()
    entry=_catalog_cache.get(key)
    if entry and entry[0]>now:return list(entry[1])
    try:
        names=list(dict.fromkeys(await loader()))
        ttl=300 if names else 25
    except (httpx.HTTPError,KeyError,ValueError,TypeError,AttributeError) as error:
        log.warning("%s discovery unavailable: %s",provider,type(error).__name__)
        names=list(entry[1]) if entry else list(fallback)
        ttl=25
    if not names:names=list(fallback)
    # Keep one identity per provider even if configuration changes.
    for old in list(_catalog_cache):
        if old[0]==provider and old!=key:_catalog_cache.pop(old,None)
    _catalog_cache[key]=(time.monotonic()+ttl,tuple(names))
    return names

def _limit(provider,model,response):
    status=response.status_code
    if status not in (401,402,403,429):return
    try:delay=float(response.headers.get("Retry-After","60"))
    except ValueError:delay=60
    if not math.isfinite(delay):delay=60
    scope="*" if status in (401,403) or (provider=="bazaarlink" and status==429) else model
    if status==429 and provider=="openrouter":
        try:
            d=response.json();e=d.get("error",{});message=str(e.get("message","")).lower()
            if any(w in message for w in ("free-models-per-day","daily free","free models per day","daily limit","daily quota","per-day")):
                scope="*"
        except (ValueError,AttributeError,TypeError):pass
        if response.headers.get("x-ratelimit-remaining")=="0" and response.headers.get("x-ratelimit-limit") in ("50","1000"):
            scope="*"
        if scope=="*":
            try:
                reset=float(response.headers.get("x-ratelimit-reset","0"))
                if reset>1e12:reset/=1000
                if math.isfinite(reset):delay=max(delay,reset-time.time())
            except ValueError:pass
    # A 402 can reflect the requested token budget for an individual model.
    # Do not disable every model for that response.
    seconds=300 if status in (401,403) else max(15,min(86400,delay))
    _cooldown(provider,scope,seconds)

def local_model():
    name=os.getenv("DECLIC_OLLAMA_MODEL","").strip()
    # Do not treat Ollama cloud models as offline inference.
    if not name or "cloud" in name.casefold() or "/" in name and name.startswith(("http:","https:")):return ""
    return name

def cloud_model():
    """Opt-in signed-in Ollama daemon cloud model, never treated as local."""
    name=os.getenv("DECLIC_OLLAMA_CLOUD_MODEL","").strip()
    return name if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,160}:cloud",name) else ""

_request_mode=ContextVar("declic_ai_mode",default="hybrid")
_request_gemini_model=ContextVar("declic_pinned_gemini_model",default=None)
_GEMINI_ID=re.compile(r"gemini-[A-Za-z0-9][A-Za-z0-9._-]{0,139}\Z")
_verified_gemini_catalog={}

def pinned_gemini_model():
    return _request_gemini_model.get()

def valid_gemini_id(name):
    return isinstance(name,str) and bool(_GEMINI_ID.fullmatch(name))

async def list_gemini_models(refresh=False):
    """Authenticated, paginated discovery; never invent aliases or expose keys.
    Listing is not proof of generation quota, text/JSON/vision compatibility.
    """
    if os.getenv("DECLIC_LOCAL_ONLY")=="1":
        return {"status":"local_only","models":[],"generation_verified":False}
    key=os.getenv("GEMINI_API_KEY") or os.getenv("GEMEINI")
    if not key:return {"status":"not_configured","models":[],"generation_verified":False}
    identity=hashlib.sha256(key.encode()).hexdigest()
    cached=_verified_gemini_catalog.get(identity)
    if not refresh and cached and cached[0]>time.monotonic():
        return {"status":"listed","models":[dict(x) for x in cached[1]],"generation_verified":False}
    models={};token=None;seen=set()
    try:
        async with httpx.AsyncClient(timeout=5,trust_env=False) as client:
            for _ in range(5):
                params={"pageSize":100}
                if token:params["pageToken"]=token
                r=await client.get("https://generativelanguage.googleapis.com/v1beta/models",headers={"x-goog-api-key":key},params=params)
                r.raise_for_status()
                page=r.json()
                for entry in page.get("models",[]):
                    name=entry["name"].removeprefix("models/")
                    if valid_gemini_id(name) and "generateContent" in entry.get("supportedGenerationMethods",[]):
                        models[name]={"id":name,"display_name":str(entry.get("displayName") or name)[:150]}
                token=page.get("nextPageToken")
                if not token:break
                if token in seen:raise ValueError("Repeated page token")
                seen.add(token)
        if token:raise ValueError("Incomplete model listing")
    except (httpx.HTTPError,ValueError,TypeError,KeyError,AttributeError) as exc:
        _verified_gemini_catalog.pop(identity,None)
        return {"status":"discovery_failed","models":[],"generation_verified":False,
                "http_status":exc.response.status_code if isinstance(exc,httpx.HTTPStatusError) else None}
    rows=sorted(models.values(),key=lambda m:m["id"])
    _verified_gemini_catalog.clear()
    _verified_gemini_catalog[identity]=(time.monotonic()+60,tuple(dict(m) for m in rows))
    return {"status":"listed","models":rows,"generation_verified":False}


def mode():
    return "local" if os.getenv("DECLIC_LOCAL_ONLY")=="1" else _request_mode.get()

@contextmanager
def use_mode(value,consent=False,gemini_model=None):
    if value not in ("hybrid","local","cloud","ollama_cloud"):raise ValueError("Unknown AI mode")
    effective="local" if os.getenv("DECLIC_LOCAL_ONLY")=="1" or value=="local" else value if consent else "local" if value=="hybrid" and local_model() else "disabled"
    if gemini_model is not None:
        if not valid_gemini_id(gemini_model) or effective not in ("cloud","hybrid"):
            raise ValueError("Pinned Gemini model requires valid ID and external cloud consent")
        effective="cloud"
    token=_request_mode.set(effective)
    pin_token=_request_gemini_model.set(gemini_model if gemini_model is not None else pinned_gemini_model())
    try:yield effective
    finally:
        _request_gemini_model.reset(pin_token)
        _request_mode.reset(token)

def local_only():
    return mode()=="local"

# Explicit hosted inference options; all keys remain server-side.
HOSTED_DEFAULTS={
    "groq":("GROQ_API_KEY","DECLIC_GROQ_MODELS",("openai/gpt-oss-120b","openai/gpt-oss-20b","qwen/qwen3.8-27b")),
    "cloudflare":("CLOUDFLARE_API_TOKEN","DECLIC_CLOUDFLARE_MODELS",("@cf/openai/gpt-oss-120b","@cf/openai/gpt-oss-20b")),
    "nvidia":("NVIDIA_API_KEY","DECLIC_NVIDIA_MODELS",("openai/gpt-oss-20b","nvidia/nemotron-3-super-120b-a12b")),
}
def hosted_config():
    result={}
    for provider,(key_name,models_name,defaults) in HOSTED_DEFAULTS.items():
        key=os.getenv(key_name,"").strip()
        if not key:continue
        if provider=="cloudflare" and not re.fullmatch(r"[0-9a-fA-F]{32}",os.getenv("CLOUDFLARE_ACCOUNT_ID","").strip()):continue
        explicit=[m.strip() for m in os.getenv(models_name,"").split(",") if m.strip()]
        models=tuple(dict.fromkeys(m for m in (explicit or defaults) if re.fullmatch(r"[A-Za-z0-9@._:/-]{1,180}",m)))
        if models:result[provider]=(key,models)
    return result

def configured_modes():
    cloud=bool(cloud_model()) or bool(hosted_config()) or any(os.getenv(k) for k in ("GEMINI_API_KEY","GEMEINI","OPENROUTER_API_KEY","OPENROUTER","BAZAARLINK_API_KEY","SOME"))
    local=bool(local_model())
    if os.getenv("DECLIC_LOCAL_ONLY")=="1":return {"local":local,"cloud":False,"hybrid":False,**({"ollama_cloud":False} if cloud_model() else {})}
    return {"local":local,"cloud":cloud,"hybrid":cloud and local,**({"ollama_cloud":True} if cloud_model() else {})}


def local_timeout():
    try:return max(30,min(300,int(os.getenv("DECLIC_OLLAMA_TIMEOUT","180"))))
    except ValueError:return 180

async def candidates(client):
    result=[]
    local=local_model()
    if mode()=='disabled':return result
    if mode()=="ollama_cloud":
        return [("ollama_cloud",cloud_model(),"")] if cloud_model() else []
    if local and mode()!='cloud':result.append(('ollama',local,''))
    if local_only():return result
    if cloud_model():result.append(("ollama_cloud",cloud_model(),""))
    for provider,(key,models) in hosted_config().items():
        result.extend((provider,m,key) for m in models)
    key=os.getenv("GEMINI_API_KEY") or os.getenv("GEMEINI")
    if key:
        async def load_gemini():
            r=await client.get("https://generativelanguage.googleapis.com/v1beta/models",headers={"x-goog-api-key":key},params={"pageSize":100})
            r.raise_for_status()
            names=[m["name"].removeprefix("models/") for m in r.json().get("models",[]) if "generateContent" in m.get("supportedGenerationMethods",[]) and "flash" in m["name"] and not any(x in m["name"] for x in ("image","audio","tts","live","thinking"))]
            names.sort(key=lambda n:(("latest" in n),("2.5" not in n),("lite" not in n),("preview" not in n)),reverse=True)
            return names
        aliases=tuple(dict.fromkeys(m for m in (os.getenv("GEMINI_MODEL","gemini-flash-latest"),"gemini-flash-lite-latest") if re.fullmatch(r"[a-zA-Z0-9._-]{1,100}",m)))
        names=await _catalog("gemini",hashlib.sha256(key.encode()).hexdigest(),load_gemini,aliases)
        result.extend(("gemini",n,key) for n in names)
    key=os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENROUTER")
    if key:
        explicit=[x.strip() for x in os.getenv("OPENROUTER_BOARD_MODELS","").split(",") if x.strip()]
        async def load_router():
            r=await client.get("https://openrouter.ai/api/v1/models")
            r.raise_for_status()
            free=[m["id"] for m in r.json().get("data",[]) if m["id"].endswith(":free") and "text" in m.get("architecture",{}).get("output_modalities",["text"])]
            # Prefer instruct-oriented models, then other currently listed free models.
            def rank(n):
                return (any(s in n.lower() for s in ("gemma","mistral","qwen","llama")),not any(s in n.lower() for s in ("thinking","reason","r1")), "instruct" in n.lower())
            free.sort(key=rank,reverse=True)
            return free
        free=await _catalog("openrouter","public",load_router,("openrouter/free",))
        for n in dict.fromkeys([m for m in explicit if m.endswith(":free") or m=="openrouter/free"]+free+["openrouter/free"]):
            result.append(("openrouter",n,key))
    key=os.getenv("BAZAARLINK_API_KEY") or os.getenv("SOME")
    if key:
        # Current documented free models, with the provider's guaranteed free router as fallback.
        for model in ("qwen/qwen3.7-flash:free","deepseek/deepseek-v4-flash-0731free:free","nvidia/nemotron-3.5-lightning-free:free","recursive/flint-v1.0:free","reflection/beam-free:free","stealth/glyph-cluster:free","auto:free"):
            result.append(("bazaarlink",model,key))
    return result

async def complete(client,provider,model,key,prompt,budget=3000):
    if provider in HOSTED_DEFAULTS:
        endpoints={"groq":"https://api.groq.com/openai/v1/chat/completions",
                   "nvidia":"https://integrate.api.nvidia.com/v1/chat/completions"}
        if provider=="cloudflare":
            account=os.getenv("CLOUDFLARE_ACCOUNT_ID","").strip()
            if not re.fullmatch(r"[0-9a-fA-F]{32}",account):raise ValueError("Cloudflare account ID missing")
            url="https://api.cloudflare.com/client/v4/accounts/"+account+"/ai/v1/chat/completions"
        else:url=endpoints[provider]
        payload={"model":model,"messages":[{"role":"user","content":prompt}],"temperature":0.4,"stream":False}
        if provider=="groq":
            payload["max_completion_tokens"]=budget
            if model.startswith("openai/gpt-oss-"):payload["reasoning_effort"]="low"
        else:payload["max_tokens"]=budget
        r=await client.post(url,headers={"Authorization":"Bearer "+key},json=payload)
        r.raise_for_status()
        d=r.json()
        if d.get("success") is False:raise ValueError("Provider returned an error")
        choices=d.get("choices") or d.get("result",{}).get("choices",[])
        value=choices[0]["message"].get("content")
        if not isinstance(value,str) or not value.strip():raise ValueError("Provider returned no text")
        return value
    if provider=="ollama":
        # Fixed loopback endpoint; clients cannot supply server URLs or models.
        r=await client.post("http://127.0.0.1:11434/api/chat",timeout=local_timeout(),json={"model":model,"messages":[{"role":"user","content":prompt}],"stream":False,"format":"json","options":{"num_predict":budget,"num_ctx":4096,"temperature":0.3}})
        r.raise_for_status()
        return r.json()["message"]["content"]
    if provider=="ollama_cloud":
        # The signed-in desktop daemon authenticates remote inference. No API key,
        # schema format or local context settings are forwarded from DÉCLIC.
        r=await client.post("http://127.0.0.1:11434/api/chat",timeout=local_timeout(),json={"model":model,"messages":[{"role":"user","content":prompt}],"stream":False})
        r.raise_for_status()
        return r.json()["message"]["content"]
    if provider=="gemini":
        parts=[{"text":str(prompt)}]
        # Only the opt-in structural generator attaches user-consented owned pages.
        for image in getattr(prompt,"declic_images",())[:3]:
            parts.append({"text":"Original PDF page "+str(image["page"])})
            parts.append({"inline_data":{"mime_type":"image/png","data":image["data"]}})
        r=await client.post("https://generativelanguage.googleapis.com/v1beta/models/"+model+":generateContent",headers={"x-goog-api-key":key},json={"contents":[{"parts":parts}],"generationConfig":{"temperature":0.4,"maxOutputTokens":max(6000,budget),"responseMimeType":"application/json"}})
        r.raise_for_status()
        d=r.json()
        log.info("Gemini model %s finish=%s",model,[c.get("finishReason") for c in d.get("candidates",[])])
        text=" ".join(p.get("text","") for c in d.get("candidates",[]) for p in c.get("content",{}).get("parts",[]) if not p.get("thought"))
        return text
    if provider=="bazaarlink":
        r=await client.post("https://api.bazaarlink.ai/v1/chat/completions",
            headers={"Authorization":"Bearer "+key,"X-Free-Fallback":"false"},
            json={"model":model,"messages":[{"role":"user","content":prompt}],"temperature":0.4,"max_tokens":budget})
        r.raise_for_status()
        d=r.json()
        return d["choices"][0]["message"].get("content") or ""
    if provider!="openrouter":raise ValueError("Unknown provider")
    r=await client.post("https://openrouter.ai/api/v1/chat/completions",headers={"Authorization":"Bearer "+key,"X-Title":"Declic whiteboard"},json={"model":model,"messages":[{"role":"user","content":prompt}],"temperature":0.4,"max_tokens":budget,"provider":{"max_price":{"prompt":0,"completion":0}}})
    r.raise_for_status()
    d=r.json(); c=d["choices"][0]
    log.info("Model %s finish=%s content_length=%s",d.get("model",model),c.get("finish_reason"),len(c["message"].get("content") or ""))
    return c["message"].get("content") or ""

def groq_request(prompt,budget,smaller=False):
    """Conserve the documented 8k TPM free-tier allowance; never cut the question.
    Compact only optional retrieved context in structured prompts. The original
    sources remain available to other providers and in the document library.
    Estimates are conservative, not the provider's actual tokenizer.
    """
    try:allowance=max(3000,int(os.getenv("DECLIC_GROQ_REQUEST_TOKENS","7400")))
    except ValueError:allowance=7400
    total=min(allowance,4800) if smaller else allowance
    output=min(budget,1800 if smaller else max(1200,min(5000,int(total*.44/100)*100)))
    target=max(1800,(total-output)*3)
    if len(prompt.encode("utf-8"))<=target:return prompt,output
    # Most course prompts end with a JSON object or consist entirely of JSON.
    # Keep the system instructions, question, language and experiment snapshot.
    prefixes=[0]+[m.end() for m in re.finditer(r"\n(?=\{)",prompt)]
    for start in prefixes:
        try:data,end=json.JSONDecoder().raw_decode(prompt[start:])
        except (ValueError,RecursionError):continue
        if not isinstance(data,dict) or not any(k in data for k in ("excerpts","retrieved_excerpts","history","catalog")):continue
        prefix=prompt[:start];suffix=prompt[start+end:]
        def pack():return prefix+json.dumps(data,ensure_ascii=False,separators=(",",":"))+suffix
        if isinstance(data.get("history"),list):
            data["history"]=data["history"][-2:]
            for turn in data["history"]:
                if isinstance(turn,dict) and isinstance(turn.get("text"),str):turn["text"]=turn["text"][:650]
        if isinstance(data.get("lesson"),str):data["lesson"]=data["lesson"][:1400]
        for key in ("excerpts","retrieved_excerpts","initial","catalog"):
            rows=data.get(key)
            if not isinstance(rows,list):continue
            for i,row in enumerate(rows):
                if not isinstance(row,dict):continue
                if isinstance(row.get("local_visual_evidence"),dict):
                    e=row["local_visual_evidence"]
                    # Keep exact observed counts and the most informative geometry,
                    # not every repeated raster segment.
                    row["local_visual_evidence"]={k:v for k,v in e.items() if k in ("page","coordinates","size_pt","vector_paths","native_words","embedded_images","intersections","ocr_text","limitations")}
                    row["local_visual_evidence"]["native_lines"]=e.get("native_lines",[])[:6]
                if isinstance(row.get("visual_description"),str):row["visual_description"]=row["visual_description"][:1200 if i==0 else 400]
                if isinstance(row.get("excerpt"),str):row["excerpt"]=row["excerpt"][:2200 if i==0 else 900]
                if isinstance(row.get("preview"),str):row["preview"]=row["preview"][:100]
        for size in (700,400,200):
            if len(pack().encode("utf-8"))<=target:break
            for key in ("excerpts","retrieved_excerpts","initial","catalog"):
                for i,row in enumerate(data.get(key,[]) if isinstance(data.get(key),list) else []):
                    if not isinstance(row,dict):continue
                    if isinstance(row.get("excerpt"),str):row["excerpt"]=row["excerpt"][:max(900,size*2) if i==0 else size]
                    if isinstance(row.get("preview"),str):row["preview"]=row["preview"][:min(size,60)]
                    if isinstance(row.get("local_visual_evidence"),dict) and size<=400:
                        e=row["local_visual_evidence"]
                        row["local_visual_evidence"]={k:v for k,v in e.items() if k in ("coordinates","vector_paths","embedded_images","native_words","limitations")}
                    if isinstance(row.get("visual_description"),str) and size<=400:row["visual_description"]=row["visual_description"][:700]
        if len(pack().encode("utf-8"))>target and isinstance(data.get("catalog"),list):
            data["catalog"]=data["catalog"][:40]
        result=pack()
        # Do not pretend the heuristic is a guarantee; 413 handling can retry a
        # smaller version and then fall through to other compatible providers.
        return result,output
    return prompt,output

async def _route(prompt,validator,budget=3000,exclude_model=None,max_candidates=10,role="lesson",diagnostics=None):
    selected=pinned_gemini_model()
    if selected is not None:
        # Explicit selection is a request-local contract, not a preference.
        # Bypass discovery aliases, cooldown-based rotation and last-good routing.
        key=os.getenv("GEMINI_API_KEY") or os.getenv("GEMEINI")
        if mode() not in ("cloud","hybrid") or not key or selected==exclude_model or not _ready("gemini",selected):return None
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(45,connect=5),trust_env=False) as client:
                raw=await complete(client,"gemini",selected,key,prompt,budget)
            return validator(raw),"gemini",selected
        except (httpx.HTTPError,asyncio.TimeoutError,ValueError,KeyError,TypeError,IndexError,AttributeError) as exc:
            if isinstance(exc,httpx.HTTPStatusError):_limit("gemini",selected,exc.response)
            _transient_failure("gemini",selected,exc)
            if diagnostics is not None:diagnostics.append({"status":exc.response.status_code if isinstance(exc,httpx.HTTPStatusError) else None,"kind":type(exc).__name__,"retryable":isinstance(exc,(httpx.TimeoutException,httpx.NetworkError,asyncio.TimeoutError)) or isinstance(exc,httpx.HTTPStatusError) and exc.response.status_code in (429,500,502,503,504)})
            log.warning("Pinned Gemini request failed model=%s role=%s error=%s",selected,role,type(exc).__name__)
            return None
    async with httpx.AsyncClient(timeout=12,trust_env=False) as client:
        options=[o for o in await candidates(client) if o[1]!=exclude_model]
        local=[o for o in options if o[0]=="ollama" and _ready(o[0],o[1])]
        router=[o for o in options if o[0]=="openrouter" and _ready(o[0],o[1])]
        bazaar=[o for o in options if o[0]=="bazaarlink" and _ready(o[0],o[1])]
        gemini=[o for o in options if o[0]=="gemini" and _ready(o[0],o[1])]
        ollama_cloud=[o for o in options if o[0]=="ollama_cloud" and _ready(o[0],o[1])]
        hosted={p:[o for o in options if o[0]==p and _ready(o[0],o[1])] for p in HOSTED_DEFAULTS}
        reserve=bool(hosted_config()) or bool(os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENROUTER") or os.getenv("BAZAARLINK_API_KEY") or os.getenv("SOME"))
        if reserve and (role=="review" or os.getenv("DECLIC_GEMINI_TEXT_FALLBACK","1")=="0"):
            gemini=[]
        # Different accounts share no local cooldown. Avoid redundant parallel calls.
        # Prefer BazaarLink for original visual lessons, OpenRouter for short coaching.
        if role=="review":
            bazaar=sorted(bazaar,key=lambda o:"deepseek" not in o[1])
        first,second=(bazaar,router) if role in ("lesson","review") else (router,bazaar)
        options=[]
        if first:options.append(first[0])
        if second:options.append(second[0])
        if len(first)>1:options.append(first[1])
        if len(second)>1:options.append(second[1])
        options.extend(gemini[:2])
        if not first and not second:options=gemini[:3]
        if role=="experiment":
            options=gemini[:1]+bazaar[:1]+router[:1]+gemini[1:2]
        if role=="quiz":
            # Try proven structured-generation models first, and interleave gateways.
            # Preserve the explicit Gemini-off setting and local/consent boundaries.
            flash=sorted(gemini,key=lambda o:("lite" in o[1],"latest" not in o[1]),reverse=True)
            options=[]
            for i in range(max(len(bazaar),len(flash),len(router))):
                for group in (bazaar,flash,router):
                    if i<len(group):options.append(group[i])
            last=_last_good.get(role)
            if last:options.sort(key=lambda o:(o[0],o[1])!=last)
        if role!="quiz":
            options.extend(o for group in (gemini,bazaar,router) for o in group if o not in options)
        # Give each configured hosted service a first chance before cycling through
        # alternate models of a single gateway. Cloud never starts a local model.
        primary=[group[0] for group in hosted.values() if group]
        alternate=[group[i] for i in range(1,max((len(g) for g in hosted.values()),default=0)) for group in hosted.values() if i<len(group)]
        if primary:
            first_legacy=[];remaining_legacy=[];seen=set()
            for o in options:
                if o[0] in seen:remaining_legacy.append(o)
                else:first_legacy.append(o);seen.add(o[0])
            options=primary+first_legacy+alternate+remaining_legacy
            # Attempt at least one model from every configured eligible cloud
            # provider, subject to the overall request deadline.
            max_candidates=max(max_candidates,len(primary)+len(first_legacy))
        options=ollama_cloud if mode()=="ollama_cloud" else local if local_only() else options+ollama_cloud+local
        if mode()=="cloud":options=[o for o in options if o[0]!="ollama"]
        # Reuse a recently successful model for this role if it is still eligible.
        # Consent, mode restrictions and cooldowns are applied before preference.
        if role!="quiz":
            last=_last_good.get(role)
            if last:options.sort(key=lambda o:(o[0],o[1])!=last)
        attempts=0
        for provider,model,key in options:
            if not _ready(provider,model):continue
            if attempts>=max_candidates:break
            attempts+=1
            stage="inference"
            started=time.monotonic()
            try:
                sent,requested=groq_request(prompt,budget) if provider=="groq" else (prompt,budget)
                if provider=="groq":log.info("Groq request role=%s model=%s original_bytes=%d sent_bytes=%d completion_budget=%d",role,model,len(prompt.encode("utf-8")),len(sent.encode("utf-8")),requested)
                async def infer(p,b):
                    if role in ("lesson","quiz","experiment") and provider in ("gemini","bazaarlink","openrouter","groq","cloudflare","nvidia"):
                        async with httpx.AsyncClient(timeout=httpx.Timeout(15 if provider=="cloudflare" else 22,connect=6),trust_env=False) as quiz_client:
                            return await asyncio.wait_for(complete(quiz_client,provider,model,key,p,b),timeout=18 if provider=="cloudflare" else 25)
                    return await complete(client,provider,model,key,p,b)
                try:raw=await infer(sent,requested)
                except httpx.HTTPStatusError as error:
                    if provider!="groq" or error.response.status_code!=413:raise
                    reduced,smaller=groq_request(prompt,budget,True)
                    if (reduced,smaller)==(sent,requested):raise
                    log.info("Groq 413 retry role=%s model=%s sent_bytes=%d completion_budget=%d",role,model,len(reduced.encode("utf-8")),smaller)
                    raw=await infer(reduced,smaller)
                stage="validation"
                value=validator(raw)
                _last_good[role]=(provider,model)
                log.info("AI route success role=%s provider=%s model=%s elapsed_ms=%d",role,provider,model,int((time.monotonic()-started)*1000))
                return value,provider,model
            except (httpx.HTTPError,asyncio.TimeoutError,ValueError,KeyError,TypeError,IndexError,AttributeError) as e:
                status=e.response.status_code if isinstance(e,httpx.HTTPStatusError) else None
                if diagnostics is not None:diagnostics.append({"status":status,"kind":type(e).__name__,"stage":stage,"retryable":status in (429,500,502,503,504) or isinstance(e,(httpx.TimeoutException,httpx.NetworkError,asyncio.TimeoutError))})
                if status is not None:_limit(provider,model,e.response)
                if stage=="inference":_transient_failure(provider,model,e)
                if _last_good.get(role)==(provider,model):_last_good.pop(role,None)
                log.warning("Provider %s model=%s role=%s failed %s status=%s stage=%s reason=%s",provider,model,role,type(e).__name__,status,stage,getattr(e,"safe_reason","not_classified"))
    return None

async def route(prompt,validator,budget=3000,exclude_model=None,max_candidates=10,role="lesson",diagnostics=None):
    try:
        return await asyncio.wait_for(_route(prompt,validator,budget,exclude_model,max_candidates,role,diagnostics),timeout=local_timeout()+10 if (local_model() and mode()!='cloud') or (cloud_model() and not local_only() and mode()!='disabled') else (90 if role=="experiment" else 75 if role in ("quiz","lesson") else 50))
    except asyncio.TimeoutError:
        if diagnostics is not None:diagnostics.append({"status":None,"kind":"RoutingTimeout","retryable":True})
        log.warning("Provider routing deadline exceeded role=%s",role)
        return None


async def provider_status():
    """Configuration is not proof of cloud availability; probe only local daemon."""
    modes=configured_modes()
    model=local_model()
    local={"configured":bool(model),"model":model or None,"reachable":False,"installed":False}
    if model or cloud_model():
        try:
            async with httpx.AsyncClient(timeout=3,trust_env=False) as client:
                response=await client.get("http://127.0.0.1:11434/api/tags")
                response.raise_for_status()
                local["reachable"]=True
                tags=response.json().get("models",[])
                names={model,model+":latest"} if ":" not in model else {model}
                local["installed"]=any(t.get("name") in names and not t.get("remote_model") and not t.get("remote_host") for t in tags if isinstance(t,dict))
        except (httpx.HTTPError,ValueError,TypeError,AttributeError):pass
    providers={"ollama":local,
        "gemini":{"configured":bool(os.getenv("GEMINI_API_KEY") or os.getenv("GEMEINI"))},
        "openrouter":{"configured":bool(os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENROUTER"))},
        "bazaarlink":{"configured":bool(os.getenv("BAZAARLINK_API_KEY") or os.getenv("SOME"))}}
    configured=hosted_config()
    for provider in HOSTED_DEFAULTS:
        entry=configured.get(provider)
        providers[provider]={"configured":bool(entry),"models":list(entry[1]) if entry else []}
    if cloud_model():providers["ollama_cloud"]={"configured":True,"model":cloud_model(),"reachable":local["reachable"],"authenticated":None}
    return {"modes":modes,"providers":providers}
