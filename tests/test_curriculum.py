import json
from test_api import client,auth
from test_course_lab import upload
from app.curriculum import parse_suggestions,discovery_pages

def test_groups_are_private_and_deletion_keeps_documents(client,auth):
    a=upload(client,auth,"a.pdf","Diffusion concentration changes rate.")
    b=upload(client,auth,"b.pdf","Gravity and motion.")
    r=client.post("/api/course-groups",headers=auth,json={"name":"Science","document_ids":[a,b]})
    assert r.status_code==201,r.text
    cid=r.json()["id"]
    assert {d["id"] for d in r.json()["documents"]}=={a,b}
    other={"Authorization":"Bearer "+client.post("/api/auth/demo").json()["token"]}
    assert client.get("/api/course-groups",headers=other).json()["courses"]==[]
    assert client.post("/api/course-groups",headers=other,json={"name":"Other","document_ids":[a]}).status_code==404
    assert client.delete("/api/course-groups/"+cid,headers=auth).status_code==200
    assert len(client.get("/api/documents",headers=auth).json()["documents"])==2

def test_discovery_exact_evidence_and_page_scope():
    rows=[{"page":i,"content":"A real source paragraph for page "+str(i)} for i in range(12)]
    pages=discovery_pages(rows,8)
    assert [p["page"] for p in pages]==[8,9,10,11]
    raw=json.dumps({"experiments":[{"page":8,"title":"Model","question":"Change a variable","evidence":"A real source paragraph for page 8"},{"page":0,"title":"Wrong","question":"Mix courses","evidence":"A real source paragraph for page 0"},{"page":9,"title":"Invented","question":"Why","evidence":"Invented evidence here"}]})
    assert len(parse_suggestions(raw,pages))==1
