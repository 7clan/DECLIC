"""Bounded Gemini HTTP and transient transport retry with credential-free audit evidence."""
import httpx
import hashlib
import time
import math
import threading
import re
import json
from collections import deque

RETRYABLE={429,502,503,504}

def structured_generation_config(model):
    """Keep response capacity separate from the model's reasoning setting.
    Known text-model families only; never send both thinking controls.
    Unknown models retain provider-default thinking rather than assuming support.
    """
    name=model.removeprefix("models/")
    config={"temperature":.4,"maxOutputTokens":16384,"responseMimeType":"application/json"}
    if re.fullmatch(r"gemini-3(?:\.[0-9]+)?-(?:flash(?:-lite)?|pro)(?:-preview(?:-[0-9-]+)?)?",name):
        config["thinkingConfig"]={"thinkingLevel":"LOW"}
    elif re.fullmatch(r"gemini-2\.5-(?:flash(?:-lite)?|pro)(?:-preview(?:-[0-9-]+)?)?",name):
        config["thinkingConfig"]={"thinkingBudget":1024}
    return config

def quota_error_evidence(response,headers):
    """Capture provider-reported quota data, not request payloads or credentials.
    Bound text and allowlist structured fields; redact actual credential values
    and credential-like strings even if echoed inside Google's error message.
    """
    secrets=[str(v) for k,v in headers.items() if k.lower() in ("x-goog-api-key","authorization","api-key") and v]
    def clean(value):
        if not isinstance(value,(str,int,float)):return None
        s=str(value)
        for secret in secrets:
            if secret:s=s.replace(secret,"[REDACTED]")
            if secret.lower().startswith("bearer "):s=s.replace(secret[7:],"[REDACTED]")
        s=re.sub(r"AIza[0-9A-Za-z_-]{20,}","[REDACTED]",s)
        s=re.sub(r"(?i)([?&](?:key|api_key|access_token)=)[^&#\s]+",r"\1[REDACTED]",s)
        return s[:4000]
    result={"retry_after_header":clean(response.headers.get("Retry-After")),
            "provider_status":None,"provider_message":None,"quota_violations":[],"provider_retry_delay":None}
    try:
        body=response.json()
        error=body.get("error",{}) if isinstance(body,dict) else {}
        if not isinstance(error,dict):return result
        result["provider_status"]=clean(error.get("status"))
        result["provider_message"]=clean(error.get("message"))
        details=error.get("details",[])
        if not isinstance(details,list):return result
        for detail in details[:24]:
            if not isinstance(detail,dict):continue
            kind=detail.get("@type","")
            if not isinstance(kind,str):continue
            if kind.endswith("QuotaFailure"):
                violations=detail.get("violations",[])
                if not isinstance(violations,list):continue
                for violation in violations[:24]:
                    if not isinstance(violation,dict):continue
                    row={k:clean(violation[k]) for k in ("quotaMetric","quotaId","quotaValue","description") if k in violation}
                    dims=violation.get("quotaDimensions",{})
                    if isinstance(dims,dict):
                        row["quotaDimensions"]={k:clean(dims[k]) for k in ("model","location","region") if k in dims}
                    result["quota_violations"].append(row)
            elif kind.endswith("RetryInfo"):
                result["provider_retry_delay"]=clean(detail.get("retryDelay"))
    except (ValueError,TypeError,UnicodeError):
        pass
    return result

def retry_delay(response,stage,model,retry_index,max_wait=120):
    header=response.headers.get("Retry-After")
    if header is not None:
        try:
            value=float(header)
            if value>=0:
                return value if value<=max_wait else None
        except (ValueError,OverflowError):pass
    jitter=int.from_bytes(hashlib.sha256(f"{stage}:{model}:{retry_index}".encode()).digest()[:2],"big")%4
    return min(max_wait,(20*2**retry_index+jitter) if response.status_code==429 else 5*2**retry_index)

def estimate_prompt_tokens(payload):
    """Fallback heuristic for multimodal requests when countTokens is unavailable.
    Do not tokenize base64 bytes as text. The image allowance is conservative for
    typical audit images, not a guaranteed bound for arbitrary media.
    """
    def visit(value):
        if isinstance(value,str):return math.ceil(len(value.encode("utf-8"))/2)
        if isinstance(value,list):return sum(visit(x) for x in value)+len(value)*4
        if isinstance(value,dict):
            if "inline_data" in value or "inlineData" in value:
                return 4096
            return sum(visit(k)+visit(v) for k,v in value.items())+len(value)*4
        return 8
    return max(1,visit(payload.get("contents",[]))+visit(payload.get("systemInstruction",{}))+visit(payload.get("tools",[]))+256)

def count_prompt_tokens(client,url,headers,payload):
    """One provider count per logical request; no generation or provider fallback.
    Use contents (including images), never include credentials in audit records.
    """
    try:
        request={k:payload[k] for k in ("contents","systemInstruction","tools","cachedContent") if k in payload}
        if not request.get("contents"):raise ValueError("Missing contents")
        response=client.post(url.rsplit(":",1)[0]+":countTokens",headers=headers,json=request,timeout=15)
        if response.is_success:
            n=response.json().get("totalTokens")
            if isinstance(n,int) and not isinstance(n,bool) and n>0:
                return math.ceil(n*1.05),"provider_count_plus_5_percent"
        status=response.status_code
    except (httpx.HTTPError,ValueError,TypeError,AttributeError):
        status=None
    return estimate_prompt_tokens(payload),f"heuristic_count_unavailable_{status}"

