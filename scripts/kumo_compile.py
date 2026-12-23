"""Propose and compile a text or text-layer PDF scene with local Kumo."""
import argparse
import json
from pathlib import Path

from app.ai_declic_controller import train, load
from app.kumo_source import interpret, compile_records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--controller", default=Path("kumo-results/controller.npz"), type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--executable", default="llama-completion")
    parser.add_argument("--timeout", default=300, type=int)
    args = parser.parse_args()
    if args.source.suffix.lower() == ".pdf":
        import fitz  # PyMuPDF, included in DÉCLIC requirements
        with fitz.open(args.source) as doc:
            source = "\n".join(page.get_text() for page in doc)
    else:
        source = args.source.read_text(encoding="utf-8")
    records, elapsed = interpret(source, args.model, args.executable, args.timeout)
    if not args.controller.exists():
        train(args.controller)
    result = compile_records(records, load(args.controller))
    result["kumo_inference_seconds"] = elapsed
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print("Compiled scene:", args.output)


if __name__ == "__main__":
    main()
