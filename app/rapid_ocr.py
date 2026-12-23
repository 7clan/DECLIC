"""Optional, fully local OCR for PDF page observations."""
from functools import lru_cache


@lru_cache(maxsize=1)
def engine():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=2)


def recognize(png):
    """Return text and page-relative observations from a rendered PNG."""
    result, _ = engine()(png)
    if not result:
        return "", []
    lines = []
    for polygon, text, score in result[:80]:
        if float(score) < 0.5:
            continue
        lines.append({"text": str(text)[:160], "confidence": round(float(score), 3),
                      "pixel_polygon": [[round(float(x), 1), round(float(y), 1)]
                                        for x, y in polygon]})
    return "\n".join(line["text"] for line in lines)[:2400], lines
