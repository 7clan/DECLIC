"""Local PDF evidence and a bounded, source-grounded beam lesson experiment.

The visual observations use PDF coordinates. They do not establish physical
dimensions or identify components. The beam compiler supports one explicit
statics contract and rejects missing or conflicting inputs.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from .engine import Beam
from .pdf_limits import MAX_PAGES
from .kumo_json import parse_object

NUM = r"\d+(?:[.,]\d+)?"
PATTERNS = {
    "length": rf"(?<!\w)L\s*=\s*({NUM})\s*m\b",
    "position": rf"(?<!\w)a\s*=\s*({NUM})\s*m\b",
    "load": rf"(?<!\w)P\s*=\s*({NUM})\s*kN\b(?!\s*[/·])",
    "udl": rf"(?<!\w)q\s*=\s*({NUM})\s*kN\s*/\s*m\b",
}


def read_pages(data):
    import fitz
    with fitz.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass or not 1 <= len(doc) <= MAX_PAGES:
            raise ValueError(f"Expected an unlocked PDF with at most {MAX_PAGES} pages")
        return [{"page": i, "text": p.get_text(), "size_pt": [p.rect.width, p.rect.height]}
                for i, p in enumerate(doc)]


def page_parameters(page):
    values, evidence = {}, {}
    for key, pattern in PATTERNS.items():
        matches = list(re.finditer(pattern, page["text"]))
        found = {float(m.group(1).replace(",", ".")) for m in matches}
        if len(found) != 1:
            return None
        values[key] = found.pop()
        evidence[key] = {"page": page["page"] + 1, "quote": matches[0].group()}
    try:
        beam = Beam(**values)
    except ValueError:
        return None
    if not beam.validate_equilibrium():
        return None
    return beam, evidence


def prose_parameters(page):
    """Extract one explicitly described full-span beam from a single sentence."""
    text = " ".join(page["text"].split())
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text)
    candidates = []
    for sentence in sentences:
        if not re.search(r"simply\s+supported\s+(?:\w+\s+)?beam", sentence, re.I):
            continue
        length = re.search(rf"\bspan\s+(?:of\s+)?({NUM})\s*m\b", sentence, re.I)
        load = re.search(rf"\bpoint\s+load\s+of\s+({NUM})\s*kN\s+at\s+({NUM})\s*m\s+from\s+the\s+left\s+support\b", sentence, re.I)
        udl = re.search(rf"\b(?:UDL|uniformly\s+distributed\s+load)\s+of\s+({NUM})\s*kN\s*/\s*m\s+over\s+the\s+(?:entire|full)\s+span\b", sentence, re.I)
        if not (length and load and udl):
            continue
        number = lambda value: float(value.replace(",", "."))
        try:
            beam = Beam(length=number(length[1]), position=number(load[2]),
                        load=number(load[1]), udl=number(udl[1]))
        except ValueError:
            continue
        if beam.validate_equilibrium():
            evidence = {k: {"page": page["page"] + 1, "quote": m[0]} for k, m in
                        (("length", length), ("position", load), ("load", load), ("udl", udl))}
            candidates.append((beam, evidence))
    return candidates[0] if len(candidates) == 1 else None


def find_beam(pages, focus=None):
    all_text = " ".join(p["text"] for p in pages).casefold()
    if not re.search(r"\b(?:poutre|beam)\b", all_text):
        raise ValueError("No explicit supported-beam context found")
    candidates = []
    for p in pages:
        if focus is not None and p["page"] != focus:
            continue
        parsed = page_parameters(p) or prose_parameters(p)
        if parsed:
            # Require nearby evidence of the support and loading assumptions.
            context = " ".join(x["text"] for x in pages[max(0, p["page"] - 1):p["page"] + 1])
            supported = re.search(r"simply[\s-]+supported|simplement\s+appuy", context, re.I)
            full_span = re.search(r"q\s*(?:[×*·]\s*)?L\b|over\s+the\s+(?:entire|full)\s+span|(?:uniform|distributed).{0,45}full\s+span|"
                                  r"répartie.{0,45}(?:toute|entière|entier)", context, re.I | re.S)
            partial = re.search(r"partial(?:ly)?\s+(?:uniform|distributed)|over\s+a\s+portion|"
                                r"répartie\s+partielle|sur\s+une\s+partie", context, re.I)
            if supported and full_span and not partial:
                candidates.append((p["page"], *parsed))
    if not candidates:
        raise ValueError("No page has unambiguous L, a, P and q with nearby simply supported and full-span evidence")
    signatures = {(b.length, b.position, b.load, b.udl) for _, b, _ in candidates}
    if len(signatures) > 1:
        raise ValueError("Multiple beam configurations found. Select a source page.")
    return candidates[0]


def visual_evidence(data, page):
    from .local_vision import inspect_page
    raw = inspect_page(data, page)
    result = {key: raw[key] for key in ("page", "size_pt", "native_words", "vector_paths",
            "embedded_images", "native_lines", "native_shapes", "image_boxes",
            "raster_lines", "contours", "intersections", "opencv_status", "ocr_status",
            "limitations")}
    # Nearby text is an observation in page coordinates, not a semantic link.
    boxes = [("image", b) for b in raw["image_boxes"]]
    boxes += [(s["type"], s["bounds"]) for s in raw["native_shapes"]]
    figures = []
    for kind, b in boxes[:20]:
        nearby = []
        for label in raw["labels"]:
            x0, y0, x1, y1 = label["box"]
            if x1 >= b[0] - 20 and x0 <= b[2] + 20 and y1 >= b[1] - 20 and y0 <= b[3] + 20:
                nearby.append(label["text"])
        figures.append({"type": kind, "bounds": b, "nearby_text": nearby[:12]})
    result["observed_figures"] = figures
    result["ocr_text"] = raw["ocr_text"]
    for key in ("rapidocr_lines", "rapidocr_coordinates", "rapidocr_status"):
        if key in raw:
            result[key] = raw[key]
    from .local_vlm import describe_page
    result["vlm"] = describe_page(data, page)
    return result


def select_evidence(text, evidence, model_path):
    """Ask local Kumo to rank source IDs. Its selections cannot change values."""
    hf_base = os.getenv("DECLIC_KUMO_HF_BASE")
    adapter = os.getenv("DECLIC_KUMO_LORA")
    if hf_base or adapter:
        if not hf_base or not adapter:
            return {"status": "failed", "reason": "Incomplete local LoRA configuration", "ids": []}
        keys = list(evidence)
        try:
            r = subprocess.run(
                [sys.executable, "-m", "scripts.kumo_hf_select", "--base", hf_base, "--adapter", adapter],
                input=json.dumps([evidence[k]["quote"] for k in keys]),
                cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=1800)
            if r.returncode:
                raise ValueError("Local LoRA inference failed")
            ids = parse_object(r.stdout)["ids"]
            if not isinstance(ids, list) or any(type(i) is not int or not 1 <= i <= len(keys) for i in ids):
                raise ValueError("Invalid local LoRA source IDs")
            return {"status": "selected", "engine": "transformers_lora",
                    "ids": list(dict.fromkeys(keys[i - 1] for i in ids))}
        except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as exc:
            return {"status": "failed", "reason": type(exc).__name__, "ids": []}
    if not model_path or not Path(model_path).is_file():
        return {"status": "not_configured", "ids": []}
    entries = [{"id": k, "quote": v["quote"]} for k, v in evidence.items()]
    prompt = ("<|im_start|>system\nSelect IDs of source facts needed to explain "
              "a simply supported beam. Return only JSON with an ids array."
              "<|im_end|>\n<|im_start|>user\n" + json.dumps(entries, ensure_ascii=False) +
              "<|im_end|>\n<|im_start|>assistant\n")
    try:
        r = subprocess.run(["llama-completion", "-m", str(model_path), "-ngl", "0",
                            "-t", "2", "-c", "1024", "-n", "80", "--temp", "0",
                            "--no-conversation", "--no-display-prompt", "-p", prompt],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        if r.returncode:
            raise ValueError("Local inference failed")
        obj = parse_object(r.stdout)
        ids = obj.get("ids")
        if set(obj) != {"ids"} or not isinstance(ids, list) or any(
                not isinstance(i, str) or i not in evidence for i in ids):
            raise ValueError("Invalid source IDs")
        return {"status": "selected", "ids": list(dict.fromkeys(ids))}
    except (OSError, ValueError, TypeError, AttributeError, subprocess.TimeoutExpired) as exc:
        return {"status": "failed", "reason": type(exc).__name__, "ids": []}


def right_support_label(text):
    """Use the source's explicit force-balance label when present."""
    match = re.search(r"\bR\s*A\s*\+\s*R\s*([B-Z])\b", text, re.I)
    return match[1].upper() if match else "B"


