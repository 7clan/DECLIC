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

def test_non_429_no_retry():
    r,c,d,rows=run([503])
    assert r.status_code==503 and len(c)==1 and not rows and not d
