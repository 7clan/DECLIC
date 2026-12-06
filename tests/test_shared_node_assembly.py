import pytest,math
from app.shared_node_assembly import compile_assembly
def fixture():
    return {"nodes":[{"id":"a","rest":[0,0,0],"displacement":[0,0,0],"fixed":True},{"id":"b","rest":[0,2,0],"displacement":[.5,0,0],"fixed":False},{"id":"c","rest":[2,2,0],"displacement":[.5,0,0],"fixed":False},{"id":"d","rest":[2,0,0],"displacement":[0,0,0],"fixed":True}],"members":[{"id":k,"a":a,"b":b,"tangent_a":t,"tangent_b":t,"delta_tangent_a":da,"delta_tangent_b":db} for k,a,b,t,da,db in [("ab","a","b",[0,2,0],[0,0,0],[.7,0,0]),("bc","b","c",[2,0,0],[0,-.3,0],[0,.3,0]),("dc","d","c",[0,2,0],[0,0,0],[.7,0,0])]]}
def test_shared_node_exact_every_phase():
    f=compile_assembly(fixture())
    for i in range(81):
        r=f(i/80)
        assert r["nodes"]["a"]==(0,0,0) and r["nodes"]["d"]==(2,0,0)
        for m in r["members"].values():
            assert m["points"][0]==r["nodes"][m["a"]] and m["points"][-1]==r["nodes"][m["b"]]
        assert r["members"]["ab"]["points"][-1]==r["members"]["bc"]["points"][0]
    r=f(1);mid=r["members"]["ab"]["points"][8]
    assert abs(mid[0]-.25)>.01
def test_no_fixed_motion_or_unknown_nodes():
    d=fixture();d["nodes"][0]["displacement"]=[1,0,0]
    with pytest.raises(ValueError):compile_assembly(d)
    d=fixture();d["members"][0]["a"]="missing"
    with pytest.raises(ValueError):compile_assembly(d)