def beam_steps(beam, lang="en", right_support="B"):
    from .scene3d import geometry
    fr = lang == "fr"
    length, a = beam.length, beam.position
    left, right, point = -length / 2, length / 2, -length / 2 + a

    def obj(kind, **kw):
        return geometry({"kind": kind, **kw})

    base = [obj("box", size=[length, .22, .48], position=[0, 0, 0], color="blue")]
    for x in (left, right):
        base.append(obj("cone", radius=.28, height=.45, position=[x, -.35, 0], color="muted"))
    base.append(obj("arrow", **{"from": [point, 2, 0], "to": [point, .18, 0]},
                    radius=.12, color="orange", label="P"))
    if beam.udl:
        for i in range(1, 9):
            x = left + length * i / 9
            base.append(obj("arrow", **{"from": [x, 1.1, .18], "to": [x, .18, .18]},
                            radius=.06, color="purple"))
    reactions = [
        obj("arrow", **{"from": [left, -1.8, 0], "to": [left, -.15, 0]},
            radius=.1, color="green", label="RA"),
        obj("arrow", **{"from": [right, -1.8, 0], "to": [right, -.15, 0]},
            radius=.1, color="green", label="R" + right_support),
    ]
    def step(title, formula, narration, objects):
        return {"scene": "generated3d", "title": title, "formula": formula,
                "narration": narration, "objects": [], "objects3d": objects}
    return [
        step("Charges" if fr else "Loads", f"L = {length:g} m; a = {a:g} m",
             (f"La charge ponctuelle vaut {beam.load:g} kN. La charge répartie vaut {beam.udl:g} kN/m."
              if fr else f"The point load is {beam.load:g} kN. The distributed load is {beam.udl:g} kN/m."),
             base),
        step("Équilibre" if fr else "Equilibrium",
             f"RA + R{right_support} = P + qL; R{right_support} L = P a + q L²/2",
             ("Les réactions compensent les forces et les moments autour de A." if fr else
              "The reactions balance the forces and the moments about A."), base + reactions),
        step("Résultat" if fr else "Result",
             f"RA = {beam.ra:g} kN; R{right_support} = {beam.rb:g} kN",
             (f"RA vaut {beam.ra:g} kN et R{right_support} vaut {beam.rb:g} kN." if fr else
              f"RA is {beam.ra:g} kN and R{right_support} is {beam.rb:g} kN."), base + reactions),
    ]


