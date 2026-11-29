"""Private, PDF-scoped investigations and server-calculated trial notebooks."""
import json
import uuid
from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field
from .storage import one,all_rows,db,now
from .experiments import generate,evaluate,numeric
from .providers import use_mode
from .ai import ai_status,search_sources
from .cancellation import until_disconnect

class LabRequest(BaseModel):
    document_id:str
    page:int|None=Field(None,ge=0)
    topic:str=Field("",max_length=400)
    lang:str=Field("en",pattern="^(fr|en|ar)$")
    ai_mode:str=Field("hybrid",pattern="^(local|cloud|hybrid|ollama_cloud)$")
    consent_external:bool=False

class TrialRequest(BaseModel):
    values:dict[str,float]=Field(max_length=5)
    observation:str=Field("",max_length=2000)

class NotebookRequest(BaseModel):
    hypothesis:str=Field("",max_length=2000)
    conclusion:str=Field("",max_length=4000)

def source_pages(rows,topic="",page=None):
    eligible=[r for r in rows if r["content"].strip()]
    if page is not None:eligible=[r for r in eligible if r["page"]==page]
    if not eligible:return []
    if topic and page is None:
        relevant=search_sources(eligible,topic,limit=4)
        if relevant:return relevant
    # Include evenly distributed indexed pages; no other document is queried.
    if len(eligible)>6:eligible=[eligible[round(i*(len(eligible)-1)/5)] for i in range(6)]
    return [{"document_id":r["document_id"],"title":r["title"],"page":r["page"],"excerpt":r["content"].strip()[:1100]} for r in eligible]

def trial_outputs(plan,values):
    definitions={v["id"]:v for v in plan["variables"]}
    if set(values)!=set(definitions):raise ValueError("Provide each variable")
    for k,v in values.items():
        numeric(v);d=definitions[k]
        if not d["min"]<=v<=d["max"]:raise ValueError("Variable outside model range")
    return [{"label":o["label"],"unit":o["unit"],"value":evaluate(o["expr"],values)} for o in plan["outputs"]]

