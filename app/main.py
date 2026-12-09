"""DÉCLIC demo API. Run with: uvicorn app.main:app --reload.

This is a privacy-minimizing, single-instance competition prototype, not a
production LMS. Core grading and structural computation never depend on an LLM.
"""
from __future__ import annotations

import io
import math
import os
import random
import sqlite3
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import fitz
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from .ai import ai_status, coach, fallback_help, search_sources
from .providers import use_mode,configured_modes,list_gemini_models,valid_gemini_id
from .engine import Beam, CONCEPTS, MISTAKES_EN, MISTAKES_FR, explanation_check
from .learning import RESOURCES, profile, resources_for, study_plan, course_review, topic_review, concept_review
from .storage import (
    all_rows, create_session, create_user, db, hash_password, init_db,
    now, one, session_user, verify_password,
)

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / 'app' / 'static'
from .pdf_limits import MAX_PDF, MAX_PDF_MIB
MAX_PAGES = 120


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title='DÉCLIC — Adaptive Learning', version='0.1.0', lifespan=lifespan)
from .pilot_security import PilotSecurity
app.add_middleware(PilotSecurity)
app.mount('/static', StaticFiles(directory=STATIC), name='static')

@app.get('/studio3d-sandbox')
async def studio3d_sandbox():
    """Opaque-origin frame, with trusted bootstrap only. AI code arrives via messages."""
    import secrets
    if os.getenv("DECLIC_ENABLE_CUSTOM_3D")!="1":raise HTTPException(404,"Experimental custom 3D disabled")
    bundle=STATIC / "studio3d-sandbox.bundle.js"
    if not bundle.is_file():raise HTTPException(503,"Build the optional frontend3d bundle")
    nonce=secrets.token_urlsafe(24)
    js=bundle.read_text(encoding="utf-8").replace("</script","<\\/script").replace("</SCRIPT","<\\/SCRIPT")
    html=f'<!doctype html><html><head><meta charset="utf-8"><title>Isolated 3D renderer</title></head><body style="margin:0;background:#f4f7fb;overflow:hidden"><script nonce="{nonce}">{js}</script></body></html>'
    csp=f"default-src 'none'; script-src 'nonce-{nonce}' 'unsafe-eval'; worker-src blob:; connect-src 'none'; style-src 'unsafe-inline'; img-src 'none'; font-src 'none'; media-src 'none'; object-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'; sandbox allow-scripts"
    return Response(html,media_type="text/html",headers={"Content-Security-Policy":csp,"Cache-Control":"no-store","Referrer-Policy":"no-referrer","Permissions-Policy":"camera=(), microphone=(), geolocation=()"})



class Register(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    email: EmailStr
    password: str = Field(min_length=8, max_length=120)

    @field_validator('name')
    @classmethod
    def nonblank_name(cls,value):
        if len(value.strip())<2: raise ValueError('Name must contain at least two characters')
        return value.strip()


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1,max_length=120)


class Preferences(BaseModel):
    exam_date: str | None = None

    @field_validator('exam_date')
    @classmethod
    def date_only(cls, value):
        if value is not None:
            from datetime import date
            try:
                date.fromisoformat(value)
            except ValueError:
                raise ValueError('Date must use YYYY-MM-DD') from None
        return value


class ChallengeRequest(BaseModel):
    kind: str = Field(default='practice', pattern='^(practice|transfer|explore)$')
    length: float | None = Field(default=None, ge=2, le=20)
    load: float | None = Field(default=None, ge=0, le=100)
    position: float | None = Field(default=None, gt=0)
    udl: float | None = Field(default=None, ge=0, le=30)


class Prediction(BaseModel):
    answer: str = Field(pattern='^(left|right|equal)$')


class Submission(BaseModel):
    ra: float
    rb: float
    stage: str = Field(default='practice', pattern='^(practice|transfer)$')

    @field_validator('ra', 'rb')
    @classmethod
    def finite(cls, value):
        if not math.isfinite(value) or abs(value) > 100000:
            raise ValueError('Finite values required')
        return value


class Explanation(BaseModel):
    text: str = Field(min_length=10, max_length=3000)
    lang: str = Field(default='fr',pattern='^(fr|en|ar)$')


class CoachRequest(BaseModel):
    question: str = Field(min_length=3, max_length=800)
    challenge_id: str | None = None
    lang: str = Field(default='fr',pattern='^(fr|en|ar)$')
    reveal: bool = False
    consent_external: bool = False
    ai_mode: str = Field(default='hybrid',pattern='^(local|cloud|hybrid|ollama_cloud)$')


class ReadingEvent(BaseModel):
    page: int = Field(ge=0)
    activity: str = Field(pattern='^(active|view|idle|revisit|completed)$')
    seconds: int = Field(default=0, ge=0, le=60)
    event_id: str | None = Field(default=None,pattern=r"^[a-zA-Z0-9_-]{16,80}$")
    session_id: str | None = Field(default=None,pattern=r"^[a-zA-Z0-9_-]{16,80}$")