def make_lesson(data, focus=None, lang="en", model_path=None, use_kumo=True):
    pages = read_pages(data)
    if focus is not None and not 0 <= focus < len(pages):
        raise ValueError("Source page outside document")
    try:
        page, beam, evidence = find_beam(pages, focus)
    except ValueError as exc:
        page = focus if focus is not None else 0
        return {"status": "needs_review", "reason": str(exc), "page": page + 1,
                "visual_evidence": visual_evidence(data, page),
                "scientific_certification": False}
    visual = visual_evidence(data, page)
    selection = (select_evidence(pages[page]["text"], evidence, model_path) if use_kumo
                 else {"status": "disabled", "ids": []})
    right_support = right_support_label(pages[page]["text"])
    return {"status": "compiled", "visual_mode": "generated3d", "provider": "local beam compiler",
            "model": "Kumo-1.5B" if selection["status"] == "selected" else None,
            "steps": beam_steps(beam, lang, right_support), "evidence": evidence, "page": page + 1,
            "right_support": right_support,
            "visual_evidence": visual, "kumo_selection": selection,
            "equilibrium_validated": True, "scientific_certification": False,
            "notice": "Local educational beam model. Cross-section, arrow sizes and support symbols are illustrative.",
            "assumptions": ["Simply supported beam, vertical point load and uniform load over the full span.",
                            "Visual dimensions other than the span are illustrative."]}
