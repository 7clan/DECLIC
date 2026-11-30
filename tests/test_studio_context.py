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


def test_automatic_context_escalation_is_subject_independent():
    from app.studio_context import needs_semantic_context
    for title,content,question in [
        ("Mechanics","Force balance on a beam","How are structural reactions distributed?"),
        ("Biology","Water crosses the membrane","Explain osmotic transport mechanisms"),
        ("Circuits","Charge accumulation in a capacitor","Explain the transient response")]:
        rows=[{"document_id":"a","title":title,"page":i,"content":content} for i in range(8)]
        ranked=rank_pages(rows,question)
        assert needs_semantic_context(ranked,question)
        assert not needs_semantic_context(rank_pages(rows,"Explain page 2"),"Explain page 2")
        assert not needs_semantic_context(ranked,question,focus=1)
        assert not needs_semantic_context(rank_pages(rows,content),content)

def test_automatic_context_uses_semantic_only_with_scoped_consent(monkeypatch):
    from app import studio_context
    rows=[{"document_id":"a","title":"Course","page":i,"content":"Water crosses a membrane."} for i in range(8)]
    monkeypatch.setattr(studio_context,"one",lambda *args:{"id":"a","title":"Course","page_count":8})
    monkeypatch.setattr(studio_context,"all_rows",lambda *args:rows)
    calls=[]
    async def sem(rows,question):
        calls.append(question)
        return {("a",7):.9}
    async def planner(*args):raise AssertionError("Automatic search must not trigger an extra AI planning call")
    monkeypatch.setattr(studio_context,"semantic_scores",sem)
    monkeypatch.setattr(studio_context,"requested_context",planner)
    with use_mode("cloud",True):
        sources,meta=asyncio.run(build_context("u","Explain osmotic transport mechanisms","a",automatic_context=True,consent=True))
        assert calls==["Explain osmotic transport mechanisms"]
        assert sources[0]["page"]==7
        assert meta["context_policy"]=="automatic_semantic"
    with use_mode("cloud",False):
        _,meta=asyncio.run(build_context("u","Explain osmotic transport mechanisms","a",automatic_context=True,consent=False))
        assert meta["context_policy"]=="automatic_local"
    assert len(calls)==1