def user_from_token(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(401, 'Authentification requise')
    user = session_user(authorization.removeprefix('Bearer ').strip())
    if not user:
        raise HTTPException(401, 'Session expirée ou invalide')
    return user


@app.get('/api/reference-models')
def reference_models(_user=Depends(user_from_token)):
    from .reference_library import catalogue
    return catalogue()

class ReferenceLookup(BaseModel):
    document_id: str
    question: str = Field(default="",max_length=800)

@app.post('/api/reference-models/lookup')
def reference_lookup(payload:ReferenceLookup,user=Depends(user_from_token)):
    from .reference_library import catalogue
    from .reference_retrieval import retrieve
    import hashlib
    owned_doc(payload.document_id,user['id'])
    row=one("SELECT data FROM documents WHERE id=? AND user_id=?",(payload.document_id,user['id']))
    pages=all_rows("SELECT page,content FROM document_pages WHERE document_id=? ORDER BY page",(payload.document_id,))
    result=retrieve(pages,catalogue())
    result["document_sha256"]=hashlib.sha256(row["data"]).hexdigest()
    result["pages_considered"]=min(2,len(pages))
    result["question"]=payload.question
    return result

class PDFReferenceLessonRequest(ReferenceLookup):
    lang: str = Field(default="en",pattern="^(en|fr|ar)$")
    history: list[dict] = Field(default_factory=list,max_length=8)
    consent_external: bool = False
    source_page: int | None = Field(default=None,ge=0)
    gemini_model: str | None = Field(default=None,max_length=100)
    ai_mode: str = Field(default="hybrid",pattern="^(local|cloud|hybrid|ollama_cloud)$")

@app.post('/api/pdf-reference-lesson')
def pdf_reference_lesson(payload:PDFReferenceLessonRequest,user=Depends(user_from_token)):
    import hashlib
    from .pdf_reference_lesson import generate
    if not os.getenv("DECLIC_PDF_REFERENCE_DIR"):raise HTTPException(404,"Experimental PDF reference lessons disabled")
    if not payload.consent_external or payload.ai_mode not in ("cloud","hybrid"):raise HTTPException(403,"Cloud Gemini consent and cloud/hybrid mode required")
    if os.getenv("DECLIC_LOCAL_ONLY")=="1":raise HTTPException(403,"Cloud generation disabled by server configuration")
    if not os.getenv("GEMINI_API_KEY"):raise HTTPException(503,"Configure Gemini on the server")
    if payload.gemini_model and not valid_gemini_id(payload.gemini_model):raise HTTPException(422,"Invalid Gemini model")
    if not payload.question.strip():raise HTTPException(422,"Enter a question")
    owned_doc(payload.document_id,user['id'])
    row=one("SELECT data FROM documents WHERE id=? AND user_id=?",(payload.document_id,user['id']))
    pages=all_rows("SELECT page,content FROM document_pages WHERE document_id=? ORDER BY page",(payload.document_id,))
    try:return generate(user["id"],payload.document_id,payload.question,pages,hashlib.sha256(row["data"]).hexdigest(),payload.source_page,payload.gemini_model,lang=payload.lang,history=payload.history)
    except ValueError as exc:raise HTTPException(422,str(exc)) from None
    except RuntimeError as exc:raise HTTPException(503,str(exc)) from None

class ScientificWorkspaceRequest(PDFReferenceLessonRequest):
    lesson_id: str = Field(pattern="^[0-9a-f]{32}$")
    phase: int = Field(default=0,ge=0,le=80)

@app.post('/api/scientific-workspace')
async def scientific_workspace(payload:ScientificWorkspaceRequest,user=Depends(user_from_token)):
    import asyncio,hashlib
    from .scientific_workspace import plan
    from .pdf_reference_lesson import generate
    if not payload.consent_external or payload.ai_mode not in ("cloud","hybrid") or os.getenv("DECLIC_LOCAL_ONLY")=="1":raise HTTPException(403,"Cloud consent required")
    if payload.gemini_model and not valid_gemini_id(payload.gemini_model):raise HTTPException(422,"Invalid Gemini model")
    owned_doc(payload.document_id,user["id"])
    row=one("SELECT data FROM documents WHERE id=? AND user_id=?",(payload.document_id,user["id"]))
    try:
        action,original=await plan(user["id"],payload.lesson_id,payload.document_id,payload.question,payload.phase,payload.history,payload.lang,payload.ai_mode,payload.gemini_model)
        if action["action"]=="motion":
            import json
            from .pdf_reference_lesson import private_root
            current=json.loads((private_root(user["id"])/payload.lesson_id/"result.json").read_text(encoding="utf-8"))
            if current.get("external_static"):
                raise ValueError("The current external reference is static; no verified motion solver is attached. Original geometry retained.")
            pages=all_rows("SELECT page,content FROM document_pages WHERE document_id=? ORDER BY page",(payload.document_id,))
            task=action["task"]+"\nUser instruction: "+payload.question
            revision=await asyncio.to_thread(generate,user["id"],payload.document_id,task,pages,hashlib.sha256(row["data"]).hexdigest(),payload.source_page,payload.gemini_model,lang=payload.lang,history=payload.history,parent_lesson=payload.lesson_id)
            action["revision"]=revision
        elif action["action"]=="retrieve":
            from .package_model_discovery import Discovery
            discovery=Discovery();candidates=discovery.search(action["query"])["curated_models"]
            action["candidates"]=[{k:v for k,v in discovery.inspect(c["id"]).items() if k in ("id","name","source_url","license","loadable")} for c in candidates[:6]]
            action["retrieval_status"]="Candidates only; missing internal geometry and compatibility not verified. Original model retained."
        return action
    except (ValueError,KeyError,OSError) as exc:raise HTTPException(422,str(exc)) from None
    except RuntimeError as exc:raise HTTPException(503,str(exc)) from None

@app.get('/api/pdf-reference-lesson/{lesson_id}/{kind}')
def pdf_reference_lesson_asset(lesson_id:str,kind:str,user=Depends(user_from_token)):
    from .pdf_reference_lesson import asset
    try:path=asset(user["id"],lesson_id,kind)
    except ValueError:raise HTTPException(404,"Lesson asset unavailable") from None
    return FileResponse(path,media_type="model/gltf-binary" if kind=="model" else "application/json",headers={"Cache-Control":"private, no-store"})

class SolverAuthorRequest(ReferenceLookup):
    consent_external: bool = False

@app.post('/api/solver-author')
async def solver_author(payload:SolverAuthorRequest,user=Depends(user_from_token)):
    if not os.getenv("DECLIC_AUTHOR_DIR"):raise HTTPException(404,"Experimental authoring disabled")
    if not payload.consent_external:raise HTTPException(403,"Explicit consent to send selected PDF content to Gemini is required")
    owned_doc(payload.document_id,user['id'])
    row=one("SELECT data FROM documents WHERE id=? AND user_id=?",(payload.document_id,user['id']))
    from .solver_author import author,new_output,write
    out=new_output(user['id'])
    try:result=await author(row['data'],payload.question,out)
    except ValueError as e:raise HTTPException(422,str(e)) from None
    if result['status']=='generated':
        result['id']=out.name
        result['descriptor']={'id':out.name,'label':result['title'],'scope':'AI-authored simulation; '+('; '.join(result['assumptions']) or 'See source for parameters.'),'animated':True,'generated':True,'source_url':'/api/documents/'+payload.document_id}
    write(out/'result.json',result)
    return result

@app.get('/api/solver-author/{model_id}/{kind}')
def solver_asset(model_id:str,kind:str,user=Depends(user_from_token)):
    import re
    from .solver_author import private_root
    if not os.getenv("DECLIC_AUTHOR_DIR") or not re.fullmatch(r"[a-f0-9]{32}",model_id) or kind not in ('model','track','plan','metrics'):raise HTTPException(404,"Unknown generated asset")
    path=private_root(user['id'])/model_id/({'model':'model.glb','track':'track.json','plan':'plan.json','metrics':'metrics.json'}[kind])
    if not path.is_file() or path.stat().st_size>32*1024*1024:raise HTTPException(404,"Generated asset unavailable")
    return FileResponse(path,media_type="model/gltf-binary" if kind=="model" else "application/json",headers={"Cache-Control":"private, no-store"})

@app.get('/api/reference-models/{model_id}/{kind}')
def reference_model_asset(model_id: str,kind: str,_user=Depends(user_from_token)):
    from .reference_library import asset
    return asset(model_id,kind)


def owned_challenge(cid: str, uid: str) -> dict:
    row = one('SELECT * FROM challenges WHERE id=? AND user_id=?', (cid, uid))
    if not row:
        raise HTTPException(404, 'Exercice introuvable')
    return row


def owned_doc(did: str, uid: str) -> dict:
    row = one('SELECT id,title,subject,page_count,created_at FROM documents WHERE id=? AND user_id=?', (did, uid))
    if not row:
        raise HTTPException(404, 'Document introuvable')
    return row


def beam_for(row: dict) -> Beam:
    return Beam(row['length'], row['load'], row['position'], row['udl'])


def basic_challenge(row: dict) -> dict:
    return {k: row[k] for k in ('id', 'kind', 'length', 'load', 'position', 'udl', 'created_at')}


def record_attempt(user_id, challenge_id, stage, concept, correct, misconception, answer) -> bool:
    # A stage is immutable: submitting again must not erase earlier mistakes.
    try:
        with db() as con:
            con.execute('INSERT INTO attempts(id,user_id,challenge_id,stage,concept,correct,misconception,input,created_at) VALUES(?,?,?,?,?,?,?,?,?)',
                (uuid.uuid4().hex,user_id,challenge_id,stage,concept,int(correct),misconception,answer,now()))
        return True
    except sqlite3.IntegrityError:
        return False


@app.get('/')
def homepage():
    return FileResponse(STATIC / 'index.html')


@app.get('/api/health')
def health():
    from .speech_stream import capabilities
    return {'status':'ok','version':'0.1.0','calculation_engine':'deterministic','ai':{**ai_status(),'local_only':local_generation_allowed(),'modes':configured_modes()},'speech':capabilities()}


@app.post('/api/auth/register', status_code=201)
def register(payload: Register):
    try:
        uid = create_user(payload.name.strip(),str(payload.email),payload.password)
    except sqlite3.IntegrityError:
        raise HTTPException(409, 'Adresse email déjà utilisée') from None
    return {'token':create_session(uid),'user':{'id':uid,'name':payload.name.strip(),'email':str(payload.email)}}


@app.post('/api/auth/login')
def login(payload: Login):
    u = one('SELECT * FROM users WHERE email=?', (str(payload.email).lower(),))
    if not u or not u['password_hash'] or not verify_password(payload.password,u['password_hash']):
        raise HTTPException(401, 'Identifiants incorrects')
    return {'token':create_session(u['id']),'user':{'id':u['id'],'name':u['name'],'email':u['email']}}


@app.post('/api/auth/demo')
def demo():
    # Deliberately isolates each demo session; does not impersonate any learner.
    uid = create_user('Étudiant démo',f'demo-{uuid.uuid4().hex}@example.invalid')
    return {'token':create_session(uid),'user':{'id':uid,'name':'Étudiant démo','demo':True}}


@app.post('/api/auth/logout')
def logout(authorization: str | None = Header(default=None), user=Depends(user_from_token)):
    import hashlib
    with db() as con:
        con.execute('DELETE FROM sessions WHERE token_hash=?',(hashlib.sha256(authorization[7:].encode()).hexdigest(),))
    return {'ok':True}


@app.get('/api/me')
def me(user=Depends(user_from_token)):
    return {'id':user['id'],'name':user['name'],'email':user['email'],'exam_date':user['exam_date']}


@app.put('/api/preferences')
def preferences(payload: Preferences,user=Depends(user_from_token)):
    with db() as con:
        con.execute('UPDATE users SET exam_date=? WHERE id=?', (payload.exam_date,user['id']))
    return {'ok':True,'exam_date':payload.exam_date}


@app.get('/api/dashboard')
def dashboard(user=Depends(user_from_token)):
    p=profile(user['id'],user['exam_date'])
    docs=all_rows('SELECT id,title,subject,page_count,created_at FROM documents WHERE user_id=? ORDER BY created_at DESC', (user['id'],))
    usage=one('SELECT COALESCE(SUM(seconds),0) AS active_seconds,COUNT(DISTINCT document_id) AS opened_documents FROM reading_events WHERE user_id=? AND activity=?',(user['id'],'active'))
    return {'profile':p,'course_review':course_review(user['id']),'topic_review':topic_review(user['id']),'concept_review':concept_review(user['id']),'resources':resources_for(p),'documents':docs,'reading':usage,'user':{'name':user['name'],'exam_date':user['exam_date']}}


@app.get('/api/graph')
def graph(user=Depends(user_from_token)):
    return {'nodes':CONCEPTS,'links':[
        {'source':'force_balance','target':'support_reactions'},
        {'source':'moment_equilibrium','target':'support_reactions'},
        {'source':'support_reactions','target':'load_transfer'},
        {'source':'force_balance','target':'moment_equilibrium'}]}


@app.post('/api/challenges', status_code=201)
def create_challenge(payload: ChallengeRequest, user=Depends(user_from_token)):
    if payload.kind == 'transfer' and not one("SELECT p.id FROM attempts p JOIN attempts e ON e.user_id=p.user_id AND e.challenge_id=p.challenge_id AND e.stage='explanation' WHERE p.user_id=? AND p.stage='practice' LIMIT 1",(user['id'],)):
        raise HTTPException(409,'Terminez un exercice et son explication avant le test de transfert')
    if payload.length is not None:
        length=payload.length
    else:
        length=float(random.choice([6,8,10,12]))
    load=payload.load if payload.load is not None else float(random.choice([8,12,16,20]))
    position=payload.position if payload.position is not None else round(length * random.choice([0.25,0.35,0.6,0.75]),2)
    udl=payload.udl if payload.udl is not None else float(random.choice([0,0,2,4]))
    try:
        b=Beam(length,load,position,udl)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    if payload.kind=='transfer' and one('SELECT id FROM challenges WHERE user_id=? AND length=? AND load=? AND position=? AND udl=?',(user['id'],b.length,b.load,b.position,b.udl)):
        if any(v is not None for v in (payload.length,payload.load,payload.position,payload.udl)):
            raise HTTPException(409,'Choisis une configuration réellement inédite')
        for _ in range(80):
            length=float(random.choice([6,8,10,12,14,16,18,20]))
            load=float(random.choice([8,12,16,20,24,28,32]))
            position=round(length*random.choice([.2,.25,.35,.45,.6,.7,.75,.8]),2)
            udl=float(random.choice([0,2,4,6]))
            b=Beam(length,load,position,udl)
            if not one('SELECT id FROM challenges WHERE user_id=? AND length=? AND load=? AND position=? AND udl=?',(user['id'],length,load,position,udl)):
                break
        else:
            raise HTTPException(409,'Impossible de générer un cas inédit')
    if not b.validate_equilibrium():
        raise HTTPException(500,'Échec de vérification statique')
    cid=uuid.uuid4().hex
    with db() as con:
        con.execute('INSERT INTO challenges(id,user_id,kind,length,load,position,udl,created_at) VALUES(?,?,?,?,?,?,?,?)',(cid,user['id'],payload.kind,length,load,position,udl,now()))
    return {'challenge':{'id':cid,'kind':payload.kind,'length':length,'load':load,'position':position,'udl':udl},'stage':'predict'}


@app.get('/api/challenges/current')
def current_challenge(user=Depends(user_from_token)):
    row=one('SELECT * FROM challenges WHERE user_id=? ORDER BY created_at DESC LIMIT 1',(user['id'],))
    if not row:
        return {'challenge':None,'attempts':[]}
    attempts=all_rows('SELECT stage,concept,correct,misconception,input,created_at FROM attempts WHERE user_id=? AND challenge_id=? ORDER BY created_at',(user['id'],row['id']))
    result={'challenge':basic_challenge(row),'attempts':attempts}
    solved=next((a for a in attempts if a['stage'] in ('practice','transfer')),None)
    if solved:
        b=beam_for(row)
        result['solution']=b.overview()
        result['expected']={'ra':round(b.ra,3),'rb':round(b.rb,3)}
        result['feedback_fr']=MISTAKES_FR.get(solved['misconception'],'Les deux équations d’équilibre sont vérifiées.')
        result['feedback_en']=MISTAKES_EN.get(solved['misconception'],'Both equilibrium equations are satisfied.')
    return result


@app.get('/api/challenges/{challenge_id}')
def get_challenge(challenge_id: str,user=Depends(user_from_token)):
    row=owned_challenge(challenge_id,user['id'])
    attempts=all_rows('SELECT stage,concept,correct,misconception,created_at FROM attempts WHERE user_id=? AND challenge_id=? ORDER BY created_at', (user['id'],challenge_id))
    return {'challenge':basic_challenge(row),'attempts':attempts}


@app.post('/api/challenges/{challenge_id}/predict')
def predict(challenge_id: str,payload: Prediction,user=Depends(user_from_token)):
    row=owned_challenge(challenge_id,user['id'])
    b=beam_for(row)
    expected=b.expected_prediction()
    correct=payload.answer==expected
    misconception=None if correct else 'symmetry_assumption' if payload.answer=='equal' else 'moment_equilibrium'
    saved=record_attempt(user['id'],challenge_id,'prediction','support_reactions',correct,misconception,payload.answer)
    if not saved:
        raise HTTPException(409,'Prévision déjà enregistrée')
    return {'correct':correct,'expected':expected,'feedback':'Prédiction correcte : passe aux équations.' if correct else 'Observe le côté le plus proche de la charge : sa réaction est généralement plus élevée.','feedback_en':'Correct prediction. Proceed to the equations.' if correct else 'Observe which support is closer to the point load.'}


@app.post('/api/challenges/{challenge_id}/submit')
def submit(challenge_id: str,payload: Submission,user=Depends(user_from_token)):
    row=owned_challenge(challenge_id,user['id'])
    if payload.stage=='transfer' and row['kind']!='transfer':
        raise HTTPException(422,'Utilise un nouvel exercice de transfert')
    if payload.stage=='practice' and row['kind']=='transfer':
        raise HTTPException(422,'Exercice réservé au transfert')
    if not one('SELECT id FROM attempts WHERE user_id=? AND challenge_id=? AND stage=?',(user['id'],challenge_id,'prediction')):
        raise HTTPException(409,'Commence par une prévision')
    b=beam_for(row)
    verdict=b.check(payload.ra,payload.rb)
    concept= 'force_balance' if verdict['misconception'] in ('force_balance','forgot_distributed_load') else 'moment_equilibrium' if verdict['misconception'] in ('moment_equilibrium','moment_arms_reversed','symmetry_assumption') else 'load_transfer' if payload.stage=='transfer' else 'support_reactions'
    saved=record_attempt(user['id'],challenge_id,payload.stage,concept,verdict['correct'],verdict['misconception'],f'{payload.ra}|{payload.rb}')
    if not saved:
        raise HTTPException(409,'Tentative déjà enregistrée ; crée un nouvel exercice')
    explanation = MISTAKES_FR.get(verdict['misconception'],'Très bien : les deux équations d’équilibre sont vérifiées.')
    return {**verdict,'expected':{'ra':round(b.ra,3),'rb':round(b.rb,3)},'explanation':explanation,'explanation_en':MISTAKES_EN.get(verdict['misconception'],'Well done: both equilibrium equations are satisfied.'),'solution':b.overview(), 'profile':profile(user['id'],user['exam_date'])}


@app.post('/api/challenges/{challenge_id}/explain')
def explain(challenge_id: str,payload: Explanation,user=Depends(user_from_token)):
    owned_challenge(challenge_id,user['id'])
    if not one('SELECT id FROM attempts WHERE user_id=? AND challenge_id=? AND stage IN (?,?)',(user['id'],challenge_id,'practice','transfer')):
        raise HTTPException(409,'Résous les équations avant de les expliquer')
    result=explanation_check(payload.text,payload.lang)
    saved=record_attempt(user['id'],challenge_id,'explanation','moment_equilibrium',result['quality']=='complete',None if result['quality']=='complete' else 'incomplete_reasoning',payload.text)
    if not saved:
        raise HTTPException(409,'Explication déjà soumise ; essaie un autre exercice')
    return {**result,'note':'Checklist pédagogique basée sur des indices textuels, pas une notation de vérité.'}


@app.get('/api/study-plan')
def learner_study_plan(minutes:int=Query(30,ge=10,le=120),user=Depends(user_from_token)):
    return study_plan(profile(user['id'],user['exam_date']),minutes)

@app.get('/api/resources')
def resources(user=Depends(user_from_token)):
    return {'items':resources_for(profile(user['id'],user['exam_date'])),'curated':True}


@app.get('/api/documents')
def list_documents(user=Depends(user_from_token)):
    return {'documents':all_rows('SELECT id,title,subject,page_count,created_at FROM documents WHERE user_id=? ORDER BY created_at DESC',(user['id'],))}


@app.post('/api/documents', status_code=201)
async def upload_document(file: UploadFile = File(...),subject: str = Form('RDM2',max_length=50),user=Depends(user_from_token)):
    if not file.filename or not file.filename.lower().endswith('.pdf'):
        raise HTTPException(415,'Seuls les fichiers PDF sont acceptés')
    try:
        if file.size is not None and file.size>MAX_PDF:
            raise HTTPException(413,f'PDF trop volumineux ({MAX_PDF_MIB} MiB max)')
        data=await file.read(MAX_PDF+1)
    finally:
        await file.close()
    if len(data)>MAX_PDF:
        raise HTTPException(413,f'PDF trop volumineux ({MAX_PDF_MIB} MiB max)')
    if not data.startswith(b'%PDF-'):
        raise HTTPException(415,'Le fichier ne semble pas être un PDF')
    try:
        pdf=fitz.open(stream=data,filetype='pdf')
        if pdf.needs_pass:
            raise HTTPException(422,'Les PDF chiffrés ne sont pas acceptés')
        if pdf.page_count==0 or pdf.page_count>MAX_PAGES:
            raise HTTPException(422,f'Le document doit contenir entre 1 et {MAX_PAGES} pages')
        pdf.close()
        import asyncio
        from .ocr import extract_pages
        pages,methods=await asyncio.to_thread(extract_pages,data)
        count=len(pages)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422,'PDF illisible') from None
    did=uuid.uuid4().hex
    title=Path(file.filename.replace('\\','/')).name[:160]
    with db() as con:
        con.execute('INSERT INTO documents(id,user_id,title,subject,data,page_count,created_at) VALUES(?,?,?,?,?,?,?)',(did,user['id'],title,subject[:50],data,count,now()))
        con.executemany('INSERT INTO document_pages(document_id,page,content) VALUES(?,?,?)',[(did,p,text) for p,text in pages])
        con.executemany('INSERT INTO page_extraction(document_id,page,method) VALUES(?,?,?)',[(did,p,m) for p,m in methods])
    return {'id':did,'title':title,'page_count':count,'indexed_pages':sum(bool(t.strip()) for _,t in pages),'extraction':[{'page':p,'method':m} for p,m in methods]}


