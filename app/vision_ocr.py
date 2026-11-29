"""Opt-in visual transcription of handwriting and equations. Original source retained."""
import asyncio,base64,io,json,math,os,logging
import fitz,httpx
from PIL import Image,ImageOps,UnidentifiedImageError
from fastapi import Depends,HTTPException,Request,UploadFile,File,Form
from pydantic import BaseModel,Field
from .storage import one,db
from .cancellation import until_disconnect
from .providers import use_mode,local_only,candidates,_ready,_limit

class Options(BaseModel):
    ai_mode:str=Field("hybrid",pattern="^(local|cloud|hybrid|ollama_cloud)$")
    consent_external:bool=False
    lang:str=Field("en",pattern="^(fr|en|ar)$")
class Confirm(BaseModel):
    text:str=Field(min_length=1,max_length=20000)

def normalize_image(raw):
    if len(raw)>8_000_000:raise ValueError("Image too large")
    try:
        with Image.open(io.BytesIO(raw)) as src:
            if src.format not in ("PNG","JPEG","WEBP") or src.width*src.height>14_000_000:raise ValueError("Unsupported image")
            im=ImageOps.exif_transpose(src).convert("RGB");im.thumbnail((2600,2600))
            out=io.BytesIO();im.save(out,format="PNG");return out.getvalue()
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError) as e:raise ValueError("Invalid image") from e

def parse_ocr(raw):
    if not isinstance(raw,str) or not raw.strip():raise ValueError("Empty transcription")
    raw=raw.strip()
    obj=None
    try:
        start=raw.index("{");obj,_=json.JSONDecoder().raw_decode(raw[start:])
    except (ValueError,TypeError):pass
    if isinstance(obj,dict):
        text=obj.get("text",obj.get("transcription",obj.get("content")))
        uncertain=obj.get("uncertain",[])
    else:
        if raw.startswith(chr(96)*3):
            raw=raw.split("\n",1)[-1].rsplit(chr(96)*3,1)[0].strip()
        if raw.startswith(("{","[")):raise ValueError("Malformed transcription")
        text=raw;uncertain=["Unstructured model response; check against original"]
    if not isinstance(text,str) or not text.strip():raise ValueError("Empty transcription")
    return {"text":text.strip()[:20000],"uncertain":[str(x)[:250] for x in uncertain[:20]] if isinstance(uncertain,list) else [],"requires_review":True}

async def transcribe_visual(data,lang,ai_mode,consent):
    image=base64.b64encode(data).decode()
    prompt=("Transcribe the image faithfully, including handwritten text and mathematical symbols, fractions, superscripts, subscripts, integrals, matrices, Greek letters, and equation layout. Represent equations in LaTeX inside dollar delimiters. Do not solve, correct, expand or invent content. Mark illegible content [unclear]. Return JSON only with text (string) and uncertain (array of short strings). Preserve original language. UI language: "+lang)
    with use_mode(ai_mode,consent) as effective:
        # An explicit local multimodal model can be used without any external transmission.
        vision=os.getenv("DECLIC_OLLAMA_VISION_MODEL","").strip()
        if effective=="disabled" and ai_mode=="hybrid" and vision and "cloud" not in vision.casefold():effective="local"
        if effective=="disabled":raise HTTPException(403,"Select local vision or consent to external image processing")
        async with httpx.AsyncClient(timeout=httpx.Timeout(40,connect=8)) as c:
            if effective in ("local","hybrid") and vision and "cloud" not in vision.casefold():
                try:
                    r=await c.post("http://127.0.0.1:11434/api/chat",json={"model":vision,"messages":[{"role":"user","content":prompt,"images":[image]}],"stream":False,"format":"json"})
                    r.raise_for_status();return {**parse_ocr(r.json()["message"]["content"]),"provider":"ollama","model":vision}
                except (httpx.HTTPError,KeyError,ValueError,TypeError):pass
            if effective=="local" or os.getenv("DECLIC_LOCAL_ONLY")=="1":return None
            if not consent:return None
            # Qwen 3.8 accepts inline images. Never send without consent.
            groq=os.getenv("GROQ_API_KEY","").strip()
            if groq and _ready("groq","qwen/qwen3.8-27b"):
                model="qwen/qwen3.8-27b"
                try:
                    r=await c.post("https://api.groq.com/openai/v1/chat/completions",headers={"Authorization":"Bearer "+groq},json={"model":model,"messages":[{"role":"user","content":[{"type":"text","text":prompt},{"type":"image_url","image_url":{"url":"data:image/png;base64,"+image}}]}],"temperature":0.1,"max_completion_tokens":4000})
                    if r.status_code>=400:_limit("groq",model,r)
                    r.raise_for_status()
                    result=parse_ocr(r.json()["choices"][0]["message"]["content"])
                    logging.getLogger(__name__).info("Vision transcription success provider=groq model=%s",model)
                    return {**result,"provider":"groq","model":model}
                except (httpx.HTTPError,KeyError,ValueError,TypeError,IndexError) as e:
                    logging.getLogger(__name__).warning("Vision transcription failed provider=groq type=%s",type(e).__name__)
            options=[x for x in await candidates(c) if x[0]=="gemini" and _ready(x[0],x[1])]
            for provider,model,key in options[:3]:
                try:
                    r=await c.post("https://generativelanguage.googleapis.com/v1beta/models/"+model+":generateContent",headers={"x-goog-api-key":key},json={"contents":[{"parts":[{"text":prompt},{"inline_data":{"mime_type":"image/png","data":image}}]}],"generationConfig":{"temperature":0.1,"maxOutputTokens":6000,"responseMimeType":"application/json"}})
                    if r.status_code>=400:_limit(provider,model,r)
                    r.raise_for_status()
                    raw=" ".join(p.get("text","") for x in r.json().get("candidates",[]) for p in x.get("content",{}).get("parts",[]) if not p.get("thought"))
                    return {**parse_ocr(raw),"provider":provider,"model":model}
                except (httpx.HTTPError,KeyError,ValueError,TypeError) as e:
                    logging.getLogger(__name__).warning("Vision transcription failed provider=gemini model=%s type=%s",model,type(e).__name__)
                    continue
    return None

