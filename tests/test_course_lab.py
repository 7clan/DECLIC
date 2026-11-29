import json
import fitz
from app.course_lab import source_pages,trial_outputs
from app.experiments import validate_plan
from test_api import client,auth

PLAN={"title":"Diffusion","assumptions":"Illustrative concentration gradient.","variables":[{"id":"gradient","label":"Gradient","unit":"mol/L","min":1,"max":10,"step":1,"value":2}],"outputs":[{"label":"Rate","unit":"a.u.","expr":["*",2,"$gradient"]}],"objects":[{"kind":"circle","color":"blue","x":["*",20,"$gradient"],"y":100,"r":10}]}
def upload(client,auth,title,content):
    doc=fitz.open();doc.new_page().insert_text((50,50),content);raw=doc.tobytes();doc.close()
    r=client.post("/api/documents",headers=auth,files={"file":(title,raw,"application/pdf")})
    assert r.status_code==201,r.text
    return r.json()["id"]

def test_independent_pdf_labs_and_saved_trials(client,auth,monkeypatch):
    from app import course_lab
    first=upload(client,auth,"biology.pdf","Diffusion is driven by a concentration gradient.")
    second=upload(client,auth,"physics.pdf","A pendulum oscillates under gravity.")
    async def fake_generate(question,lesson,lang,sources):
        assert len({s["document_id"] for s in sources})==1
        assert all(s["document_id"]==first for s in sources)
        assert all("pendulum" not in s["excerpt"].lower() for s in sources)
        return {"plan":validate_plan(json.dumps(PLAN)),"provider":"fixture","model":"unit-test","verified":False}
    monkeypatch.setattr(course_lab,"generate",fake_generate)
    monkeypatch.setattr(course_lab,"ai_status",lambda:{"enabled":True})
    data={"document_id":first,"lang":"ar","consent_external":True,"ai_mode":"cloud"}
    assert client.post("/api/course-labs",headers=auth,json={**data,"consent_external":False}).status_code==403
    x=client.post("/api/course-labs",headers=auth,json=data)
    assert x.status_code==201,x.text
    lid=x.json()["id"]
    assert len(client.get("/api/course-labs/"+first+"/index",headers=auth).json()["labs"])==1
    assert client.get("/api/course-labs/"+second+"/index",headers=auth).json()["labs"]==[]
    assert client.post("/api/course-labs/"+lid+"/trials",headers=auth,json={"values":{"gradient":12}}).status_code==422
    r=client.post("/api/course-labs/"+lid+"/trials",headers=auth,json={"values":{"gradient":5},"observation":"Faster."})
    assert r.status_code==201 and r.json()["trials"][0]["outputs"][0]["value"]==10
    r=client.put("/api/course-labs/"+lid+"/notebook",headers=auth,json={"hypothesis":"More gradient, faster diffusion.","conclusion":"Rate increases."})
    assert r.json()["conclusion"]=="Rate increases."
    other={"Authorization":"Bearer "+client.post("/api/auth/demo").json()["token"]}
    assert client.get("/api/course-labs/"+lid,headers=other).status_code==404
    assert client.get("/api/course-labs/"+first+"/index",headers=other).status_code==404
    assert client.delete("/api/documents/"+first,headers=auth).status_code==200
    assert client.get("/api/course-labs/"+lid,headers=auth).status_code==404