@app.post('/api/documents/{document_id}/pages/{page}/ocr')
def retry_page_ocr(document_id:str,page:int,user=Depends(user_from_token)):
    """Explicitly retry a deferred or unreadable page, without replacing native text."""
    from .ocr import extract_pages
    d=owned_doc(document_id,user['id'])
    if not 0<=page<d['page_count']:raise HTTPException(404,'Page introuvable')
    existing=one('SELECT content FROM document_pages WHERE document_id=? AND page=?',(document_id,page))
    if existing and existing['content'].strip() and not one("SELECT 1 FROM page_extraction WHERE document_id=? AND page=? AND method IN ('ocr_deferred','ocr_unavailable','ocr_failed','empty')",(document_id,page)):
        raise HTTPException(409,'Cette page contient déjà du texte indexé')
    source=one('SELECT data FROM documents WHERE id=? AND user_id=?',(document_id,user['id']))
    if not source:raise HTTPException(404,'Document introuvable')
    with fitz.open(stream=source['data'],filetype='pdf') as pdf, fitz.open() as single:
        single.insert_pdf(pdf,from_page=page,to_page=page)
        pages,methods=extract_pages(single.tobytes(),max_ocr=1,deadline_seconds=10)
    content=pages[0][1];method=methods[0][1]
    with db() as con:
        if not con.execute("UPDATE document_pages SET content=? WHERE document_id=? AND page=? AND EXISTS (SELECT 1 FROM documents WHERE id=? AND user_id=?)",(content,document_id,page,document_id,user['id'])).rowcount:
            raise HTTPException(404,'Document introuvable')
        con.execute("INSERT INTO page_extraction(document_id,page,method) VALUES(?,?,?) ON CONFLICT(document_id,page) DO UPDATE SET method=excluded.method",(document_id,page,method))
    return {'page':page,'method':method,'content':content}


