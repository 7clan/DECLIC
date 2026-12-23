import json

from app import kumo_lessons
from app.kumo_json import parse_object
import pytest


def test_incomplete_lora_configuration_is_reported(monkeypatch):
    monkeypatch.setenv("DECLIC_KUMO_HF_BASE", "base")
    monkeypatch.delenv("DECLIC_KUMO_LORA", raising=False)
    result = kumo_lessons.select_evidence("", {"length": {"quote": "L = 8 m"}}, None)
    assert result["status"] == "failed"


def test_lora_ids_are_checked_and_mapped(monkeypatch):
    monkeypatch.setenv("DECLIC_KUMO_HF_BASE", "base")
    monkeypatch.setenv("DECLIC_KUMO_LORA", "adapter")
    class Result:
        returncode = 0
        stdout = json.dumps({"ids": [2, 1, 2]})
    monkeypatch.setattr(kumo_lessons.subprocess, "run", lambda *a, **kw: Result())
    evidence = {"length": {"quote": "L = 8 m"}, "load": {"quote": "P = 12 kN"}}
    result = kumo_lessons.select_evidence("", evidence, None)
    assert result["ids"] == ["load", "length"]
    Result.stdout = json.dumps({"ids": [9]})
    assert kumo_lessons.select_evidence("", evidence, None)["status"] == "failed"


def test_fenced_json_is_accepted_without_accepting_extra_prose():
    assert parse_object('```json\n{"ids":[1]}\n```') == {"ids": [1]}
    with pytest.raises(ValueError):
        parse_object('Here is the answer: {"ids":[1]}')
