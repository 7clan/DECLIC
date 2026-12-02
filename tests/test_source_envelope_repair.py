"""Source envelope errors must not erase valid independent evidence."""
import copy
from app.behavioral_review import (
    SourceProcess,parse_source_items,apply_source_item_patch,
    repair_redundant_actor_static_conditions,
)

def actor(cid,status,families):
    return {"component_id":cid,"status":status,"action_families":families,
            "source_page":2,"source_location":"figure","reason":"Source-described behavior"}

def requirement(rid="turn"):
    return {"id":rid,"component_id":"rotor","metric":"rotation_travel_rad",
            "expected":"Full cycle","physical_expected":"Rotation","action_family":"rotation",
            "minimum_rotation_rad":6.28,"source_page":2,"source_location":"figure","source_basis":"explicit"}

def raw():
    return {"kind":"continuous","global_requirements":[requirement()],
            "actor_dispositions":[actor("base","static",["static_condition"]),
                                  actor("slider","active",["translation","static_condition"]),
                                  actor("rotor","active",["rotation"])]}

def test_actor_enum_isolation_and_deterministic_repair():
    data=raw(); original=copy.deepcopy(data)
    partial,audit=parse_source_items(data,physical_contract=True)
    assert not audit["complete"] and len(audit["pending"])==2
    assert len(partial.global_requirements)==1 and len(partial.actor_dispositions)==1
    merged,repaired,log=repair_redundant_actor_static_conditions(data,physical_contract=True)
    assert data==original and log["after"]["complete"]
    assert len(log["accepted"])==2
    assert merged["global_requirements"]==data["global_requirements"]
    assert merged["actor_dispositions"][2]==data["actor_dispositions"][2]
    assert [a.action_families for a in repaired.actor_dispositions]==[[],["translation"],["rotation"]]
    assert repaired.actor_dispositions[1].reason==data["actor_dispositions"][1]["reason"]

def test_unknown_actor_action_remains_unverified_and_valid_actions_locked():
    data=raw()
    data["actor_dispositions"][1]["action_families"]=["translation","unknown"]
    merged,_,audit=repair_redundant_actor_static_conditions(data)
    assert len(audit["accepted"])==1 and not audit["after"]["complete"]
    pending=audit["after"]["pending"][0]
    bad={**pending["raw"],"action_families":["rotation"]}
    _,_,log=apply_source_item_patch(merged,{"actor_edits":[{"repair_key":pending["repair_key"],"actor":bad}]})
    assert not log["accepted"] and not log["after"]["complete"]

def test_independent_envelope_edits_and_source_lock():
    data=raw()
    data["limitations"]=["valid",7]
    partial,audit=parse_source_items(data)
    assert partial.limitations==["valid"]
    pending=next(p for p in audit["pending"] if p["kind"]=="actor")
    limitation=next(p for p in audit["pending"] if p["kind"]=="limitation")
    wrong={**pending["raw"],"component_id":"different","action_families":[]}
    merged,_,log=apply_source_item_patch(data,{"actor_edits":[{"repair_key":pending["repair_key"],"actor":wrong}],
            "limitation_edits":[{"repair_key":limitation["repair_key"],"limitation":"Original statement unavailable"}]})
    assert len(log["accepted"])==1 and len(log["rejected"])==1
    assert merged["actor_dispositions"]==data["actor_dispositions"] and merged["limitations"][0]=="valid"

def test_active_with_only_static_token_not_guessed():
    data=raw()
    data["actor_dispositions"]=[actor("unknown","active",["static_condition"])]
    _,partial,log=repair_redundant_actor_static_conditions(data)
    assert not log["after"]["complete"] and not log["accepted"]
    assert partial.actor_dispositions==[] and len(partial.global_requirements)==1
