import asyncio
import fitz
from app.local_vision import inspect_page,needs_cloud
from app.providers import use_mode
from test_api import client,auth
from test_course_lab import upload

def test_geometry_features():
    with fitz.open() as pdf:
        p=pdf.new_page()
        p.draw_line((50,100),(350,100))
        p.draw_line((200,50),(200,150))
        p.draw_rect((50,170,100,230))
        p.insert_text((80,80),"Illustrative diagram")
        data=pdf.tobytes()
    r=inspect_page(data,0)
    assert r["vector_paths"]>=3 and len(r["native_lines"])>=2
    assert [200.0,100.0] in r["intersections"]
    assert r["opencv_status"]=="ok" and r["raster_lines"]
    assert needs_cloud(r,"Explain the diagram")[0]

def test_local_mode_does_not_use_cloud(client,auth,monkeypatch):
    from app import studio_context
    did=upload(client,auth,"diagram.pdf","This is a diagram for a local visual inspection.")
    async def forbidden(*args,**kw):raise AssertionError("Cloud vision invoked in local mode")
    monkeypatch.setattr(studio_context,"analyze_page_image",forbidden)
    r=client.post("/api/studio/visual-inspect",headers=auth,json={"document_id":did,"page":0,"visual_mode":"local","ai_mode":"cloud","page_images":True,"consent_external":True})
    assert r.status_code==200,r.text
    assert r.json()["visual"]["used"]==["local_cv"]
    assert r.json()["visual"]["cloud"] is None

def test_hybrid_consent_and_cloud_failure_fallback(client,auth,monkeypatch):
    from app import studio_context
    did=upload(client,auth,"diagram.pdf","Illustrative diagram with a labelled graph.")
    calls=[]
    async def unavailable(*args):calls.append(True);return None
    monkeypatch.setattr(studio_context,"analyze_page_image",unavailable)
    payload={"document_id":did,"page":0,"visual_mode":"auto","question":"Explain diagram","ai_mode":"cloud","consent_external":True}
    r=client.post("/api/studio/visual-inspect",headers=auth,json={**payload,"page_images":False})
    assert r.status_code==200 and not calls and r.json()["visual"]["used"]==["local_cv"]
    r=client.post("/api/studio/visual-inspect",headers=auth,json={**payload,"page_images":True,"visual_mode":"cloud"})
    assert r.status_code==200 and len(calls)==1 and r.json()["visual"]["used"]==["local_cv"]


def test_private_page_vision_reuse_and_fresh_retry(client,auth,monkeypatch):
    from app import studio_context
    did=upload(client,auth,"cached.pdf","Source figure in a PDF.")
    calls=[]
    async def live(*args):
        calls.append(True)
        return {"provider":"fixture","model":"fixture","description":"Original visual observations"}
    monkeypatch.setattr(studio_context,"analyze_page_image",live)
    payload={"document_id":did,"page":0,"visual_mode":"cloud","ai_mode":"cloud","consent_external":True,"page_images":True}
    first=client.post("/api/studio/visual-inspect",headers=auth,json=payload).json()
    second=client.post("/api/studio/visual-inspect",headers=auth,json={**payload,"question":"A different question"}).json()
    assert len(calls)==1 and not first["visual"]["cloud"]["cached"] and second["visual"]["cloud"]["cached"]
    local=client.post("/api/studio/visual-inspect",headers=auth,json={**payload,"visual_mode":"local"}).json()
    assert local["visual"]["cloud"] is None and len(calls)==1
    denied=client.post("/api/studio/visual-inspect",headers=auth,json={**payload,"page_images":False}).json()
    assert denied["visual"]["cloud"] is None
    fresh=client.post("/api/studio/visual-inspect",headers=auth,json={**payload,"fresh":True}).json()
    assert len(calls)==2 and not fresh["visual"]["cloud"]["cached"]