@app.get('/api/documents/{document_id}/pdf')
def download_document(document_id:str,user=Depends(user_from_token)):
    owned_doc(document_id,user['id'])
    row=one('SELECT data FROM documents WHERE id=? AND user_id=?',(document_id,user['id']))
    return Response(row['data'],media_type='application/pdf',headers={'Content-Disposition':'inline; filename="course.pdf"','Cache-Control':'private, no-store'})


@app.get('/api/documents/{document_id}/pages/{page}/image')
def document_page_image(document_id:str,page:int,scale:float=Query(1.3,ge=.6,le=2),user=Depends(user_from_token)):
    d=owned_doc(document_id,user['id'])
    if not 0<=page<d['page_count']:
        raise HTTPException(404,'Page introuvable')
    data=one('SELECT data FROM documents WHERE id=?',(document_id,))['data']
    with fitz.open(stream=data,filetype='pdf') as pdf:
        p=pdf.load_page(page)
        safe_scale=min(scale, math.sqrt(7_900_000/max(1,p.rect.width*p.rect.height)), 4095/max(1,p.rect.width,p.rect.height))
        pix=p.get_pixmap(matrix=fitz.Matrix(safe_scale,safe_scale),alpha=False)
        content=pix.tobytes('png')
    return Response(content,media_type='image/png',headers={'Cache-Control':'private, no-store'})


