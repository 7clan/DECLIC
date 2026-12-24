"""Build and verify leakage-resistant training data for DÉCLIC's separate student model.

Kumo is the optional teacher/proposer. Deterministic statics is the authority:
no teacher-proposed numeric answer enters a dataset unless it matches the oracle.
"""
from __future__ import annotations
import argparse, json, math, random, re, subprocess
from pathlib import Path

SCHEMA_VERSION = "kumo-beam-sft-v1"
SYSTEM = ("You are a careful statics tutor. Solve only the stated simply supported beam. "
          "Return one JSON object with ra_kN, rb_kN, total_load_kN and checks. "
          "Do not invent dimensions or loads.")


def solve(length: float, position: float, point_load: float, udl: float) -> dict:
    vals = (length, position, point_load, udl)
    if not all(math.isfinite(x) for x in vals):
        raise ValueError("All inputs must be finite")
    if length <= 0 or not 0 < position < length or point_load < 0 or udl < 0:
        raise ValueError("Invalid beam geometry or load")
    rb = point_load * position / length + udl * length / 2
    ra = point_load + udl * length - rb
    total = point_load + udl * length
    force_residual = ra + rb - total
    moment_residual = rb * length - point_load * position - udl * length**2 / 2
    if abs(force_residual) > 1e-8 or abs(moment_residual) > 1e-8:
        raise ArithmeticError("Oracle equilibrium check failed")
    return {"ra_kN": round(ra, 6), "rb_kN": round(rb, 6),
            "total_load_kN": round(total, 6),
            "checks": {"sum_fy_kN": round(force_residual, 9),
                       "sum_ma_kNm": round(moment_residual, 9)}}


def teacher_candidate(prompt: str, model: str, executable: str, timeout: int) -> tuple[dict | None, str]:
    """Ask local Kumo for a draft answer; caller must verify it against the oracle."""
    request = (prompt + "\n\nReturn JSON only: {\"ra_kN\": number, \"rb_kN\": number, "
               "\"total_load_kN\": number}. Do not include markdown.")
    try:
        run = subprocess.run([executable, "-m", model, "-ngl", "0", "-t", "2", "-c", "1024",
                              "-n", "120", "--temp", "0", "--no-conversation",
                              "--no-display-prompt", "-p", request],
                             capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=timeout)
        if run.returncode:
            return None, "inference_failed"
        match = re.search(r"\{.*?\}", run.stdout, re.S)
        if not match:
            return None, "invalid_json"
        obj = json.loads(match.group())
        if not isinstance(obj, dict) or any(type(obj.get(k)) not in (int, float)
                for k in ("ra_kN", "rb_kN", "total_load_kN")):
            return None, "invalid_schema"
        return obj, "candidate_received"
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None, "inference_error"


def make_case(i: int, rng: random.Random, split: str, teacher_model: str | None = None,
              teacher_executable: str = "llama-completion", teacher_timeout: int = 120) -> dict:
    length = rng.choice([5, 6, 7.5, 8, 9, 10, 12, 14])
    position = round(length * rng.uniform(.12, .88), 3)
    point = round(rng.uniform(2, 42), 2)
    udl = rng.choice([0.0, round(rng.uniform(.2, 5), 2)])
    answer = solve(length, position, point, udl)
    wording = rng.choice([
        "A simply supported beam has span {L} m. A downward point load of {P} kN acts {a} m from the left support; a full-span UDL is {q} kN/m.",
        "For a simply supported beam, L={L} m, P={P} kN at a={a} m from A, and uniform load q={q} kN/m across the entire span.",
        "Find the vertical reactions for a simply supported beam of length {L} m with point load {P} kN at {a} m from the left and UDL {q} kN/m over all of L."
    ])
    problem = wording.format(L=f"{length:g}", P=f"{point:g}", a=f"{position:g}", q=f"{udl:g}")
    completion = json.dumps(answer, sort_keys=True, separators=(",", ":"))
    teacher_review = {"status": "not_configured", "accepted": False}
    if teacher_model:
        candidate, status = teacher_candidate(SYSTEM + "\n\nProblem: " + problem,
                                              teacher_model, teacher_executable, teacher_timeout)
        accepted = bool(candidate) and all(abs(float(candidate[k]) - answer[k]) <= .02
                    for k in ("ra_kN", "rb_kN", "total_load_kN"))
        teacher_review = {"status": "accepted" if accepted else status if candidate is None else "rejected_by_oracle",
                          "accepted": accepted, "candidate": candidate}
    return {"schema": SCHEMA_VERSION, "case_id": f"{split}-{i:05d}", "split": split,
            "prompt": SYSTEM + "\n\nProblem: " + problem,
            "completion": completion,
            "inputs": {"length_m": length, "position_m": position,
                       "point_load_kN": point, "udl_kN_per_m": udl},
            "expected": answer, "provenance": "deterministic_verified_oracle",
            "teacher_review": teacher_review,
            "verification": {"equilibrium": True, "teacher_numeric_output_used": False}}


