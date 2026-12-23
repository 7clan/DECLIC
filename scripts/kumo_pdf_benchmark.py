"""Run the local PDF lesson compiler and write a reproducible, compact report."""
import argparse
import hashlib
import json
import time
from pathlib import Path

from app.kumo_lessons import make_lesson


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--page", type=int, help="One-based source page")
    parser.add_argument("--model", help="Local GGUF path for advisory Kumo selection")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--include-caption", action="store_true",
                        help="Include the unverified local vision caption in the report")
    parser.add_argument("--expect-ra", type=float)
    parser.add_argument("--expect-rb", type=float)
    args = parser.parse_args()
    if args.page is not None and args.page < 1:
        parser.error("--page must be at least 1")
    data = args.pdf.read_bytes()
    start = time.perf_counter()
    result = make_lesson(data, None if args.page is None else args.page - 1,
                         model_path=args.model)
    visual = result.get("visual_evidence", {})
    report = {
        "file": args.pdf.name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "status": result["status"],
        "page": result["page"],
        "seconds": round(time.perf_counter() - start, 3),
        "reason": result.get("reason"),
        "evidence": result.get("evidence"),
        "kumo_selection": result.get("kumo_selection"),
        "equilibrium_validated": result.get("equilibrium_validated", False),
        "visual": {k: visual.get(k) for k in ("native_words", "vector_paths",
                    "embedded_images", "opencv_status", "ocr_status")},
        "steps": [{k: s[k] for k in ("title", "formula")} for s in result.get("steps", [])],
        "scientific_certification": False,
        "assumptions": result.get("assumptions", []),
    }
    report["visual"]["ocr_characters"] = len(visual.get("ocr_text", ""))
    report["visual"]["raster_lines"] = len(visual.get("raster_lines", []))
    report["visual"]["vlm_status"] = visual.get("vlm", {}).get("status")
    report["visual"]["vlm_input"] = visual.get("vlm", {}).get("input")
    report["visual"]["vlm_caption_displayable"] = visual.get("vlm", {}).get("caption_displayable")
    if args.include_caption:
        report["visual"]["vlm_caption_unverified"] = visual.get("vlm", {}).get("caption")
    ok = True
    if args.expect_ra is not None or args.expect_rb is not None:
        from app.kumo_lessons import find_beam, read_pages
        try:
            _, beam, _ = find_beam(read_pages(data), None if args.page is None else args.page - 1)
            checks = {name: abs(actual - expected) < 1e-6 for name, actual, expected in
                      (("ra", beam.ra, args.expect_ra), ("rb", beam.rb, args.expect_rb))
                      if expected is not None}
        except ValueError:
            checks = {"compiled": False}
        report["expected_reaction_checks"] = checks
        ok = all(checks.values()) and result["status"] == "compiled"
    text = json.dumps(report, indent=2, ensure_ascii=False)
    print(text)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
