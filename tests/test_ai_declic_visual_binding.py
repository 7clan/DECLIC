"""Declared numerical binding checks; not live or visual evidence."""
from app.scientific_library import visual_binding_review,author_binding_contract

def test_required_tracks_cannot_be_replaced_by_duplicate_formulas():
    w={"tracks":{"q":[0,1,0],"x":[0,2,0],"constant":[3,3,3]}}
    plan={"visual_quantities":[{"call_id":"q"},{"call_id":"x"}]}
    wrong=[{"code3d":"return p=>{mesh.rotation.y=Math.sin(p);};"}]
    r=visual_binding_review(wrong,w,plan)
    assert not r["passed"]
    assert r["missing_required_track_ids"]==["q","x"]
    partial=[{"code3d":"return p=>{mesh.rotation.y=science('q',p);};"}]
    assert visual_binding_review(partial,w,plan)["missing_required_track_ids"]==["x"]
    good=[{"code3d":"return p=>{mesh.rotation.y=science('q',p);mesh.position.x=science('x',p);};"}]
    assert visual_binding_review(good,w,plan)["passed"]
    assert visual_binding_review(good+[{"code3d":"science('typo',p)"}],w,plan)["unknown_track_ids"]==["typo"]

def test_intermediate_tracks_not_forced_into_visible_scene():
    w={"tracks":{"q":[0,1],"intermediate":[1,2],"c":[2,2]}}
    assert visual_binding_review([{"code3d":"science('q',p)"}],w,{"visual_quantities":[{"call_id":"q"}]})["passed"]
    assert not visual_binding_review([{"code3d":"science('q',p)"}],w)["passed"]
    assert visual_binding_review([{}],{"tracks":{"c":[2,2]}})["passed"]

def test_contract_resolves_actual_plan_ids_and_excludes_intermediate_tables():
    w={"tracks":{"q":[0,1,2],"x":[2,1,0],"intermediate":[0,4,8]}}
    plan={"visual_quantities":[{"id":"q"},{"call_id":"x"}]}
    contract=author_binding_contract(w,plan)
    assert 'science("q", p)' in contract
    assert 'science("x", p)' in contract
    assert 'science("intermediate", p)' not in contract
    assert not visual_binding_review([{"code3d":'science("q", p)'}],w,plan)["passed"]
