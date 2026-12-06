import pytest
from app.ai_declic_plan_codes import motion_menu,decode_motion,selected_ids
def test_motion_codes_do_not_allow_zero_moving_action():
    for c in motion_menu():
        kind,axis,amount=decode_motion(c)
        assert (kind=="fixed")== (amount==0)
    with pytest.raises(ValueError):decode_motion("hinge_x_p0")
def test_source_selection_cannot_omit_or_invent_ids_silently():
    assert selected_ids({"ids":[2,4]},{2,4,6})==[2,4]
    for x in ([2,2],[3],[],[True]):
        with pytest.raises(ValueError):selected_ids({"ids":x},{2,4,6})
