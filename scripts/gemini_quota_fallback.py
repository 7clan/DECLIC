"""Opt-in same-provider benchmark failover. No new provider or paid-model discovery."""
import asyncio,math,time
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from email.utils import parsedate_to_datetime
import httpx

MODELS=("gemini-3.5-flash-lite","gemini-3.1-flash-lite","gemini-3.6-flash","gemini-3.8-flash","gemini-2.5-flash")
def eligible_models(catalog):
    # Historical 2.5 Flash 404: only retry if currently catalog-listed.
    listed={r.get("id") for r in catalog.get("models",[]) if isinstance(r,dict)} if catalog.get("status")=="listed" else set()
    return tuple(m for m in MODELS if m!="gemini-2.5-flash" or m in listed)

def retry_seconds(response,default=60):
    try:
        raw=response.headers.get("Retry-After","")
        try: value=float(raw)
        except ValueError: value=(parsedate_to_datetime(raw)-datetime.now(timezone.utc)).total_seconds() if raw else 0
    except (ValueError,TypeError,OverflowError):value=0
    try: details=response.json().get("error",{}).get("details",[])
    except (ValueError,AttributeError):details=[]
    delays=[value] if math.isfinite(value) else []
    for d in details:
        if not isinstance(d,dict):continue
        raw=d.get("retryDelay")
        if isinstance(raw,str) and raw.endswith("s"):
            try:
                n=float(raw[:-1])
                if math.isfinite(n):delays.append(n)
            except ValueError:pass
    return max(15,min(86400,max([default,*delays])))

def classify(response):
    status=response.status_code
    try: e=response.json().get("error",{})
    except (ValueError,AttributeError):e={}
    message=str(e.get("message","")).lower() if isinstance(e,dict) else ""
    details=e.get("details",[]) if isinstance(e,dict) else []
    ids=[];shared=False
    for detail in details:
        if not isinstance(detail,dict):continue
        reason=str(detail.get("reason","")).lower()
        if reason in ("billing_disabled","billing_not_enabled","billing_account_disabled","consumer_suspended","api_key_invalid","service_disabled"):shared=True
        for v in detail.get("violations",[]):
            if not isinstance(v,dict):continue
            q=str(v.get("quotaId",""))+" "+str(v.get("quotaMetric",""))
            ids.append(q.lower())
            dim=v.get("quotaDimensions",{})
            # Only explicitly account/project-wide quota identifiers lacking a
            # model dimension imply shared scope. Unknown quota stays model-local.
            if isinstance(dim,dict) and not any("model" in str(k).lower() for k in dim) and "permodel" not in q.lower() and any(k in q.lower() for k in ("spend","billing","perproject","peraccount")):shared=True
    if status in (401,402,403) or shared or any(x in message for x in ("spend cap","prepay balance","billing account disabled","billing must be enabled","project spend limit","account suspended")):
        return "shared",retry_seconds(response,300)
    if status==429:
        daily=any("perday" in q or "daily" in q for q in ids)
        delay=retry_seconds(response)
        if daily:
            now=datetime.now(ZoneInfo("America/Los_Angeles"))
            tomorrow=(now+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
            delay=max(delay,tomorrow.timestamp()-now.timestamp())
        return ("daily_quota" if daily else "model_quota"),delay
    if status in (502,503,504):return "transient",retry_seconds(response,20)
    if status==404:return "unavailable_model",3600
    return "request_error",0

class GeminiFallback:
    def __init__(self,clock=time.monotonic,models=MODELS):
        self.clock=clock;self.models=tuple(models);self.cooldowns={};self.shared_until=0;self.lock=asyncio.Lock()
        if not self.models or len(set(self.models))!=len(self.models) or any(x not in MODELS for x in self.models):raise ValueError("Only configured Gemini free-tier candidates")
    async def route(self,complete,validator,emit):
        # All stage calls in this runner share cooldowns. Not a cross-runner
        # quota ledger; the server remains authoritative about actual quotas.
        async with self.lock:
            if self.shared_until>self.clock():
                emit({"outcome":"shared_cooldown"});return None
            for model in self.models:
                if self.cooldowns.get(model,0)>self.clock():
                    emit({"model":model,"outcome":"model_cooldown"});continue
                start=self.clock()
                record={"model":model}
                try:
                    raw=await complete(model)
                except httpx.HTTPStatusError as e:
                    reason,delay=classify(e.response)
                    record.update(status=e.response.status_code,outcome=reason,cooldown_seconds=delay,seconds=round(self.clock()-start,2));emit(record)
                    if reason=="shared":
                        self.shared_until=self.clock()+delay;return None
                    if reason=="request_error":return None
                    self.cooldowns[model]=self.clock()+delay;continue
                except (httpx.TimeoutException,httpx.NetworkError,asyncio.TimeoutError):
                    self.cooldowns[model]=self.clock()+25;emit({**record,"outcome":"timeout_or_network","cooldown_seconds":25,"seconds":round(self.clock()-start,2)});continue
                except httpx.HTTPError:
                    emit({**record,"outcome":"request_error","seconds":round(self.clock()-start,2)});return None
                except (ValueError,TypeError,KeyError,IndexError,AttributeError):
                    emit({**record,"outcome":"response_decode_failed","seconds":round(self.clock()-start,2)});return None
                try:
                    value=validator(raw)
                except (ValueError,TypeError,KeyError,IndexError,AttributeError):
                    emit({**record,"outcome":"validation_failed","seconds":round(self.clock()-start,2)});return None
                emit({**record,"outcome":"accepted","seconds":round(self.clock()-start,2)})
                return value,"gemini",model
            emit({"outcome":"all_candidates_unavailable"});return None
