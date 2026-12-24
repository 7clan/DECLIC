import httpx
from app.gemini_retry import post_gemini_with_retry

def run(statuses,headers=None):
    calls=[];delays=[];report={}
    def mock(req):
        i=len(calls);calls.append(i)
        return httpx.Response(statuses[i],headers=(headers or {}).get(i,{}))
    with httpx.Client(transport=httpx.MockTransport(mock)) as client:
        r=post_gemini_with_retry(client,"https://example.invalid",headers={},payload={},stage="construction",model="test",report=report,save=lambda:None,sleep=delays.append)
    return r,calls,delays,report.get("rate_limit_retries",[])

def test_429_recovered_and_retry_after_respected():
    r,c,d,rows=run([429,429,200],{0:{"Retry-After":"7"}})
    assert r.status_code==200 and len(c)==3 and d[0]==7 and 40<=d[1]<=43
    assert [x["outcome"] for x in rows]==["retry_scheduled","retry_scheduled","recovered"]

def test_429_exhausted_and_long_retry_after_is_not_ignored():
    r,c,d,rows=run([429]*4)
    assert len(c)==4 and len(d)==3 and rows[-1]["outcome"]=="retry_exhausted"
    r,c,d,rows=run([429],{0:{"Retry-After":"3600"}})
    assert len(c)==1 and not d and rows[-1]["outcome"]=="retry_after_exceeds_budget"

def test_transient_server_errors_retry_and_recover():
    r,c,d,rows=run([502,503,504,200])
    assert r.status_code==200 and len(c)==4 and d==[5,10,20]
    assert [x["http_status"] for x in rows]==[502,503,504,200]

def test_transient_server_errors_exhaust_and_mixed_errors_share_budget():
    r,c,d,rows=run([503]*4)
    assert len(c)==4 and d==[5,10,20] and rows[-1]["outcome"]=="retry_exhausted"
    r,c,d,rows=run([429,503,429,200])
    assert len(c)==4 and 20<=d[0]<=23 and d[1]==10 and 80<=d[2]<=83

def test_non_retryable_error_no_retry():
    for code in (400,401,403,404,500):
        r,c,d,rows=run([code])
        assert r.status_code==code and len(c)==1 and not rows and not d

def test_timeout_retries_same_payload_and_shared_budget():
    from collections import deque
    responses=deque([httpx.ReadTimeout("read"),httpx.ConnectTimeout("connect"),httpx.Response(503),httpx.Response(200)])
    delays=[];report={};requests=[]
    def mock(req):
        requests.append((str(req.url),req.content))
        result=responses.popleft()
        if isinstance(result,Exception):raise result
        return result
    with httpx.Client(transport=httpx.MockTransport(mock)) as client:
        response=post_gemini_with_retry(client,"https://example.invalid",headers={},payload={"same":True},stage="repair",model="test",report=report,save=lambda:None,sleep=delays.append)
    assert response.status_code==200 and delays==[5,10,20]
    assert len(set(requests))==1
    rows=report["rate_limit_retries"]
    assert [x.get("retry_kind") for x in rows[:2]]==["timeout_retry","timeout_retry"]
    assert rows[-1]["outcome"]=="recovered"

def test_timeout_exhaustion_and_nontransient_protocol():
    import pytest
    for error,expected in [(httpx.PoolTimeout,3),(httpx.ReadError,3),(httpx.LocalProtocolError,0)]:
        delays=[];report={}
        def mock(req):raise error("test")
        with httpx.Client(transport=httpx.MockTransport(mock)) as client:
            with pytest.raises(error):
                post_gemini_with_retry(client,"https://example.invalid",headers={},payload={},stage="repair",model="test",report=report,save=lambda:None,sleep=delays.append)
        assert len(delays)==expected
        if expected:assert report["rate_limit_retries"][-1]["outcome"]=="retry_exhausted"


