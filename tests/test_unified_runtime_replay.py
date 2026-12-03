import copy
import pytest
from app.unified_runtime_replay import build_runtime_behavior
from app.mechanism_compiler import MechanismGraph

def declaration():
    return {"state_variables":[{"id":"angle","unit":"rad","domain":[0,2],
        "rate_per_second":1,"cyclic":False}],
        "duration_seconds":2,"clock_mode":"physical_time",
        "relationships":[{"id":"drive","kind":"rotary_actuator","component_id":"rotor",
        "source_note":"synthetic fixture","axis_local":[0,0,1],"angle_state_id":"angle",
        "angle_per_state_unit":1,"angle_unit":"rad"}]}

def report():
    return {"runtime_metadata":{"anchors":[],"parents":{"rotor":None},"pose_ids":["rotor"],
        "rest_frames":[{"id":"rotor","matrix_world":[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]}]}}

def test_nonempty_rigid_declaration_without_visual_relationships():
    raw=declaration();saved=copy.deepcopy(raw);r=report()
    data=build_runtime_behavior(raw,r)
    assert raw==saved
    assert data["execution_order"]==["angle"]
    assert data["clock_mode"]=="physical_time"
    assert data["duration_seconds"]==2
    assert data["constraints"]==[] and data["events"]==[]
    assert r["runtime_visual_diagnostics"]==[]

def test_visual_relationship_compiles_independently_of_rigid_driver():
    raw=declaration()
    raw["relationships"].append({"id":"show","kind":"visual_indicator","component_id":"rotor",
        "source_note":"synthetic fixture","appearance":"visibility","active_intervals":[[.25,.75]],
        "coordinate_space":"normalized_progress"})
    r=report();data=build_runtime_behavior(raw,r)
    assert [e["id"] for e in data["events"]]==["show"]
    assert data["execution_order"]==["angle","show"]
    assert r["runtime_visual_diagnostics"]==[{"id":"show","status":"compiled","kind":"visual_indicator"}]

def test_original_schema_still_rejects_empty_relationships():
    raw=declaration();raw["relationships"]=[]
    with pytest.raises(ValueError):MechanismGraph.model_validate(raw)
    with pytest.raises(ValueError):build_runtime_behavior(raw,report())
