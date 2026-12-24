import json
import pytest
from scripts.kumo_student_data import build, solve, validate


def test_oracle_equilibrium_known_case():
    assert solve(8, 2, 12, 2) == {"ra_kN":17.0,"rb_kN":11.0,"total_load_kN":28.0,
        "checks":{"sum_fy_kN":0.0,"sum_ma_kNm":0.0}}

@pytest.mark.parametrize("values", [(0,1,2,1),(8,0,2,1),(8,8,2,1),(8,2,-1,1),(8,2,1,-1)])
def test_invalid_beam_rejected(values):
    with pytest.raises(ValueError): solve(*values)


def test_build_is_reproducible_and_leakage_free(tmp_path):
    first=tmp_path/"a"; second=tmp_path/"b"
    a=build(first,20,5,7,seed=44); b=build(second,20,5,7,seed=44)
    assert a==b and a["unique_cases"]==32 and a["cross_split_numeric_leakage"] is False
    assert (first/"train.jsonl").read_bytes()==(second/"train.jsonl").read_bytes()


def test_tampered_label_rejected(tmp_path):
    build(tmp_path,3,2,2)
    p=tmp_path/"holdout.jsonl"; rows=[json.loads(x) for x in p.read_text().splitlines()]
    rows[0]["expected"]["ra_kN"] += 100
    p.write_text("\\n".join(json.dumps(x) for x in rows)+"\\n")
    with pytest.raises(ValueError,match="Oracle mismatch"): validate(tmp_path)


def test_duplicate_case_ids_rejected(tmp_path):
    build(tmp_path,3,2,2)
    p=tmp_path/"validation.jsonl"; rows=[json.loads(x) for x in p.read_text().splitlines()]
    train=json.loads((tmp_path/"train.jsonl").read_text().splitlines()[0]); rows[0]["case_id"]=train["case_id"]
    p.write_text("\\n".join(json.dumps(x) for x in rows)+"\\n")
    with pytest.raises(ValueError,match="Duplicate case_id"): validate(tmp_path)


def test_kumo_teacher_proposal_must_match_oracle(monkeypatch, tmp_path):
    from scripts import kumo_student_data as module
    import random
    expected = module.make_case(0, random.Random(9), "train")["expected"]
    monkeypatch.setattr(module, "teacher_candidate", lambda *a: (expected, "candidate_received"))
    report = module.build(tmp_path, 2, 1, 1, seed=9, teacher_model="local.gguf", teacher_limit=1)
    assert report["kumo_teacher_accepted"] == 1
    rows = module.read_split(tmp_path / "train.jsonl")
    assert rows[0]["teacher_review"]["accepted"] is True
    assert rows[1]["teacher_review"]["status"] == "not_configured"
    assert module.read_split(tmp_path / "holdout.jsonl")[0]["teacher_review"]["status"] == "not_configured"


def test_kumo_wrong_proposal_is_rejected_and_oracle_label_kept(monkeypatch, tmp_path):
    from scripts import kumo_student_data as module
    monkeypatch.setattr(module, "teacher_candidate", lambda *a: ({"ra_kN": -999, "rb_kN": 11, "total_load_kN": 28}, "candidate_received"))
    report = module.build(tmp_path, 1, 1, 1, seed=12, teacher_model="local.gguf", teacher_limit=1)
    row = module.read_split(tmp_path / "train.jsonl")[0]
    assert report["kumo_teacher_accepted"] == 0
    assert row["teacher_review"]["status"] == "rejected_by_oracle"
    assert json.loads(row["completion"]) == row["expected"]


def test_student_evaluation_parser_handles_nested_json_and_checks():
    from scripts.evaluate_kumo_student import parse_answer
    raw='Answer: {"ra_kN":17,"rb_kN":11,"total_load_kN":28,"checks":{"sum_fy_kN":0,"sum_ma_kNm":0}} done'
    assert parse_answer(raw)["ra_kN"] == 17
    assert parse_answer(raw.replace('"sum_ma_kNm":0', '"sum_ma_kNm":8')) is None
    assert parse_answer('{"ra_kN":NaN,"rb_kN":1,"total_load_kN":2,"checks":{"sum_fy_kN":0,"sum_ma_kNm":0}}') is None
