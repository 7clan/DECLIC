import asyncio
from app import course_ai

def pages(n=20):
    return [{"document_id":"doc","title":"Course","page":i,"content":("Photosynthesis converts light energy into chemical energy in living organisms. ")*4} for i in range(n)]

def test_short_sources_spread_across_pages():
    result=course_ai.short_sources(pages())
    assert len({x["row"]["page"] for x in result})==8
    assert len(result)<=16

def test_batched_generation_covers_sections_and_reports_partial(monkeypatch):
    calls=[]
    async def batch(section,count,difficulty,lang):
        calls.append([p["page"] for p in section])
        if len(calls)==2:return None
        p=section[0]
        return [{"id":str(p["page"]),"prompt":"Question "+str(p["page"]),"document_id":"doc","page":p["page"]}],{"provider":"test","review":"unavailable"}
    monkeypatch.setattr(course_ai,"generate_batch",batch)
    qs,meta=asyncio.run(course_ai.generate(pages(),20,"hard","en"))
    assert len(calls)==5 and calls[0][-1]<calls[1][0]
    assert calls[-1]==calls[1]
    assert len(qs)==4 and meta["generated"]==4 and meta["requested"]==20
    assert meta["covered_pages"]==4 and meta["successful_batches"]==4
    assert meta["attempted_batches"]==5 and meta["recovered_batches"]==1

def test_failed_retry_reports_shortfall(monkeypatch):
    calls=[]
    async def batch(section,count,difficulty,lang):
        calls.append(section[0]["page"])
        if section[0]["page"]==10:return None
        return [{"prompt":"Valid question","document_id":"doc","page":0}],{"provider":"test","review":"unavailable"}
    monkeypatch.setattr(course_ai,"generate_batch",batch)
    qs,meta=asyncio.run(course_ai.generate(pages(),12,"medium","en"))
    assert calls==[0,10,10]
    assert meta["requested"]==12 and meta["generated"]==1
    assert meta["recovered_batches"]==0 and len(qs)==1

def test_short_successful_batches_target_uncovered_pages(monkeypatch):
    calls=[]
    async def batch(section,count,difficulty,lang):
        calls.append([p["page"] for p in section])
        selected=section[:max(1,count-1)] if len(calls)<=2 else section[:count]
        return [{"prompt":"Question "+str(p["page"]),"document_id":"doc","page":p["page"]} for p in selected],{"provider":"test","review":"unavailable"}
    monkeypatch.setattr(course_ai,"generate_batch",batch)
    qs,meta=asyncio.run(course_ai.generate(pages(12),12,"medium","en"))
    assert len(qs)==12 and meta["covered_pages"]==12
    assert calls[-1]==[5,11] and meta["recovered_batches"]==1