def install(app,user_from_token):
    def owned_doc(did,uid):
        d=one("SELECT id,title,page_count FROM documents WHERE id=? AND user_id=?",(did,uid))
        if not d:raise HTTPException(404,"Document not found")
        return d
    def owned_lab(lid,uid):
        r=one("SELECT * FROM course_labs WHERE id=? AND user_id=?",(lid,uid))
        if not r:raise HTTPException(404,"Lab not found")
        return r
    def unpack(row,with_trials=False):
        result={"id":row["id"],"document_id":row["document_id"],"hypothesis":row["hypothesis"],"conclusion":row["conclusion"],"created_at":row["created_at"],**json.loads(row["payload"])}
        if with_trials:
            result["trials"]=[{"id":t["id"],"values":json.loads(t["inputs"]),"outputs":json.loads(t["outputs"]),"observation":t["observation"],"created_at":t["created_at"]} for t in all_rows("SELECT * FROM lab_trials WHERE lab_id=? ORDER BY created_at,id",(row["id"],))]
        return result

    @app.get("/api/course-labs/{document_id}/index")
    def index(document_id:str,user=Depends(user_from_token)):
        doc=owned_doc(document_id,user["id"])
        rows=all_rows("SELECT page,content FROM document_pages WHERE document_id=? ORDER BY page",(document_id,))
        pages=[{"page":p["page"],"preview":" ".join(p["content"].split())[:160],"indexed":bool(p["content"].strip())} for p in rows]
        labs=[unpack(r) for r in all_rows("SELECT * FROM course_labs WHERE document_id=? AND user_id=? ORDER BY created_at DESC",(document_id,user["id"]))]
        return {"document":doc,"pages":pages,"labs":labs}

    @app.post("/api/course-labs",status_code=201)
    async def create(payload:LabRequest,request:Request,user=Depends(user_from_token)):
        doc=owned_doc(payload.document_id,user["id"])
        if payload.page is not None and payload.page>=doc["page_count"]:raise HTTPException(422,"Page outside document")
        rows=all_rows("SELECT d.id AS document_id,d.title,p.page,p.content FROM documents d JOIN document_pages p ON p.document_id=d.id WHERE d.id=? AND d.user_id=? ORDER BY p.page",(doc["id"],user["id"]))
        sources=source_pages(rows,payload.topic,payload.page)
        if not sources:raise HTTPException(422,"No indexed text in selected scope. Extract the page text first.")
        question="Design a course-specific virtual investigation, with measurable variables and meaningful outputs. Use the selected course text as the basis. Topic: "+(payload.topic or "Choose a useful experiment supported by the excerpts.")
        with use_mode(payload.ai_mode,payload.consent_external) as effective:
            if effective=="disabled" or not ai_status()["enabled"]:raise HTTPException(403,"Choose local AI or consent to external processing of selected excerpts.")
            result=await until_disconnect(request,generate(question,"Course: "+doc["title"],payload.lang,sources))
        if result is None:raise HTTPException(503,"AI could not generate a model. Retry or select another topic.")
        lid=uuid.uuid4().hex
        record={**result,"sources":sources,"topic":payload.topic,"lang":payload.lang,"source_scope":"selected_page" if payload.page is not None else "sampled_document"}
        with db() as con:
            if not con.execute("SELECT 1 FROM documents WHERE id=? AND user_id=?",(doc["id"],user["id"])).fetchone():raise HTTPException(409,"Document removed during generation")
            con.execute("INSERT INTO course_labs(id,user_id,document_id,payload,created_at) VALUES(?,?,?,?,?)",(lid,user["id"],doc["id"],json.dumps(record,ensure_ascii=False),now()))
        return unpack(owned_lab(lid,user["id"]),True)

    @app.get("/api/course-labs/{lab_id}")
    def read(lab_id:str,user=Depends(user_from_token)):
        return unpack(owned_lab(lab_id,user["id"]),True)

    @app.put("/api/course-labs/{lab_id}/notebook")
    def notebook(lab_id:str,payload:NotebookRequest,user=Depends(user_from_token)):
        owned_lab(lab_id,user["id"])
        with db() as con:
            if not con.execute("UPDATE course_labs SET hypothesis=?,conclusion=? WHERE id=? AND user_id=?",(payload.hypothesis,payload.conclusion,lab_id,user["id"])).rowcount:raise HTTPException(404,"Lab not found")
        return unpack(owned_lab(lab_id,user["id"]),True)

    @app.post("/api/course-labs/{lab_id}/trials",status_code=201)
    def trial(lab_id:str,payload:TrialRequest,user=Depends(user_from_token)):
        row=owned_lab(lab_id,user["id"])
        try:outputs=trial_outputs(json.loads(row["payload"])["plan"],payload.values)
        except (ValueError,ArithmeticError) as e:raise HTTPException(422,str(e)) from None
        with db() as con:
            if not con.execute("SELECT 1 FROM course_labs WHERE id=? AND user_id=?",(lab_id,user["id"])).fetchone():raise HTTPException(404,"Lab not found")
            con.execute("INSERT INTO lab_trials(id,lab_id,inputs,outputs,observation,created_at) VALUES(?,?,?,?,?,?)",(uuid.uuid4().hex,lab_id,json.dumps(payload.values),json.dumps(outputs,ensure_ascii=False),payload.observation,now()))
        return unpack(owned_lab(lab_id,user["id"]),True)

    @app.delete("/api/course-labs/{lab_id}")
    def delete(lab_id:str,user=Depends(user_from_token)):
        with db() as con:
            if not con.execute("DELETE FROM course_labs WHERE id=? AND user_id=?",(lab_id,user["id"])).rowcount:raise HTTPException(404,"Lab not found")
        return {"deleted":True}