class RequestPacer:
    """Process-local per-model sliding input-token reservations plus RPM spacing.
    All attempted requests are charged conservatively, including failed retries.
    Actual prompt counts can increase (never decrease) a reservation.
    Not a project-wide quota coordinator.
    """
    def __init__(self,minimum_seconds=4.2,*,token_budgets=None,clock=time.monotonic,sleep=time.sleep):
        if not math.isfinite(minimum_seconds) or minimum_seconds<0:raise ValueError("Invalid request spacing")
        self.minimum_seconds=minimum_seconds
        self.token_budgets=dict(token_budgets or {})
        if any(not isinstance(v,int) or isinstance(v,bool) or v<=0 for v in self.token_budgets.values()):
            raise ValueError("Invalid token budget")
        self.clock=clock
        self.sleep=sleep
        self._last={}
        self._windows={}
        self._lock=threading.Lock()

    def budget(self,model):return self.token_budgets.get(model.removeprefix("models/"))

    def acquire(self,model,estimated_input_tokens=None):
        model=model.removeprefix("models/")
        budget=self.budget(model)
        if budget is not None and (not isinstance(estimated_input_tokens,int) or isinstance(estimated_input_tokens,bool) or estimated_input_tokens<=0):
            raise ValueError("Token-budgeted request requires a positive input estimate")
        if budget is not None and estimated_input_tokens>budget:
            raise ValueError(f"Single request estimate {estimated_input_tokens} exceeds local token budget {budget}; reduce prompt context")
        with self._lock:
            first=self.clock()
            previous=self._last.get(model)
            window=self._windows.setdefault(model,deque())
            token_wait=0.
            while True:
                now=self.clock()
                while window and now-window[0][0]>=60:window.popleft()
                rpm_wait=max(0.,previous+self.minimum_seconds-now) if previous is not None else 0.
                tpm_wait=0.
                if budget is not None:
                    remaining=sum(r[1] for r in window)+estimated_input_tokens
                    for t,n in window:
                        if remaining<=budget:break
                        remaining-=n
                        tpm_wait=max(tpm_wait,t+60-now+1e-6)
                wait=max(rpm_wait,tpm_wait)
                if wait<=0:break
                if tpm_wait>rpm_wait:token_wait+=tpm_wait-rpm_wait
                self.sleep(wait)
            started=self.clock()
            self._last[model]=started
            if budget is not None:window.append([started,estimated_input_tokens])
            row={"minimum_seconds":self.minimum_seconds,"wait_seconds":round(started-first,6),
                 "previous_start_interval_seconds":None if previous is None else round(started-previous,6)}
            if budget is not None:
                row.update({"estimated_input_tokens":estimated_input_tokens,"input_token_budget_60s":budget,
                    "reserved_input_tokens_60s":sum(r[1] for r in window),
                    "token_wait_seconds":round(token_wait,6),"request_start_monotonic":started})
            return row

    def observe(self,model,timing,actual):
        if self.budget(model) is None or not isinstance(actual,int) or isinstance(actual,bool) or actual<0:return
        model=model.removeprefix("models/")
        with self._lock:
            for entry in self._windows.get(model,[]):
                if entry[0]==timing.get("request_start_monotonic"):
                    entry[1]=max(entry[1],actual);break
            timing["actual_input_tokens"]=actual
            timing["estimate_under_count"]=max(0,actual-timing["estimated_input_tokens"])

def post_gemini_with_retry(client,url,*,headers,payload,stage,model,report,save,sleep=time.sleep,max_retries=3,pacer=None):
    estimated=None;count_method=None
    if pacer is not None and pacer.budget(model) is not None:
        estimated,count_method=count_prompt_tokens(client,url,headers,payload)
    for i in range(max_retries+1):
        timing=None
        if pacer is not None:
            timing=pacer.acquire(model,estimated)
            if count_method is not None:timing["input_count_method"]=count_method
            timing.update({"stage":stage,"model":model,"attempt":i+1})
            report.setdefault("request_pacing",[]).append(timing)
            save()
        try:
            response=client.post(url,headers=headers,json=payload)
        except httpx.TransportError as error:
            # Local configuration/protocol failures are not transient.
            # Read timeout retries may duplicate provider computation.
            if isinstance(error,(httpx.LocalProtocolError,httpx.UnsupportedProtocol)):raise
            delay=min(120,5*2**i) if i<max_retries else None
            row={"stage":stage,"model":model,"attempt":i+1,"http_status":None,
                 "error_type":type(error).__name__,"wait_seconds":delay or 0,
                 "retry_kind":"timeout_retry" if isinstance(error,httpx.TimeoutException) else "transport_retry",
                 "outcome":"retry_scheduled" if delay is not None else "retry_exhausted"}
            report.setdefault("rate_limit_retries",[]).append(row);save()
            if delay is None:raise
            sleep(delay)
            continue
        if timing is not None and pacer.budget(model) is not None and response.is_success:
            try:
                actual=response.json().get("usageMetadata",{}).get("promptTokenCount")
                pacer.observe(model,timing,actual)
            except (ValueError,AttributeError,TypeError):pass
            save()
        if response.status_code not in RETRYABLE:
            if i:
                report.setdefault("rate_limit_retries",[]).append({"stage":stage,"model":model,"attempt":i+1,"http_status":response.status_code,"wait_seconds":0,"outcome":"recovered" if response.is_success else "other_http_failure"})
                save()
            return response
        delay=retry_delay(response,stage,model,i) if i<max_retries else None
        row={"stage":stage,"model":model,"attempt":i+1,"http_status":response.status_code,"wait_seconds":delay or 0,
             "outcome":"retry_scheduled" if delay is not None else "retry_exhausted" if i==max_retries else "retry_after_exceeds_budget"}
        if response.status_code==429:
            row["quota_error"]=quota_error_evidence(response,headers)
        report.setdefault("rate_limit_retries",[]).append(row);save()
        if delay is None:return response
        sleep(delay)
    raise AssertionError("unreachable")
