import pytest
from app.structural_scene3d import Blueprint,Graph
from app.visual_assembly_search import review_plan,build_challenger,select_challenger,Preference

def fixture():
    p=Blueprint.model_validate({"systems":[{"id":"s","name":"S","function":"assembly","parent_system_id":None}],"components":[{"id":"base","name":"Base","function":"support","system_id":"s","source_basis":"figure"}],"missing_if_omitted_critique":["base"]})
    g=Graph.model_validate({"parts":[{"id":"base","parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"box"}]}],"steps":[{"title":"step","narration":"source"}]})
    return p,g

def test_source_additions_must_have_evidence_and_keep_existing_parts():
    p,g=fixture()
    new={"id":"outlet","name":"Outlet","function":"transport","system_id":"s","source_basis":"source figure","justification":"visible passage","connects_to":["base"]}
    r={"features":[{"component_ids":["outlet"],"source_evidence":"figure shows outlet","render_observation":"absent","action":"restore"}],"additions":[new]}
    plan,review=review_plan(p,r)
    assert plan.components[0]==p.components[0] and len(plan.components)==2
    with pytest.raises(ValueError):build_challenger(plan,g,{"parts":[x.model_dump(mode="json") for x in g.parts]})
    raw=g.model_dump(mode="json")["parts"]+[{"id":"outlet","parent_id":"base","local_offset":[0,1,0],"shapes":[{"kind":"cylinder"}]}]
    challenger,static,edits=build_challenger(plan,g,{"parts":raw})
    assert len(challenger.parts)==2 and challenger.steps==g.steps and static["world_code"]
    r["features"]=[]
    with pytest.raises(ValueError):review_plan(p,r)

def test_select_only_if_source_preference_and_preserved_contacts():
    preference=Preference(preference="challenger",source_observations=["closer source silhouette"])
    b={"interfaces":[{"id":"port","status":"within_declared_tolerance"}]}
    assert select_challenger(preference,b,{},{"status":"measured"})["selected"]=="baseline"
    assert select_challenger(preference,b,b,{"status":"measured"})["selected"]=="challenger"
    assert select_challenger(None,b,b,{"status":"measured"})["selected"]=="baseline"