@app.get('/api/documents/{document_id}/pages/{page}/text')
def document_page_text(document_id:str,page:int,user=Depends(user_from_token)):
    d=owned_doc(document_id,user['id'])
    if not 0<=page<d['page_count']:
        raise HTTPException(404,'Page introuvable')
    data=one('SELECT content FROM document_pages WHERE document_id=? AND page=?',(document_id,page))
    method=one('SELECT method FROM page_extraction WHERE document_id=? AND page=?',(document_id,page))
    return {'title':d['title'],'page':page,'content':data['content'],'method':method['method'] if method else 'legacy'}


@app.post('/api/documents/{document_id}/events',status_code=201)
def reading_event(document_id:str,payload:ReadingEvent,user=Depends(user_from_token)):
    d=owned_doc(document_id,user['id'])
    if payload.page>=d['page_count']:
        raise HTTPException(422,'Page hors limites')
    if payload.activity!='active' and payload.seconds!=0:
        raise HTTPException(422,'Durée réservée aux événements actifs')
    with db() as con:
        con.execute('BEGIN IMMEDIATE')
        if payload.event_id:
            previous=con.execute("SELECT document_id,page,activity,seconds,session_id FROM reading_events WHERE user_id=? AND event_id=?",(user['id'],payload.event_id)).fetchone()
            if previous:
                if tuple(previous)!=(document_id,payload.page,payload.activity,payload.seconds,payload.session_id):
                    raise HTTPException(409,'Event ID already used with different data')
                return {'recorded':True,'duplicate':True}
        con.execute('INSERT INTO reading_events(user_id,document_id,page,activity,seconds,created_at,event_id,session_id) VALUES(?,?,?,?,?,?,?,?)',(user['id'],document_id,payload.page,payload.activity,payload.seconds,now(),payload.event_id,payload.session_id))
    return {'recorded':True}


