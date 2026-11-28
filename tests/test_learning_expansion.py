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
    assert len(calls)==4 and calls[0][-1]<calls[1][0]
    assert len(qs)==3 and meta["generated"]==3 and meta["requested"]==20
    assert meta["covered_pages"]==3 and meta["successful_batches"]==3
