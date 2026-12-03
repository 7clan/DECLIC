import numpy as np
import pytest
from app.unified_mechanism_bridge import sample_states,units
from app.mechanism_compiler import MechanismGraph

def declaration():
    return MechanismGraph.model_validate({"state_variables":[{"id":"angle","unit":"rad","domain":[0,2],"rate_per_second":1,"cyclic":False}],
        "governing_equations":[{"id":"twice","unit":"rad","inputs":["angle"],"expression":"2*angle"}],
        "relationships":[{"id":"drive","kind":"rotary_actuator","component_id":"rotor","source_note":"synthetic fixture","axis_local":[0,0,1],
                           "angle_state_id":"twice","angle_per_state_unit":1,"angle_unit":"rad"}]})
def test_symbolic_81_states():
    d=declaration()
    for i in range(81):
        vals,dims=sample_states(d,i/80)
        assert vals["twice"]==pytest.approx(i/20)
        assert dims["twice"]=={}
def test_scene_length_not_metre():
    assert units("scene_length")!=units("m")
def test_unknown_unit_not_invented():
    with pytest.raises(ValueError):units("arbitrary_unknown_unit")
