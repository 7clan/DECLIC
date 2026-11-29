import io,json
from PIL import Image
from test_api import client,auth
from test_course_lab import upload
from app.vision_ocr import normalize_image,parse_ocr

def test_vision_format_preserves_equations_and_uncertainty():
    s=io.BytesIO();Image.new("RGB",(100,80),"white").save(s,format="PNG")
    assert normalize_image(s.getvalue()).startswith(b"\x89PNG")
    eq=r"$\int_0^1 x^2\,dx$"
    x=parse_ocr(json.dumps({"text":eq,"uncertain":["upper limit"]}))
    assert x["text"]==eq and x["requires_review"] and x["uncertain"]==["upper limit"]

def test_confirmed_transcription_keeps_original_and_access_control(client,auth,monkeypatch):
    from app import vision_ocr
    from app.storage import one
    did=upload(client,auth,"equations.pdf","Original equation text.")
    async def fake(data,lang,ai_mode,consent):
        assert data.startswith(b"\x89PNG")
        return {"text":"Corrected x^2","uncertain":[],"requires_review":True,"provider":"test","model":"fixture"}
    monkeypatch.setattr(vision_ocr,"transcribe_visual",fake)
    r=client.post(f"/api/vision-ocr/{did}/0",headers=auth,json={"ai_mode":"local"})
    assert r.status_code==200,r.text
    assert "Original" in client.get(f"/api/documents/{did}/pages/0/text",headers=auth).json()["content"]
    r=client.put(f"/api/vision-ocr/{did}/0/confirm",headers=auth,json={"text":"Corrected x^2"})
    assert r.status_code==200,r.text
    assert "Original" in one("SELECT content FROM original_page_text WHERE document_id=? AND page=0",(did,))["content"]
    assert client.get(f"/api/documents/{did}/pages/0/text",headers=auth).json()["method"]=="reviewed_vision"
    other={"Authorization":"Bearer "+client.post("/api/auth/demo").json()["token"]}
    assert client.put(f"/api/vision-ocr/{did}/0/confirm",headers=other,json={"text":"Unauthorized"}).status_code==404

def test_vision_accepts_plain_text_and_alternate_fields():
    assert parse_ocr("x² + 1 = 5")["text"]=="x² + 1 = 5"
    assert parse_ocr(json.dumps({"transcription":"x²"}))["text"]=="x²"
