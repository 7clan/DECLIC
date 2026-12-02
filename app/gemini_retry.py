"""Bounded Gemini HTTP and transient transport retry with credential-free audit evidence."""
import httpx
import hashlib
import time
import math
import threading
import re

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

class RequestPacer:
    """Process-local, monotonic spacing of actual request starts per model.
    A single instance must be shared across all stages and retry attempts.
    Does not account for other processes, TPM, RPD or shared provider quotas.
    """
    def __init__(self,minimum_seconds=4.2,*,clock=time.monotonic,sleep=time.sleep):
        if not math.isfinite(minimum_seconds) or minimum_seconds<0:
            raise ValueError("Invalid request spacing")
        self.minimum_seconds=minimum_seconds
        self.clock=clock
        self.sleep=sleep
        self._last={}
        self._lock=threading.Lock()

    def acquire(self,model):
        with self._lock:
            first=self.clock()
            previous=self._last.get(model)
            if previous is not None:
                deadline=previous+self.minimum_seconds
                while (remaining:=deadline-self.clock())>0:
                    self.sleep(remaining)
            started=self.clock()
            self._last[model]=started
            return {"minimum_seconds":self.minimum_seconds,
                    "wait_seconds":round(started-first,6),
                    "previous_start_interval_seconds":None if previous is None else round(started-previous,6)}

def post_gemini_with_retry(client,url,*,headers,payload,stage,model,report,save,sleep=time.sleep,max_retries=3,pacer=None):
    for i in range(max_retries+1):
        if pacer is not None:
            timing=pacer.acquire(model)
            report.setdefault("request_pacing",[]).append({"stage":stage,"model":model,"attempt":i+1,**timing})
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