@app.get('/api/documents/{document_id}/analytics')
def document_analytics(document_id:str,user=Depends(user_from_token)):
    d=owned_doc(document_id,user['id'])
    bypage=all_rows('SELECT page,SUM(CASE WHEN activity=? THEN seconds ELSE 0 END) AS seconds,COUNT(*) AS events,MAX(CASE WHEN activity IN (?,?) THEN 1 ELSE 0 END) AS viewed FROM reading_events WHERE user_id=? AND document_id=? GROUP BY page ORDER BY page',('active','view','revisit',user['id'],document_id))
    pages={x['page']:x for x in bypage}
    items=[{'page':n,'seconds':int(pages.get(n,{}).get('seconds') or 0),'viewed':bool(pages.get(n,{}).get('viewed'))} for n in range(d['page_count'])]
    days=all_rows("SELECT substr(created_at,1,10) AS day,SUM(CASE WHEN activity='active' THEN seconds ELSE 0 END) AS seconds,COUNT(DISTINCT CASE WHEN activity IN ('view','revisit') THEN page END) AS visited FROM reading_events WHERE user_id=? AND document_id=? GROUP BY day ORDER BY day DESC LIMIT 30",(user['id'],document_id))
    sessions=all_rows("SELECT session_id, MIN(created_at) AS first_received, MAX(created_at) AS last_received, SUM(seconds) AS seconds, COUNT(DISTINCT CASE WHEN activity IN ('view','revisit') THEN page END) AS pages FROM reading_events WHERE user_id=? AND document_id=? AND session_id IS NOT NULL GROUP BY session_id ORDER BY MAX(created_at) DESC LIMIT 30",(user['id'],document_id))
    return {'document':d,'pages':items,'daily_activity':list(reversed(days)),'sessions':sessions,'total_seconds':sum(x['seconds'] for x in items),'pages_visited':sum(x['viewed'] for x in items),'note':'Temps estimé à partir des intervalles actifs dans le lecteur DÉCLIC ; il ne prouve pas l’attention ni la compréhension.'}


@app.post('/api/coach')
async def tutor(payload:CoachRequest,user=Depends(user_from_token)):
    if payload.challenge_id:
        row=owned_challenge(payload.challenge_id,user['id'])
        b=beam_for(row)
        attempted=bool(one('SELECT id FROM attempts WHERE user_id=? AND challenge_id=? AND stage IN (?,?)',(user['id'],payload.challenge_id,'practice','transfer')))
    else:
        b=Beam()
        attempted=False
    if payload.challenge_id and row['kind']=='transfer' and not attempted:
        return {'mode':'guided_offline','answer':'Termine ton essai indépendant avant de demander une aide liée à cet exercice.' if payload.lang=='fr' else 'Finish your independent attempt before requesting help with this exercise.','sources':[],'notice':'Évaluation indépendante' if payload.lang=='fr' else 'Independent assessment'}
    pages=all_rows('SELECT d.id AS document_id,d.title,p.page,p.content FROM document_pages p JOIN documents d ON d.id=p.document_id WHERE d.user_id=? LIMIT 900',(user['id'],))
    sources=search_sources(pages,payload.question)
    with use_mode(payload.ai_mode,payload.consent_external) as effective:
        if effective=="disabled":
            result=fallback_help(payload.question,b,payload.lang,sources)
            result["notice"]="Aucun partage externe sans consentement." if payload.lang=="fr" else "No external sharing without consent."
            return result
        return await coach(payload.question,b,payload.lang,sources,reveal=attempted)



class StudioTurn(BaseModel):
    role: str = Field(pattern='^(student|tutor)$')
    text: str = Field(min_length=1,max_length=1600)

async def verify_studio_model(model,ai_mode,consent):
    if model is None:return
    if not consent or ai_mode not in ("cloud","hybrid") or os.getenv("DECLIC_LOCAL_ONLY")=="1":
        raise HTTPException(403,"Fixed Gemini selection requires external AI consent and cloud/hybrid mode")
    if not valid_gemini_id(model):
        raise HTTPException(422,"Invalid Gemini model identifier")
    catalog=await list_gemini_models()
    if catalog["status"]!="listed":
        raise HTTPException(503,"Gemini model discovery unavailable; no alternate model selected")
    if model not in {r["id"] for r in catalog["models"]}:
        raise HTTPException(422,"Selected Gemini model is not in the authenticated generation catalog; refresh models")

@app.get('/api/providers/gemini/models')
async def gemini_models(user=Depends(user_from_token)):
    return await list_gemini_models(refresh=True)

class StudioRequest(BaseModel):
    gemini_model: str | None = Field(default=None,max_length=147)
    presentation: str = Field(default='2d',pattern='^(2d|3d|auto|custom3d)$')
    experiment_context: str = Field(default="",max_length=14000)
    document_id: str | None = None
    source_page: int | None = Field(None,ge=0,le=119)
    deep_context: bool = False
    automatic_context: bool = False
    page_images: bool = False
    visual_mode: str | None = Field(None,pattern='^(auto|local|cloud)$')
    question: str = Field(min_length=3,max_length=800)
    challenge_id: str | None = None
    lang: str = Field(default='fr',pattern='^(fr|en|ar)$')
    consent_external: bool = False
    ai_mode: str = Field(default='hybrid',pattern='^(local|cloud|hybrid|ollama_cloud)$')
    history: list[StudioTurn] = Field(default_factory=list,max_length=8)
    generative: bool = False

