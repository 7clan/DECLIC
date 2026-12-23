import pytest

fitz = pytest.importorskip("fitz")
from app.kumo_lessons import make_lesson


def pdf(text):
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((50, 60), text, fontsize=10)
        return doc.tobytes()


def test_pdf_to_grounded_lesson():
    result = make_lesson(pdf("Simply supported beam. RA + RB = P + qL. L = 8 m, a = 2 m, P = 12 kN, q = 2 kN/m."))
    assert result["status"] == "compiled"
    assert result["equilibrium_validated"]
    assert result["steps"][-1]["formula"] == "RA = 17 kN; RB = 11 kN"
    assert result["visual_evidence"]["native_words"] > 0
    assert result["kumo_selection"]["status"] == "not_configured"


def test_unrelated_pdf_requires_review():
    result = make_lesson(pdf("A lesson on the cardiac cycle."))
    assert result["status"] == "needs_review"
    assert "steps" not in result


def test_long_textbook_and_disabled_model(monkeypatch):
    monkeypatch.setenv("DECLIC_KUMO_HF_BASE", "configured")
    with fitz.open() as doc:
        for _ in range(120):
            doc.new_page()
        doc.new_page().insert_text((50, 60),
            "Simply supported beam. RA + RB = P + qL. L = 8 m, a = 2 m, P = 12 kN, q = 2 kN/m.")
        data = doc.tobytes()
    result = make_lesson(data, focus=120, use_kumo=False)
    assert result["status"] == "compiled"
    assert result["kumo_selection"]["status"] == "disabled"
