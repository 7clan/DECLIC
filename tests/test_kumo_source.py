import json
import pytest

from app.kumo_source import parse_response, check_source_literals, normalize_ids, normalize_explicit_fields


def sample():
    return dict(id="base", name="Base", description="rectangular beam with flat faces",
                motion_description="fixed static support", parent=None, offset=[0,0,0],
                dimensions={"size":[2,0.3,1]}, axis="z", amplitude=0,
                motion_unit="none", color="#8899bb")


def test_parse_fenced_json():
    rows = parse_response("```json\n" + json.dumps({"records":[sample()]}) + "\n``` [end of text]")
    assert rows == [sample()]


def test_reject_extra_fields():
    with pytest.raises(ValueError):
        parse_response('{"records":[{"code":"anything"}]}')


def test_reject_invented_numbers():
    with pytest.raises(ValueError):
        check_source_literals([sample()], "Base base #8899bb size 2 0.3 9")


def test_literal_check_accepts_explicit_numbers():
    check_source_literals([sample()], "Base base #8899bb size 2 0.3 1")


def test_normalize_parent_ids_without_changing_names():
    row = sample()
    row.update(id="Shaft", parent="Base", name="Shaft")
    normalized = normalize_ids([row])[0]
    assert (normalized["id"], normalized["parent"], normalized["name"]) == ("shaft", "base", "Shaft")
    assert row["id"] == "Shaft"


def test_resolve_explicit_name_and_fixed_unit():
    row = sample()
    row.update(name="Root base named Base", motion_unit="length")
    fixed = normalize_explicit_fields([row], "Root base named Base, fixed static support.")[0]
    assert fixed["name"] == "Base"
    assert fixed["motion_unit"] == "none"
