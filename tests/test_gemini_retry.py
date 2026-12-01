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
