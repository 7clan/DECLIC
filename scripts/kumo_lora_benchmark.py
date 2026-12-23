"""Test the saved local LoRA adapter on one synthetic held-out selection."""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from scripts.train_kumo_lora import examples
from app.kumo_json import parse_object


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--adapter", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    lines, expected = examples()[1][0]
    start = time.perf_counter()
    report = {"case": "synthetic held-out line selection 1", "expected_ids": expected}
    try:
        r = subprocess.run([sys.executable, "-m", "scripts.kumo_hf_select",
                            "--base", args.base, "--adapter", args.adapter],
                           input=json.dumps(lines), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=1800)
        report["returncode"] = r.returncode
        report["output"] = r.stdout.strip()[:1000]
        try:
            ids = parse_object(r.stdout)["ids"]
        except (ValueError, KeyError, TypeError):
            ids = None
        report["exact_match"] = r.returncode == 0 and ids == expected
        report["predicted_ids"] = ids
        if r.returncode:
            report["error"] = r.stderr[-1000:]
    except subprocess.TimeoutExpired:
        report.update({"exact_match": False, "error": "timeout"})
    report["seconds"] = round(time.perf_counter() - start, 2)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
