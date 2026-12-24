import json
from pathlib import Path
from scripts.kumo_teacher_protocol import (
    STEP_FORMULAS, audit_teacher_lesson, collect_train_lessons, parse_json_object, teacher_prompt,
)


def inputs():
    return {"length_m": 8.0, "position_m": 2.0, "point_load_kN": 12.0, "udl_kN_per_m": 2.0}


def expected():
    return {"ra_kN": 17.0, "rb_kN": 11.0, "total_load_kN": 28.0,
            "checks": {"sum_fy_kN": 0.0, "sum_ma_kNm": 0.0}}


def lesson():
    return {
        "answer": {"ra_kN": 17, "rb_kN": 11, "total_load_kN": 28},
        "steps": [
            {"id": "total_load", "formula": "P + q*L", "value": 28, "unit": "kN"},
            {"id": "moment_about_left", "formula": "P*a + q*L^2/2", "value": 112, "unit": "kN*m"},
            {"id": "right_reaction", "formula": "moment_about_left/L", "value": 11, "unit": "kN"},
            {"id": "left_reaction", "formula": "total_load - right_reaction", "value": 17, "unit": "kN"},
        ],
        "explanation": "First combine the full-span load and point load. Then take moments about the left support to find the right reaction. Use vertical force balance to find the left reaction.",
        "assumptions": ["The beam is simply supported.", "The UDL covers the full span."],
    }


def test_valid_teacher_derivation_is_audited_but_not_auto_approved_for_sft():
    report = audit_teacher_lesson(lesson(), inputs(), expected())
    assert report["numeric_audit_pass"] is True
    assert report["status"] == "numeric_derivation_passed_pending_expert_review"
    assert report["approved_for_sft"] is False
    assert report["explanation_review"] == "pending_human_review"


def test_final_answer_match_does_not_hide_wrong_intermediate_moment():
    candidate = lesson()
    candidate["steps"][1]["value"] = 92
    report = audit_teacher_lesson(candidate, inputs(), expected())
    assert report["numeric_audit_pass"] is False
    assert any(x["code"] == "step_value_mismatch" and x["step"] == "moment_about_left" for x in report["findings"])


def test_correct_numbers_with_wrong_formula_are_rejected():
    candidate = lesson()
    candidate["steps"][0]["formula"] = "P + q"
    report = audit_teacher_lesson(candidate, inputs(), expected())
    assert any(x["code"] == "formula_mismatch" for x in report["findings"])


def test_missing_step_or_wrong_unit_is_rejected():
    candidate = lesson()
    candidate["steps"].pop()
    candidate["steps"][0]["unit"] = "N"
    report = audit_teacher_lesson(candidate, inputs(), expected())
    codes = {x["code"] for x in report["findings"]}
    assert "step_set_mismatch" in codes and "unit_mismatch" in codes


def test_json_parser_handles_explanations_containing_braces():
    candidate = lesson()
    candidate["explanation"] = "Use the relation {RA + RB = total} before checking moments."
    parsed = parse_json_object("noise\n" + json.dumps(candidate) + "\ntrailing")
    assert parsed["explanation"] == candidate["explanation"]


def test_prompt_requires_named_derivation_and_exact_formulas():
    prompt = teacher_prompt("L=8 m, P=12 kN at a=2 m, q=2 kN/m.")
    for key, formula in STEP_FORMULAS.items():
        assert key in prompt and formula in prompt


def test_collection_reads_only_train_and_never_approves_for_sft(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    row = {"case_id": "train-00000", "prompt": "beam", "inputs": inputs()}
    (data / "train.jsonl").write_text(json.dumps(row) + "\\n", encoding="utf-8")
    # Deliberately make holdout invalid: the collector must never open it.
    (data / "holdout.jsonl").write_text("not json", encoding="utf-8")
    (data / "validation.jsonl").write_text("not json", encoding="utf-8")
    monkeypatch.setattr("scripts.kumo_teacher_protocol.propose_lesson",
        lambda *args: {"numeric_audit_pass": True, "explanation_review": "pending_human_review",
                       "approved_for_sft": False, "candidate": lesson()})
    report = collect_train_lessons(data, "local-kumo.gguf", limit=1)
    saved = [json.loads(x) for x in (data / "teacher-lessons-review.jsonl").read_text().splitlines()]
    assert report["examples_processed"] == 1
    assert report["approved_for_sft"] == 0
    assert saved[0]["split"] == "train"
    assert saved[0]["training_use"] == "blocked_pending_expert_review"