class VisualInspectRequest(BaseModel):
    gemini_model: str | None = Field(default=None,max_length=147)
    fresh: bool = False
    document_id: str
    page: int = Field(ge=0,le=119)
    question: str = Field(default="Describe this page's visual features",max_length=800)
    visual_mode: str = Field("auto",pattern="^(auto|local|cloud)$")
    page_images: bool = False
    consent_external: bool = False
    ai_mode: str = Field("hybrid",pattern="^(local|cloud|hybrid|ollama_cloud)$")

@app.post('/api/studio/visual-inspect')
async def studio_visual_inspect(payload:VisualInspectRequest,request:Request,user=Depends(user_from_token)):
    from .studio_context import visual_context
    from .cancellation import until_disconnect
    doc=one("SELECT id,page_count FROM documents WHERE id=? AND user_id=?",(payload.document_id,user["id"]))
    if not doc:raise HTTPException(404,"Selected PDF not found")
    if payload.page>=doc["page_count"]:raise HTTPException(422,"Page outside PDF")
    source={"document_id":payload.document_id,"page":payload.page}
    await verify_studio_model(payload.gemini_model,payload.ai_mode,payload.consent_external)
    with use_mode(payload.ai_mode,payload.consent_external,payload.gemini_model):
        meta=await until_disconnect(request,visual_context(user["id"],source,payload.question,payload.visual_mode,payload.consent_external and payload.page_images,payload.fresh))
    return {"visual":meta,"evidence":source}

@app.post('/api/studio')
async def studio(payload:StudioRequest,request:Request,user=Depends(user_from_token)):
    from .cancellation import until_disconnect
    from .studio import teach
    row=owned_challenge(payload.challenge_id,user['id']) if payload.challenge_id else None
    if row and row['kind']=='transfer' and not one("SELECT id FROM attempts WHERE user_id=? AND challenge_id=? AND stage='transfer'",(user['id'],row['id'])):
        raise HTTPException(409,'Termine ton essai indépendant avant de demander une leçon liée à cet exercice.' if payload.lang=='fr' else 'Finish your independent attempt before requesting a lesson linked to this exercise.')
    b=beam_for(row) if row else Beam()
    from .studio_context import build_context
    history=[x.model_dump() for x in payload.history]
    await verify_studio_model(payload.gemini_model,payload.ai_mode,payload.consent_external)
    if payload.gemini_model and not payload.generative:
        raise HTTPException(422,"Fixed Gemini selection requires original AI generation")
    with use_mode(payload.ai_mode,payload.consent_external,payload.gemini_model) as effective:
        sources,context=await until_disconnect(request,build_context(user['id'],payload.question,payload.document_id,payload.source_page,payload.deep_context,payload.page_images,payload.consent_external,payload.visual_mode,payload.automatic_context))
        enabled=effective!="disabled" and ai_status()["enabled"]
        if payload.generative and enabled:
            from .whiteboard import generate
            if payload.presentation == 'custom3d' and not payload.experiment_context:
                if os.getenv("DECLIC_ENABLE_CUSTOM_3D")!="1":raise HTTPException(403,"Experimental custom 3D disabled; enable DECLIC_ENABLE_CUSTOM_3D=1 only in a test environment.")
                if os.getenv("DECLIC_SCIENTIFIC_LIBRARY")=="1" and os.getenv("DECLIC_LIBRARY_STRUCTURAL")=="1":
                    from .library_structural import generate as generate_library,page_images
                    image_parts=[]
                    if payload.page_images and payload.consent_external and effective in ("cloud","hybrid") and payload.document_id:
                        original=one("SELECT data FROM documents WHERE id=? AND user_id=?",(payload.document_id,user["id"]))
                        if original:
                            try:image_parts=page_images(original["data"],sources,payload.document_id)
                            except (ValueError,RuntimeError):pass
                    result=await until_disconnect(request,generate_library(payload.question,payload.lang,sources,history,image_parts))
                else:
                    from .custom_scene3d import generate as generate_custom
                    result=await until_disconnect(request,generate_custom(payload.question,payload.lang,sources,history))
            elif payload.presentation in ('3d','auto') and not payload.experiment_context:
                from .scene3d import generate as generate_3d
                result=await until_disconnect(request,generate_3d(payload.question,payload.lang,sources,history,payload.presentation))
            else:
                result=await until_disconnect(request,generate(payload.question,payload.lang,sources,history,experiment_context=payload.experiment_context) if payload.experiment_context else generate(payload.question,payload.lang,sources,history))
            if result is not None:
                if payload.gemini_model and (result.get("provider"),result.get("model"))!=("gemini",payload.gemini_model):
                    raise HTTPException(503,"Selected model did not produce this lesson; no alternate output accepted")
                result["retrieval"]=context
                return result
        if payload.gemini_model:
            raise HTTPException(503,"Selected Gemini model did not produce a lesson; no model fallback was used")
        if payload.generative and payload.document_id:
            # Do not show an unrelated built-in beam or invent source-grounded
            # narration when the selected PDF's generative route is unavailable.
            msg={"en":"The selected PDF's generated lesson is temporarily unavailable. Try again or use local source inspection.","fr":"La leçon générée pour le PDF sélectionné est temporairement indisponible. Réessayez ou inspectez la source localement.","ar":"الدرس المولّد للملف المحدد غير متاح مؤقتًا. أعد المحاولة أو افحص المصدر محليًا."}[payload.lang]
            return {"mode":"guided_offline","visual_mode":"unavailable","sources":sources,"retrieval":context,"notice":msg,"steps":[{"scene":"unavailable","title":"Generated lesson unavailable","formula":"—","narration":msg}]}
        result=await until_disconnect(request,teach(payload.question,b,payload.lang,sources,history,enabled))
        result["retrieval"]=context
        result['visual_mode']='predefined'
        if payload.generative:
            result['notice'] += ' · Tableau génératif non disponible' if payload.lang=='fr' else ' · Generative board unavailable'
        return result



@app.post('/api/studio/audio')
async def studio_audio(payload: dict, request:Request,user=Depends(user_from_token)):
    from .cancellation import until_disconnect
    import asyncio
    import json
    from .voice import synthesize_preferred
    text=payload.get('text')
    lang=payload.get('lang','fr')
    cues=payload.get('cues',[])
    if not isinstance(text,str) or not 1<=len(text)<=450 or lang not in ('fr','en','ar') or not isinstance(cues,list) or len(cues)>32:
        raise HTTPException(422,'Invalid narration')
    try:
        audio,marks,backend=await until_disconnect(request,asyncio.wait_for(synthesize_preferred(text,lang,cues,cloud=payload.get('cloud') is True and payload.get('consent_external') is True and payload.get('ai_mode')!='local'),45))
    except (ValueError,TypeError):
        raise HTTPException(422,'Invalid narration or cue')
    except (FileNotFoundError,asyncio.TimeoutError):
        raise HTTPException(503,'Neural voice unavailable')
    return Response(audio,media_type='audio/wav',headers={'Cache-Control':'no-store','X-Studio-Voice':backend,'X-Studio-Cues':json.dumps(marks,separators=(',',':'))})

