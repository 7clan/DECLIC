import pytest

from app.kumo_lessons import find_beam, page_parameters


def page(text, index=0):
    return {"page": index, "text": text, "size_pt": [600, 800]}


def test_explicit_beam_inputs_and_equilibrium():
    pages = [page("Poutre simplement appuyée. RA + RB = P + q × L. L = 8 m, a = 2 m, P = 12 kN, q = 2 kN/m.")]
    index, beam, evidence = find_beam(pages)
    assert index == 0
    assert (beam.ra, beam.rb) == (17, 11)
    assert beam.validate_equilibrium()
    assert evidence["udl"]["quote"] == "q = 2 kN/m"


def test_missing_or_conflicting_values_are_not_invented():
    assert page_parameters(page("L = 8 m, a = 2 m, P = 12 kN")) is None
    assert page_parameters(page("L = 8 m, a = 2 m, P = 12 kN, q = 2 kN/m, L = 10 m")) is None
    with pytest.raises(ValueError, match="unambiguous"):
        find_beam([page("Simply supported beam. L = 8 m, a = 2 m, P = 12 kN.")])


def test_multiple_configurations_require_page_selection():
    pages = [page("Simply supported beam. RA + RB = P + qL. L = 8 m, a = 2 m, P = 12 kN, q = 2 kN/m."),
             page("L = 10 m, a = 3 m, P = 20 kN, q = 1 kN/m.", 1)]
    with pytest.raises(ValueError, match="Multiple"):
        find_beam(pages)
    assert find_beam(pages, focus=1)[1].length == 10


def test_partial_or_cantilever_loading_requires_review():
    values = "L = 8 m, a = 2 m, P = 12 kN, q = 2 kN/m."
    for context in ("Cantilever beam, RA + RB = P + qL.",
                    "Simply supported beam with partial uniform load, qL."):
        with pytest.raises(ValueError):
            find_beam([page(context + " " + values)])


def test_prose_and_source_support_label():
    from app.kumo_lessons import right_support_label, beam_steps
    text = ("A simply supported timber beam of span 6 m carries a UDL of 12 kN/m "
            "over the entire span and a point load of 9 kN at 2.5 m from the left support. "
            "RA + RC = 81.")
    _, beam, evidence = find_beam([page(text)])
    assert (beam.ra, beam.rb) == (41.25, 39.75)
    assert evidence["position"]["quote"].startswith("point load")
    right = right_support_label(text)
    assert right == "C"
    assert "RC = 39.75 kN" in beam_steps(beam, right_support=right)[-1]["formula"]


def test_studio_objects_validate():
    from app.kumo_lessons import beam_steps
    from app.engine import Beam
    steps = beam_steps(Beam(length=8, position=2, load=12, udl=2))
    assert len(steps) == 3
    assert "17" in steps[-1]["formula"] and "11" in steps[-1]["formula"]
    assert all(s["scene"] == "generated3d" for s in steps)
    assert all(s["objects3d"] for s in steps)