def install(app,user_from_token):
    async def run(data,opts,request):
        try:result=await until_disconnect(request,asyncio.wait_for(transcribe_visual(data,opts.lang,opts.ai_mode,opts.consent_external),125))
        except asyncio.TimeoutError:raise HTTPException(503,"Vision transcription timed out") from None
        if not result:raise HTTPException(503,"No vision model available. Configure local vision or retry an external provider.")
        return result
    @app.post("/api/vision-ocr/image")
    async def image(request:Request,file:UploadFile=File(...),ai_mode:str=Form("hybrid"),consent_external:bool=Form(False),lang:str=Form("en"),user=Depends(user_from_token)):
        try:opts=Options(ai_mode=ai_mode,consent_external=consent_external,lang=lang);data=normalize_image(await file.read(8_000_001))
        except ValueError as e:raise HTTPException(422,str(e)) from None
        return await run(data,opts,request)
    @app.post("/api/vision-ocr/{did}/{page}")
    async def page_ocr(did:str,page:int,payload:Options,request:Request,user=Depends(user_from_token)):
        d=one("SELECT data,page_count FROM documents WHERE id=? AND user_id=?",(did,user["id"]))
        if not d or not 0<=page<d["page_count"]:raise HTTPException(404,"Page not found")
        with fitz.open(stream=d["data"],filetype="pdf") as pdf:
            p=pdf[page];scale=min(3.,2600/max(p.rect.width,p.rect.height));data=p.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).tobytes("png")
        return await run(data,payload,request)
    @app.put("/api/vision-ocr/{did}/{page}/confirm")
    def confirm(did:str,page:int,payload:Confirm,user=Depends(user_from_token)):
        # Only student-confirmed text is indexed. Native text and original PDF bytes are retained.
        with db() as con:
            if not con.execute("SELECT 1 FROM documents WHERE id=? AND user_id=? AND page_count>?",(did,user["id"],page)).fetchone() or page<0:raise HTTPException(404,"Page not found")
            con.execute("INSERT INTO reviewed_transcriptions(document_id,page,content) VALUES(?,?,?) ON CONFLICT(document_id,page) DO UPDATE SET content=excluded.content",(did,page,payload.text))
            original=con.execute("SELECT content FROM document_pages WHERE document_id=? AND page=?",(did,page)).fetchone()
            if not original:raise HTTPException(404,"Page not found")
            prior=con.execute("SELECT content FROM original_page_text WHERE document_id=? AND page=?",(did,page)).fetchone()
            if not prior:con.execute("INSERT INTO original_page_text VALUES(?,?,?)",(did,page,original["content"]))
            con.execute("UPDATE document_pages SET content=? WHERE document_id=? AND page=?",(payload.text,did,page))
            con.execute("INSERT INTO page_extraction VALUES(?,?,?) ON CONFLICT(document_id,page) DO UPDATE SET method=excluded.method",(did,page,"reviewed_vision"))
        return {"page":page,"method":"reviewed_vision","content":payload.text}
