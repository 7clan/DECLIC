"""One no-paid-fallback probe per currently listed free chat model. Never print credentials."""
import concurrent.futures,json,os,time,re
from pathlib import Path
import urllib.request,urllib.error
from datetime import datetime,timezone
OUT=Path("quota-probe");OUT.mkdir(exist_ok=True)
def call(url,key,payload=None,headers=None):
    h={"Authorization":"Bearer "+key,"Content-Type":"application/json",**(headers or {})}
    req=urllib.request.Request(url,headers=h,data=json.dumps(payload).encode() if payload is not None else None)
    start=time.monotonic()
    try:
        with urllib.request.urlopen(req,timeout=18) as r:
            status=r.status;body=r.read();rh=r.headers
    except urllib.error.HTTPError as e:
        status=e.code;body=e.read();rh=e.headers
    except (OSError,TimeoutError) as e:
        return 0,{}, {},round(time.monotonic()-start,2)
    try:d=json.loads(body)
    except (ValueError,UnicodeError):d={}
    safe={}
    for k in ("retry-after","x-ratelimit-limit","x-ratelimit-remaining","x-ratelimit-reset","x-bl-free-fallback","x-auto-resolved-model"):
        v=rh.get(k)
        if v and len(v)<150 and re.fullmatch(r"[A-Za-z0-9:./ _+,-]+",v):safe[k]=v
    return status,d,safe,round(time.monotonic()-start,2)
def classify(d,status):
    e=d.get("error",{}) if isinstance(d,dict) else {}
    if not isinstance(e,dict):e={}
    meta=e.get("metadata",{})
    raw=str(meta.get("raw","")) if isinstance(meta,dict) else ""
    msg=" ".join([str(e.get("message","")),str(e.get("code","")),str(e.get("type","")),raw]).lower()
    if status==429:
        if any(x in msg for x in ("free-models-per-day","free models per day","daily free quota","daily limit","daily quota","daily request","free_quota_exhausted","daily free","per-day","daily budget","free quota exhausted")):return "shared_daily_quota"
        if any(x in msg for x in ("upstream","provider returned","provider rate","provider is rate","temporarily rate-limited")):return "upstream_rate_limit"
        if any(x in msg for x in ("per minute","per-minute","rpm","requests per minute")):return "minute_rate_limit"
        return "rate_limit_scope_unknown"
    if status in (401,403):return "authentication_or_policy"
    if status==402:return "payment_or_credit_limit"
    if status==404:return "model_unavailable"
    if status==0:return "network_timeout"
    if status>=500:return "provider_error"
    if status!=200:return "other_error"
    choices=d.get("choices") or []
    if choices:
        c=choices[0];text=c.get("message",{}).get("content")
        return "usable" if isinstance(text,str) and text.strip() else "accepted_no_text"
    return "accepted_no_text"
def probe(provider,key):
    base={"openrouter":"https://openrouter.ai/api/v1","bazaarlink":"https://api.bazaarlink.ai/v1"}[provider]
    if not key:return {"provider":provider,"configured":False,"models":[]}
    status,kdata,_,_=call(base+"/key",key)
    info=kdata.get("data",{}) if status==200 and isinstance(kdata,dict) else {}
    # Safe numeric quota counters only; do not output API key labels, IDs, or error messages.
    account={k:info[k] for k in ("is_free_tier","limit","limit_remaining","usage_daily","requests_daily","limit_reset") if k in info and isinstance(info[k],(int,float,bool,type(None)))}
    cs,cat,_,_=call(base+"/models",key)
    if cs!=200:return {"provider":provider,"configured":True,"key_status":status,"account":account,"catalog_status":cs,"models":[]}
    models=[]
    for m in cat.get("data",[]):
        if not isinstance(m,dict):continue
        name=m.get("id","")
        if not isinstance(name,str) or not re.fullmatch(r"[a-zA-Z0-9._:/-]{1,180}",name):continue
        if name.endswith(":free") and "text" in (m.get("architecture") or {}).get("output_modalities",["text"]):
            models.append(name)
    router="openrouter/free" if provider=="openrouter" else "auto:free"
    models=sorted(set(models)-{router})+[router]
    result={"provider":provider,"configured":True,"key_status":status,"account":account,"catalog_status":cs,"discovered":len(models),"models":[]}
    print("CATALOG",provider,len(models),json.dumps(models),flush=True)
    daily=False;last=0
    for name in models:
        if daily:
            row={"model":name,"status":None,"result":"not_probed_shared_daily_quota"}
        else:
            # Separate provider workers, no burst traffic within a provider. Tiny harmless prompt.
            delay=(3.2 if provider=="openrouter" else 6.2)-(time.monotonic()-last)
            if delay>0:time.sleep(delay)
            payload={"model":name,"messages":[{"role":"user","content":"Reply with the single word OK."}],"max_tokens":64,"temperature":0}
            headers={"X-Free-Fallback":"false"} if provider=="bazaarlink" else {}
            if provider=="openrouter":payload["provider"]={"max_price":{"prompt":0,"completion":0},"allow_fallbacks":False}
            last=time.monotonic()
            code,d,h,elapsed=call(base+"/chat/completions",key,payload,headers)
            outcome=classify(d,code)
            row={"model":name,"status":code,"result":outcome,"seconds":elapsed,"headers":h}
            resolved=d.get("model") if isinstance(d,dict) else None
            if isinstance(resolved,str) and re.fullmatch(r"[a-zA-Z0-9._:/-]{1,180}",resolved):row["resolved_model"]=resolved
            # Stop only when the gateway explicitly reports a shared daily cap.
            if outcome=="shared_daily_quota":daily=True
        result["models"].append(row)
        print("PROBE",provider,json.dumps(row),flush=True)
    return result
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    tasks=[pool.submit(probe,p,os.getenv(k,"")) for p,k in [("openrouter","OPENROUTER_API_KEY"),("bazaarlink","BAZAARLINK_API_KEY")]]
    results=[t.result() for t in tasks]
report={"checked_at":datetime.now(timezone.utc).isoformat(),"providers":results,"scope":"Free text/chat models only. One live minimal request each unless a shared daily cap is explicitly reported."}
(OUT/"report.json").write_text(json.dumps(report,indent=2))
print("REPORT",json.dumps(report),flush=True)
