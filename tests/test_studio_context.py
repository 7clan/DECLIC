import asyncio,json
from app.studio_context import rank_pages,references,cosine,build_context
from app.providers import use_mode
from test_api import client,auth
from test_course_lab import upload

def test_explicit_page_and_figure_outrank_keywords():
    rows=[{"document_id":"a","title":"Lecture","page":22,"content":"beam reaction support equilibrium "*15},{"document_id":"a","title":"Lecture","page":23,"content":"Figure M4.3-19. VA=VB=P/2."}]
    ranking=rank_pages(rows,"Explain beam reaction equilibrium figure M4.3-19 page 24")
    assert ranking[0][2]["page"]==23
    assert references("pages 24-26; Figure M4.3-19")[0]==[23,24,25]
    assert rank_pages(rows,"figure M4.3-19")[0][2]["page"]==23
    assert cosine([1,0],[1,0])==1

def test_selected_document_isolated_and_no_external_without_consent(client,auth,monkeypatch):
    a=upload(client,auth,"selected.pdf","Selected course beam equilibrium and supports.")
    upload(client,auth,"other.pdf","Other course beam equilibrium and supports.")
    from app import studio_context
    async def prohibited(*args,**kw):raise AssertionError("External call without consent")
    monkeypatch.setattr(studio_context,"semantic_scores",prohibited)
    monkeypatch.setattr(studio_context,"requested_context",prohibited)
    monkeypatch.setattr(studio_context,"analyze_page_image",prohibited)
    with use_mode("cloud",False):
        from app.storage import one
        uid=one("SELECT user_id FROM documents WHERE id=?",(a,))["user_id"]
        sources,meta=asyncio.run(build_context(uid,"Explain page 1",a,0,True,True,False))
    assert sources and all(s["document_id"]==a for s in sources)
    assert meta["requested_pages"]==[1] and not meta["page_images"]

def test_source_scope_ownership(client,auth):
    a=upload(client,auth,"private.pdf","Beam support reactions.")
    other={"Authorization":"Bearer "+client.post("/api/auth/demo").json()["token"]}
    r=client.post("/api/studio",headers=other,json={"question":"Explain beam equilibrium","document_id":a,"ai_mode":"local"})
    assert r.status_code==404
