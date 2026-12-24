"""Kumo teacher protocol: structured worked lessons with an independent audit.

Teacher proposals are untrusted. This module can certify numeric derivation fields
against the deterministic beam oracle; it cannot certify free-form explanation
quality. No teacher explanation is promoted into student SFT without human review.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path
from typing import Any


STEP_FORMULAS = {
    "total_load": "P + q*L",
    "moment_about_left": "P*a + q*L^2/2",
    "right_reaction": "moment_about_left/L",
    "left_reaction": "total_load - right_reaction",
}


def teacher_prompt(problem: str) -> str:
    steps = [
        {"id": key, "formula": formula, "value": "number", "unit": unit}
        for (key, formula, unit) in [
            ("total_load", STEP_FORMULAS["total_load"], "kN"),
            ("moment_about_left", STEP_FORMULAS["moment_about_left"], "kN*m"),
            ("right_reaction", STEP_FORMULAS["right_reaction"], "kN"),
            ("left_reaction", STEP_FORMULAS["left_reaction"], "kN"),
        ]
    ]
    schema = {
        "answer": {"ra_kN": "number", "rb_kN": "number", "total_load_kN": "number"},
        "steps": steps,
        "explanation": "A concise worked explanation in plain language.",
        "assumptions": ["List only assumptions supported by the problem."],
    }
    return (
        "You are Kumo, a statics teacher. Solve only the stated simply supported beam. "
        "Use the exact four derivation step IDs and formulas shown below. "
        "Return one JSON object only; do not use markdown or add other keys. "
        "The values must be numeric, not strings. Do not invent loads or dimensions.\n\n"
        f"Problem: {problem}\n\nRequired JSON shape:\n"
        + json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
    )


def parse_json_object(text: str) -> dict[str, Any] | None:
    decoder = json.JSONDecoder()
    for start, char in enumerate(text):
        if char != "{":
            continue
        try:
            value, _ = decoder.raw_decode(text[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def audit_teacher_lesson(candidate: Any, inputs: dict, expected: dict, tolerance: float = 0.02) -> dict:
    """Audit numeric labels and named derivation steps; never certify prose semantics."""
    findings: list[dict] = []
    if not isinstance(candidate, dict):
        return {"status": "rejected_invalid_schema", "numeric_audit_pass": False,
                "explanation_review": "not_available", "approved_for_sft": False,
                "findings": [{"code": "not_an_object"}]}
    answer = candidate.get("answer")
    required = ("ra_kN", "rb_kN", "total_load_kN")
    if not isinstance(answer, dict) or any(type(answer.get(k)) not in (int, float)
            or not math.isfinite(float(answer[k])) for k in required):
        findings.append({"code": "invalid_answer_schema"})
    else:
        for key in required:
            if abs(float(answer[key]) - float(expected[key])) > tolerance:
                findings.append({"code": "answer_mismatch", "field": key,
                                 "expected": expected[key], "actual": answer[key]})

    length = float(inputs["length_m"])
    position = float(inputs["position_m"])
    point = float(inputs["point_load_kN"])
    udl = float(inputs["udl_kN_per_m"])
    expected_steps = {
        "total_load": (point + udl * length, "kN"),
        "moment_about_left": (point * position + udl * length**2 / 2, "kN*m"),
        "right_reaction": (float(expected["rb_kN"]), "kN"),
        "left_reaction": (float(expected["ra_kN"]), "kN"),
    }
    steps = candidate.get("steps")
    if not isinstance(steps, list):
        findings.append({"code": "missing_steps"})
        steps = []
    by_id = {}
    for step in steps:
        if not isinstance(step, dict) or not isinstance(step.get("id"), str):
            findings.append({"code": "invalid_step_schema"})
            continue
        if step["id"] in by_id:
            findings.append({"code": "duplicate_step", "step": step["id"]})
        by_id[step["id"]] = step
    if set(by_id) != set(STEP_FORMULAS):
        findings.append({"code": "step_set_mismatch",
                         "missing": sorted(set(STEP_FORMULAS) - set(by_id)),
                         "extra": sorted(set(by_id) - set(STEP_FORMULAS))})
    for step_id, formula in STEP_FORMULAS.items():
        step = by_id.get(step_id)
        if not step:
            continue
        if step.get("formula") != formula:
            findings.append({"code": "formula_mismatch", "step": step_id,
                             "expected": formula, "actual": step.get("formula")})
        value = step.get("value")
        if type(value) not in (int, float) or not math.isfinite(float(value)):
            findings.append({"code": "invalid_step_value", "step": step_id})
        elif abs(float(value) - expected_steps[step_id][0]) > tolerance:
            findings.append({"code": "step_value_mismatch", "step": step_id,
                             "expected": expected_steps[step_id][0], "actual": value})
        if step.get("unit") != expected_steps[step_id][1]:
            findings.append({"code": "unit_mismatch", "step": step_id,
                             "expected": expected_steps[step_id][1], "actual": step.get("unit")})

    explanation = candidate.get("explanation")
    if not isinstance(explanation, str) or not explanation.strip():
        findings.append({"code": "missing_explanation"})
    assumptions = candidate.get("assumptions")
    if not isinstance(assumptions, list) or any(not isinstance(x, str) for x in assumptions):
        findings.append({"code": "invalid_assumptions"})

    passed = not findings
    return {
        "status": "numeric_derivation_passed_pending_expert_review" if passed else "rejected_by_audit",
        "numeric_audit_pass": passed,
        "explanation_review": "pending_human_review" if passed else "not_approved",
        "approved_for_sft": False,
        "findings": findings,
        "checked_steps": sorted(set(by_id) & set(STEP_FORMULAS)),
        "teacher_explanation": explanation if isinstance(explanation, str) else None,
        "assumptions": assumptions if isinstance(assumptions, list) else [],
    }


def propose_lesson(case: dict, model_path: str, executable: str = "llama-completion",
                   timeout: int = 180) -> dict:
    """Run local Kumo once and return an audited proposal, never an SFT approval."""
    prompt = teacher_prompt(case["prompt"])
    try:
        run = subprocess.run(
            [executable, "-m", model_path, "-ngl", "0", "-t", "2", "-c", "2048",
             "-n", "700", "--temp", "0", "--no-conversation",
             "--no-display-prompt", "-p", prompt],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired:
        return {"status": "teacher_timeout", "numeric_audit_pass": False,
                "approved_for_sft": False, "candidate": None}
    except OSError:
        return {"status": "teacher_unavailable", "numeric_audit_pass": False,
                "approved_for_sft": False, "candidate": None}
    if run.returncode != 0:
        return {"status": "teacher_inference_failed", "numeric_audit_pass": False,
                "approved_for_sft": False, "candidate": None,
                "stderr_excerpt": run.stderr[-1000:]}
    candidate = parse_json_object(run.stdout)
    if candidate is None:
        return {"status": "teacher_invalid_json", "numeric_audit_pass": False,
                "approved_for_sft": False, "candidate": None,
                "stdout_excerpt": run.stdout[-1000:]}
    from scripts.kumo_student_data import solve
    expected = solve(case["inputs"]["length_m"], case["inputs"]["position_m"],
                     case["inputs"]["point_load_kN"], case["inputs"]["udl_kN_per_m"])
    audit = audit_teacher_lesson(candidate, case["inputs"], expected)
    return {**audit, "candidate": candidate}


def collect_train_lessons(data_dir: Path, model_path: str, limit: int = 8,
                          executable: str = "llama-completion", timeout: int = 180,
                          output: Path | None = None) -> dict:
    """Collect review-only Kumo proposals from TRAIN rows; never opens validation/holdout."""
    from scripts.kumo_student_data import read_split
    if limit < 0 or timeout < 1:
        raise ValueError("limit must be nonnegative and timeout positive")
    rows = read_split(data_dir / "train.jsonl")
    selected = rows[:limit]
    records = []
    for row in selected:
        record = propose_lesson(row, model_path, executable, timeout)
        records.append({
            "case_id": row["case_id"],
            "split": "train",
            "inputs": row["inputs"],
            "teacher_review": record,
            "training_use": "blocked_pending_expert_review",
        })
    destination = output or (data_dir / "teacher-lessons-review.jsonl")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\\n" for row in records),
        encoding="utf-8",
    )
    return {
        "source_split": "train",
        "examples_requested": limit,
        "examples_processed": len(records),
        "numeric_derivations_passed": sum(x["teacher_review"].get("numeric_audit_pass") is True for x in records),
        "human_explanation_review_required": sum(x["teacher_review"].get("explanation_review") == "pending_human_review" for x in records),
        "approved_for_sft": 0,
        "output": str(destination),
    }


def main():
    parser = argparse.ArgumentParser(description="Collect review-only Kumo worked lessons from training examples.")
    parser.add_argument("--data", type=Path, default=Path("kumo-student-data"))
    parser.add_argument("--model", required=True, help="Local Kumo GGUF model path")
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--executable", default="llama-completion")
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    print(json.dumps(collect_train_lessons(args.data, args.model, args.limit,
        args.executable, args.timeout, args.out), indent=2))


if __name__ == "__main__":
    main()
