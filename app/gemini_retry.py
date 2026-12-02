"""Bounded Gemini HTTP and transient transport retry with credential-free audit evidence."""
import httpx
import hashlib
import time
import math
import threading

RETRYABLE={429,502,503,504}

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
        report.setdefault("rate_limit_retries",[]).append(row);save()
        if delay is None:return response
        sleep(delay)
    raise AssertionError("unreachable")
