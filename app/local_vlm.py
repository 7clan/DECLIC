"""Optional local image captioning through llama.cpp's multimodal CLI.

Captions are unverified observations and never supply numeric compiler inputs.
"""
import os
import re
import subprocess
import tempfile
from pathlib import Path

QUANTITY = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*(kN\s*/\s*m|kN|MPa|"
                      r"mm|cm|km|m|kg|N|Pa|degrees?|°)(?!\w)", re.I)


def quantities(text):
    return {n.replace(",", ".") + " " + re.sub(r"\s+", "", unit).casefold()
            for n, unit in QUANTITY.findall(text)}


def figure_region(page):
    """Find a nearby group of vector paths, excluding page backgrounds."""
    w, h = page.rect.width, page.rect.height
    boxes = []
    for drawing in page.get_drawings()[:600]:
        x0, y0, x1, y1 = map(float, drawing["rect"])
        if (x1 - x0) > .95 * w or (y1 - y0) > .8 * h:
            continue
        boxes.append([x0, y0, x1, y1])
    groups = []
    for box in boxes:
        members = [box]
        changed = True
        while changed:
            changed = False
            bounds = [min(b[0] for b in members), min(b[1] for b in members),
                      max(b[2] for b in members), max(b[3] for b in members)]
            for group in groups[:]:
                g = group[0]
                dx = max(bounds[0] - g[2], g[0] - bounds[2], 0)
                dy = max(bounds[1] - g[3], g[1] - bounds[3], 0)
                if dx <= 18 and dy <= 18:
                    members.extend(group[1])
                    groups.remove(group)
                    changed = True
        bounds = [min(b[0] for b in members), min(b[1] for b in members),
                  max(b[2] for b in members), max(b[3] for b in members)]
        groups.append((bounds, members))
    candidates = [(b, m) for b, m in groups if len(m) >= 3 and
                  b[2] - b[0] >= .15 * w and b[3] - b[1] >= 8]
    if not candidates:
        return None
    b, _ = max(candidates, key=lambda item: len(item[1]))
    return [max(0, b[0] - 40), max(0, b[1] - 40),
            min(w, b[2] + 40), min(h, b[3] + 40)]


def describe_page(data, page):
    model = os.getenv("DECLIC_VLM_MODEL", "")
    projector = os.getenv("DECLIC_VLM_MMPROJ", "")
    if not model and not projector:
        return {"status": "not_configured"}
    if not Path(model).is_file() or not Path(projector).is_file():
        return {"status": "missing_files"}
    import fitz
    try:
        with tempfile.TemporaryDirectory(prefix="declic-vlm-") as tmp:
            image = Path(tmp) / "page.png"
            with fitz.open(stream=data, filetype="pdf") as doc:
                p = doc[page]
                region = figure_region(p)
                clip = fitz.Rect(region) if region else p.rect
                scale = min(3.0, 1280 / max(clip.width, clip.height))
                p.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, alpha=False).save(image)
                source_quantities = quantities(p.get_text())
            prompt = ("Describe only the visible diagram. Identify lines, arrows, supports "
                      "and readable labels. If a label is unclear, say so. "
                      "Do not infer dimensions or solve the problem.")
            result = subprocess.run([
                "llama-mtmd-cli", "-m", model, "--mmproj", projector, "--image", str(image),
                "-ngl", "0", "--no-mmproj-offload", "-t", "2", "-c", "2048",
                "-n", "100", "--temp", "0", "-p", prompt],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=240)
            if result.returncode:
                return {"status": "failed", "reason": "multimodal_cli_error"}
            text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", result.stdout).strip()
            text = re.sub(r"\s*Assistant:\s*$", "", text).strip()
            unmatched = sorted(quantities(text) - source_quantities)
            return {"status": "observed" if text else "empty", "caption": text[:2000],
                    "verified": False, "model": "SmolVLM-500M-Instruct",
                    "unmatched_quantities": unmatched, "caption_displayable": not unmatched,
                    "region_pt": region, "input": "figure_crop" if region else "full_page"}
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return {"status": "failed", "reason": type(exc).__name__}