def test_pacing_shared_across_stages_retries_and_models():
    import pytest
    from app.gemini_retry import RequestPacer
    class Clock:
        now=0.
        def monotonic(self):return self.now
        def sleep(self,seconds):self.now+=seconds
    clock=Clock()
    pacer=RequestPacer(4.2,clock=clock.monotonic,sleep=clock.sleep)
    starts=[];report={}
    def mock(req):
        starts.append((req.url.path,clock.now))
        if len(starts)==1:return httpx.Response(429,headers={"Retry-After":"1"})
        return httpx.Response(200)
    with httpx.Client(transport=httpx.MockTransport(mock)) as client:
        def send(model,stage):
            return post_gemini_with_retry(client,"https://example.invalid/"+model,
                headers={},payload={},stage=stage,model=model,report=report,
                save=lambda:None,sleep=clock.sleep,pacer=pacer)
        assert send("a","blueprint").status_code==200
        assert send("a","construction").status_code==200
        assert send("b","review").status_code==200
        clock.sleep(9)
        assert send("a","physics").status_code==200
    assert [v for _,v in starts]==pytest.approx([0,4.2,8.4,8.4,17.4])
    rows=report["request_pacing"]
    assert rows[1]["attempt"]==2 and rows[1]["wait_seconds"]==pytest.approx(3.2)
    assert rows[2]["previous_start_interval_seconds"]==pytest.approx(4.2)
    assert rows[3]["previous_start_interval_seconds"] is None
    assert rows[4]["wait_seconds"]==0

def test_pacing_bounds_a_sixty_second_window():
    from app.gemini_retry import RequestPacer
    now=[0.]
    def sleep(seconds):now[0]+=seconds
    pacer=RequestPacer(4.2,clock=lambda:now[0],sleep=sleep)
    starts=[]
    for _ in range(40):
        pacer.acquire("a")
        starts.append(now[0])
    # 60/4.2 ~ 14.29 average RPM; a rolling 60-second window can contain 15.
    assert all(sum(start<=other<start+60 for other in starts)<=15 for start in starts)


def test_structured_thinking_configuration_is_model_specific():
    from app.gemini_retry import structured_generation_config
    for name in ("gemini-3-flash-preview","gemini-3.1-flash-lite","gemini-3.5-flash",
                 "gemini-3.5-flash-lite","gemini-3.7-flash","gemini-3.8-flash"):
        config=structured_generation_config(name)
        assert config["thinkingConfig"]=={"thinkingLevel":"LOW"}
        assert config["maxOutputTokens"]==16384
        assert config["responseMimeType"]=="application/json"
    assert structured_generation_config("gemini-2.5-flash-lite")["thinkingConfig"]=={"thinkingBudget":1024}
    for name in ("gemini-3.1-flash-lite-image","gemini-2.0-flash","unknown"):
        assert "thinkingConfig" not in structured_generation_config(name)

def test_quota_diagnostics_preserve_provider_fields_and_redact_credentials():
    import json
    report={}
    secret="test-private-key-value"
    provider_message="Quota exceeded for per-minute input tokens; model: gemini-3.1-flash-lite"
    def mock(req):
        return httpx.Response(429,headers={"Retry-After":"3600"},json={"error":{
            "status":"RESOURCE_EXHAUSTED","message":provider_message+" "+secret,
            "details":[{"@type":"type.googleapis.com/google.rpc.QuotaFailure","violations":[{
                "quotaMetric":"input_tokens","quotaId":"GenerateContentInputTokensPerModelPerMinute-FreeTier",
                "quotaValue":"100000","quotaDimensions":{"model":"gemini-3.1-flash-lite","location":"global","project":"private-project"}}]},
                {"@type":"type.googleapis.com/google.rpc.RetryInfo","retryDelay":"50.5s"}]}})
    with httpx.Client(transport=httpx.MockTransport(mock)) as client:
        response=post_gemini_with_retry(client,"https://example.invalid",headers={"x-goog-api-key":secret},
              payload={"secret_prompt":"do not log"},stage="physics",model="gemini-3.1-flash-lite",
              report=report,save=lambda:None,sleep=lambda _:None)
    assert response.status_code==429
    row=report["rate_limit_retries"][0]
    evidence=row["quota_error"]
    assert row["outcome"]=="retry_after_exceeds_budget"
    assert evidence["provider_message"]==provider_message+" [REDACTED]"
    assert evidence["provider_status"]=="RESOURCE_EXHAUSTED"
    assert evidence["retry_after_header"]=="3600" and evidence["provider_retry_delay"]=="50.5s"
    assert evidence["quota_violations"][0]["quotaId"]=="GenerateContentInputTokensPerModelPerMinute-FreeTier"
    serialized=json.dumps(report)
    assert secret not in serialized and "private-project" not in serialized and "secret_prompt" not in serialized