class StudioReviewRequest(BaseModel):
    question: str = Field(min_length=3,max_length=800)
    steps: list[dict] = Field(min_length=1,max_length=12)
    author_model: str = Field(min_length=1,max_length=200)
    consent_external: bool = False
    ai_mode: str = Field(default='hybrid',pattern='^(local|cloud|hybrid|ollama_cloud)$')

@app.post('/api/studio/review')
async def studio_review(payload:StudioReviewRequest,user=Depends(user_from_token)):
    import json
    from .whiteboard import normalize_hosted_board
    from .reviewer import review
    if not payload.consent_external and payload.ai_mode!='local' and not local_generation_allowed():
        raise HTTPException(403,'External review requires consent')
    try:
        steps,_,_,_=normalize_hosted_board(json.dumps({'steps':payload.steps},ensure_ascii=False))
    except (ValueError,TypeError,KeyError):
        raise HTTPException(422,'Invalid visual lesson')
    with use_mode(payload.ai_mode,payload.consent_external):
        return await review(payload.question,steps,payload.author_model)


@app.delete('/api/documents/{document_id}')
def delete_document(document_id:str,user=Depends(user_from_token)):
    from .studio_context import clear_visual_cache
    clear_visual_cache(user['id'],document_id)
    with db() as con:
        # Quiz snapshots may contain course excerpts: remove them on document deletion.
        import json
        for q in con.execute('SELECT id,questions FROM quizzes WHERE user_id=?',(user['id'],)).fetchall():
            if any(x.get('document_id')==document_id for x in json.loads(q['questions'])):
                con.execute('DELETE FROM quizzes WHERE id=?',(q['id'],))
        result=con.execute('DELETE FROM documents WHERE id=? AND user_id=?',(document_id,user['id']))
        if not result.rowcount: raise HTTPException(404,'Document introuvable')
    return {'deleted':True}

@app.delete('/api/me')
def delete_account(user=Depends(user_from_token)):
    from .studio_context import clear_visual_cache
    uid=user['id']
    clear_visual_cache(uid)
    with db() as con:
        for table in ('sessions','attempts','reading_events','documents','challenges'):
            con.execute(f'DELETE FROM {table} WHERE user_id=?',(uid,))
        con.execute('DELETE FROM users WHERE id=?',(uid,))
    return {'deleted':True}


def local_generation_allowed():
    from .providers import local_only,local_model
    return local_only() and bool(local_model())

from .advanced_beam import BeamCase, analyze as analyze_beam
@app.post('/api/lab/advanced-beam')
def advanced_beam(payload:BeamCase,user=Depends(user_from_token)):
    try:return analyze_beam(payload)
    except (ValueError,ArithmeticError) as exc:raise HTTPException(422,str(exc)) from None

from .truss import TrussCase, solve as solve_truss
@app.post('/api/lab/truss')
def truss(payload:TrussCase,user=Depends(user_from_token)):
    try:return solve_truss(payload)
    except (ValueError,ArithmeticError) as exc:raise HTTPException(422,str(exc)) from None

from .answer_ocr import install as install_answer_ocr
install_answer_ocr(app,user_from_token)
from .formative import install as install_formative
install_formative(app,user_from_token)
from .course_tools import install as install_course_tools
install_course_tools(app,user_from_token)

from .class_assignments import install as install_assignments
install_assignments(app,user_from_token)

from .speech_stream import install as install_speech_stream
install_speech_stream(app)


@app.get('/api/providers/status')
async def providers_status(user=Depends(user_from_token)):
    from .providers import provider_status
    return await provider_status()

from .course_lab import install as install_course_lab
install_course_lab(app,user_from_token)

class ExperimentRequest(BaseModel):
    gemini_model: str | None = Field(default=None,max_length=147)
    document_id: str | None = None
    source_page: int | None = Field(None,ge=0,le=119)
    deep_context: bool = False
    automatic_context: bool = False
    page_images: bool = False
    visual_mode: str | None = Field(None,pattern='^(auto|local|cloud)$')
    challenge_id: str | None = None
    question: str = Field(min_length=3,max_length=800)
    lesson: str = Field(default='',max_length=2400)
    lang: str = Field(default='fr',pattern='^(fr|en|ar)$')
    consent_external: bool = False
    ai_mode: str = Field(default='hybrid',pattern='^(local|cloud|hybrid|ollama_cloud)$')

@app.post('/api/studio/experiment')
async def studio_experiment(payload:ExperimentRequest,request:Request,user=Depends(user_from_token)):
    from .experiments import generate
    from .cancellation import until_disconnect
    row=owned_challenge(payload.challenge_id,user['id']) if payload.challenge_id else None
    if row and row['kind']=='transfer' and not one("SELECT id FROM attempts WHERE user_id=? AND challenge_id=? AND stage='transfer'",(user['id'],row['id'])):
        raise HTTPException(409,'Complete your independent attempt before requesting a linked experiment.')
    from .studio_context import build_context
    await verify_studio_model(payload.gemini_model,payload.ai_mode,payload.consent_external)
    with use_mode(payload.ai_mode,payload.consent_external,payload.gemini_model) as effective:
        if effective=='disabled' or not ai_status()['enabled']:
            raise HTTPException(403,'AI unavailable or external consent required')
        sources,context=await until_disconnect(request,build_context(user['id'],payload.question,payload.document_id,payload.source_page,payload.deep_context,payload.page_images,payload.consent_external,payload.visual_mode,payload.automatic_context))
        result=await until_disconnect(request,generate(payload.question,payload.lesson,payload.lang,sources))
        if result is None:
            raise HTTPException(503,'Selected Gemini model did not produce an experiment; no model fallback was used' if payload.gemini_model else 'Interactive experiment unavailable; try a built-in model')
        if payload.gemini_model and (result.get("provider"),result.get("model"))!=("gemini",payload.gemini_model):
            raise HTTPException(503,"Selected model did not produce this experiment; no alternate output accepted")
        result["sources"]=sources
        result["retrieval"]=context
        return result



from .curriculum import install as install_curriculum
install_curriculum(app,user_from_token)

from .vision_ocr import install as install_vision_ocr
install_vision_ocr(app,user_from_token)
