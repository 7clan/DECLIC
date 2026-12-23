import pytest

from app.local_vlm import describe_page, figure_region, quantities


def test_quantities_compare_units_and_decimal_commas():
    assert quantities("P = 12 kN, q = 2 kN/m, L = 8 m") == {"12 kn", "2 kn/m", "8 m"}
    assert quantities("height 12 cm and 1,5 m") == {"12 cm", "1.5 m"}


def test_vision_is_optional(monkeypatch):
    monkeypatch.delenv("DECLIC_VLM_MODEL", raising=False)
    monkeypatch.delenv("DECLIC_VLM_MMPROJ", raising=False)
    assert describe_page(b"", 0)["status"] == "not_configured"


def test_figure_crop_excludes_page_background():
    fitz = pytest.importorskip("fitz")
    with fitz.open() as doc:
        p = doc.new_page(width=600, height=800)
        shape = p.new_shape()
        shape.draw_rect(p.rect)
        shape.finish(fill=(1, 1, 1))
        shape.commit()
        for a, b in [((100, 300), (500, 300)), ((120, 250), (120, 295)),
                     ((250, 250), (250, 295)), ((400, 250), (400, 295))]:
            p.draw_line(a, b)
        region = figure_region(p)
        assert region and region[1] > 150 and region[3] < 400