def test_quota_diagnostics_handle_non_json_without_guessing():
    from app.gemini_retry import quota_error_evidence
    response=httpx.Response(429,text="unexpected HTML error")
    evidence=quota_error_evidence(response,{})
    assert evidence["provider_message"] is None and evidence["quota_violations"]==[]


def test_token_window_waits_for_expiry_and_is_model_specific():
    from app.gemini_retry import RequestPacer
    now=[0.]
    p=RequestPacer(4.2,token_budgets={"a":210000},clock=lambda:now[0],sleep=lambda s:now.__setitem__(0,now[0]+s))
    a=p.acquire("a",100000)
    b=p.acquire("a",100000)
    assert b["reserved_input_tokens_60s"]==200000
    c=p.acquire("a",40000)
    assert c["token_wait_seconds"]>50 and now[0]>=60 and c["reserved_input_tokens_60s"]==140000
    assert "estimated_input_tokens" not in p.acquire("b")

def test_count_tokens_retry_reservations_and_actual_usage():
    from app.gemini_retry import RequestPacer,post_gemini_with_retry
    now=[0.];calls=[];report={}
    def sleep(s):now[0]+=s
    def mock(req):
        calls.append((req.url.path,now[0]))
        if req.url.path.endswith(":countTokens"):return httpx.Response(200,json={"totalTokens":100000})
        if len(calls)==2:return httpx.Response(429,headers={"Retry-After":"1"})
        return httpx.Response(200,json={"usageMetadata":{"promptTokenCount":120000}})
    p=RequestPacer(4.2,token_budgets={"a":210000},clock=lambda:now[0],sleep=sleep)
    with httpx.Client(transport=httpx.MockTransport(mock)) as client:
        r=post_gemini_with_retry(client,"https://example.invalid/models/a:generateContent",headers={},
           payload={"contents":[{"parts":[{"text":"hello"}]}]},stage="test",model="a",report=report,save=lambda:None,sleep=sleep,pacer=p)
    assert r.status_code==200 and len(calls)==3
    rows=report["request_pacing"]
    assert rows[0]["estimated_input_tokens"]==105000 and rows[1]["reserved_input_tokens_60s"]==210000
    assert rows[1]["actual_input_tokens"]==120000 and rows[1]["estimate_under_count"]==15000
    assert p.acquire("a",20000)["request_start_monotonic"]>=60

def test_token_estimator_excludes_base64_and_oversize_refused():
    import pytest
    from app.gemini_retry import estimate_prompt_tokens,RequestPacer,count_prompt_tokens
    payload={"contents":[{"parts":[{"text":"sample"},{"inline_data":{"data":"A"*100000,"mime_type":"image/png"}}]}]}
    n=estimate_prompt_tokens(payload)
    assert 4096<n<10000
    with httpx.Client(transport=httpx.MockTransport(lambda req:httpx.Response(503))) as c:
        estimate,method=count_prompt_tokens(c,"https://example.invalid/models/a:generateContent",{},payload)
    assert estimate==n and method=="heuristic_count_unavailable_503"
    with pytest.raises(ValueError,match="exceeds local token budget"):
        RequestPacer(token_budgets={"a":10}).acquire("a",11)