def build(out: Path, train_n=240, validation_n=40, holdout_n=80, seed=20261224,
          teacher_model: str | None = None, teacher_executable: str = "llama-completion",
          teacher_timeout: int = 120, teacher_limit: int = 8):
    if min(train_n, validation_n, holdout_n) < 1:
        raise ValueError("Every split must contain at least one case")
    if teacher_limit < 0 or teacher_timeout < 1:
        raise ValueError("Teacher limit must be nonnegative and timeout must be positive")
    rng = random.Random(seed)
    for split, count in (("train", train_n), ("validation", validation_n), ("holdout", holdout_n)):
        rows = [make_case(i, rng, split, teacher_model if split == "train" and i < teacher_limit else None,
                          teacher_executable, teacher_timeout) for i in range(count)]
        path = out / f"{split}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    return validate(out)


def read_split(path: Path) -> list[dict]:
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_no}: invalid JSON") from exc
    return rows


def validate(out: Path) -> dict:
    splits = {name: read_split(out / f"{name}.jsonl") for name in ("train", "validation", "holdout")}
    seen_ids, seen_inputs, counts = set(), set(), {}
    for name, rows in splits.items():
        if not rows:
            raise ValueError(f"Empty {name} split")
        counts[name] = len(rows)
        for row in rows:
            if row.get("schema") != SCHEMA_VERSION or row.get("split") != name:
                raise ValueError(f"Schema/split mismatch in {name}")
            if row.get("case_id") in seen_ids:
                raise ValueError("Duplicate case_id across splits")
            seen_ids.add(row["case_id"])
            inp = row["inputs"]
            signature = tuple(inp[k] for k in ("length_m", "position_m", "point_load_kN", "udl_kN_per_m"))
            if signature in seen_inputs:
                raise ValueError("Identical numeric case leaked across splits")
            seen_inputs.add(signature)
            expected = solve(*signature)
            if row.get("expected") != expected or json.loads(row["completion"]) != expected:
                raise ValueError(f"Oracle mismatch: {row['case_id']}")
            if row.get("provenance") != "deterministic_verified_oracle" or not row.get("verification", {}).get("equilibrium"):
                raise ValueError("Unverified training record")
            teacher = row.get("teacher_review", {"status": "not_configured", "accepted": False})
            if not isinstance(teacher, dict):
                raise ValueError("Invalid Kumo teacher audit record")
            candidate = teacher.get("candidate")
            accepted = isinstance(candidate, dict) and all(type(candidate.get(k)) in (int, float) and
                abs(float(candidate[k]) - expected[k]) <= .02
                for k in ("ra_kN", "rb_kN", "total_load_kN"))
            if teacher.get("accepted") is True and not accepted:
                raise ValueError("Kumo teacher acceptance does not match oracle")
            if name != "train" and teacher.get("status") != "not_configured":
                raise ValueError("Kumo teacher must not inspect validation or holdout splits")
    teacher_rows = [row.get("teacher_review", {}) for rows in splits.values() for row in rows]
    return {"schema": SCHEMA_VERSION, "counts": counts,
            "unique_cases": len(seen_ids), "cross_split_numeric_leakage": False,
            "all_labels_match_oracle": True, "all_equilibrium_checks_pass": True,
            "kumo_teacher_candidates": sum(x.get("status") != "not_configured" for x in teacher_rows),
            "kumo_teacher_accepted": sum(x.get("accepted") is True for x in teacher_rows),
            "kumo_teacher_rejected_or_failed": sum(x.get("status") not in ("not_configured", "accepted") for x in teacher_rows)}


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build"); b.add_argument("--out", type=Path, default=Path("kumo-student-data"))
    b.add_argument("--train", type=int, default=240); b.add_argument("--validation", type=int, default=40)
    b.add_argument("--holdout", type=int, default=80); b.add_argument("--seed", type=int, default=20261224)
    b.add_argument("--teacher-model", help="Optional local Kumo GGUF path; draft answers are oracle-checked")
    b.add_argument("--teacher-executable", default="llama-completion"); b.add_argument("--teacher-timeout", type=int, default=120)
    b.add_argument("--teacher-limit", type=int, default=8, help="Maximum training examples sent to Kumo; validation/holdout are never sent")
    v = sub.add_parser("validate"); v.add_argument("--data", type=Path, default=Path("kumo-student-data"))
    args = p.parse_args()
    report = build(args.out, args.train, args.validation, args.holdout, args.seed, args.teacher_model,
                   args.teacher_executable, args.teacher_timeout, args.teacher_limit) if args.command == "build" else validate(args.data)
    print(json.dumps(report, indent=2))

if __name__ == "__main__": main()
