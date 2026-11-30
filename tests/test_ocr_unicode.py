import pytest
from app.ocr import corrupt_text,ocr_language,extract_pages

@pytest.mark.parametrize("text",["الخوازيق الخرسانية المحفورة\nإنزال قفص حديد التسليح","Les fondations profondes\nConcrete piles","中文測試 日本語 한국어","ᐃᓄᒃᑎᑐᑦ","Հայերեն"])
def test_legitimate_unicode_is_not_misclassified(text):
    assert not corrupt_text(text)

def test_invalid_encoding_controls_and_replacement_characters():
    assert corrupt_text("ᓕՕ\x03ՠᓌᓩ\x03ᒄᒩᒤᒞᓕՕ "*50)
    assert corrupt_text("�"*30)
    assert not corrupt_text("a\tb\nc\r")

def test_corrupted_native_layer_does_not_leak_on_ocr_failure(monkeypatch):
    import app.ocr as ocr
    class Page:
        def get_text(self):return "ᓕՕ\x03ՠᓌᓩ\x03"*100
        def get_images(self,**kwargs):return []
    class Pdf:
        def __enter__(self):return [Page()]
        def __exit__(self,*args):pass
    monkeypatch.setattr(ocr.fitz,"open",lambda **kwargs:Pdf())
    monkeypatch.setattr(ocr.shutil,"which",lambda _:None)
    assert extract_pages(b"test")==([(0,"")],[(0,"ocr_unavailable")])

def test_installed_arabic_language_and_explicit_override(monkeypatch):
    import app.ocr as ocr
    monkeypatch.delenv("DECLIC_OCR_LANG",raising=False)
    monkeypatch.setattr(ocr,"installed_ocr_languages",lambda _:{"ara","eng"})
    assert ocr_language("tesseract")=="ara+eng"
    monkeypatch.setenv("DECLIC_OCR_LANG","fra")
    assert ocr_language("tesseract")=="fra"
