"""Opt-in PDF-driven reference lesson; per-user output and bounded single-job prototype."""
import hashlib,json,os,re,signal,subprocess,sys,threading,uuid,shutil
from pathlib import Path
LOCK=threading.Lock()
ROOT=Path(__file__).resolve().parents[1]
def private_root(uid):
    base=os.environ.get("DECLIC_PDF_REFERENCE_DIR")
    if not base:raise ValueError("Experimental PDF reference lessons disabled")
    return Path(base).resolve()/hashlib.sha256(str(uid).encode()).hexdigest()
def source_pages(rows,question,selected=None):
    if not rows:raise ValueError("No indexed document text")
    if selected is not None and not any(r["page"]==selected for r in rows):raise ValueError("Invalid selected page")
    terms=set(re.findall(r"[a-zA-Z0-9]{3,}",question.lower()))-{"the","and","how","what","this","with","from","does","their","during","explain"}
    ranked=sorted(rows,key=lambda r:(-sum(t in r["content"].lower() for t in terms),r["page"]))
    chosen=[]
    for r in ([r for r in rows if r["page"]==selected] if selected is not None else [])+rows[:2]+ranked:
        if r["page"] not in {x["page"] for x in chosen}:chosen.append(r)
        if len(chosen)>=6:break
    result=[{"page":r["page"]+1,"text":r["content"][:4500]} for r in sorted(chosen,key=lambda r:r["page"]) if r["content"].strip()]
    if not result:raise ValueError("No extracted text; scanned/figure-only PDFs are not supported by this experiment")
    return result
def resumable(root,req):
    if not root.is_dir():return None
    for folder in sorted(root.iterdir(),key=lambda p:p.stat().st_mtime,reverse=True):
        if not folder.is_dir() or not re.fullmatch(r"[0-9a-f]{32}",folder.name):continue
        try:
            previous=json.loads((folder/"request.json").read_text(encoding="utf-8"))
            result=json.loads((folder/"result.json").read_text(encoding="utf-8"))
        except (OSError,ValueError):continue
        if previous==req and result.get("status")=="partial" and all((folder/"library"/"focused"/n).is_file() for n in ("model.glb","track.json")):return folder
    return None
def generate(uid,did,question,rows,digest,selected=None,model=None,lang='en',history=None,parent_lesson=None,source_pdf=None):
    if not LOCK.acquire(blocking=False):raise RuntimeError("A scientific lesson is already being generated")
    try:
        pages=source_pages(rows,question,selected)
        req={"document_id":did,"question":question,"document_sha256":digest,"pages":pages,"model":model,"lang":lang,"history":[{"role":str(x.get("role",""))[:16],"text":str(x.get("text",""))[:1600]} for x in (history or []) if isinstance(x,dict) and x.get("role") in ("student","tutor")]}
        if selected is not None:req["selected_source_page"]=selected+1
        if parent_lesson:req["parent_lesson"]=parent_lesson
        out=resumable(private_root(uid),req)
        if out is None:
            out=private_root(uid)/uuid.uuid4().hex
            out.mkdir(parents=True,exist_ok=False)
            if parent_lesson:
                if not re.fullmatch(r"[0-9a-f]{32}",parent_lesson):raise ValueError("Invalid parent lesson")
                parent=private_root(uid)/parent_lesson
                old=json.loads((parent/"request.json").read_text(encoding="utf-8"))
                prior=json.loads((parent/"result.json").read_text(encoding="utf-8"))
                if old["document_id"]!=did or old["document_sha256"]!=digest or prior["status"]!="generated":raise ValueError("Parent model identity mismatch")
                # Copy only immutable discovery evidence; fresh physics on verified cache.
                discovery=parent/"discovery";dest=out/"discovery";dest.mkdir()
                shutil.copy2(discovery/"result.json",dest/"result.json")
                selection=json.loads((discovery/"result.json").read_text())
                name=f"loaded-{selection['loaded'].index(selection['decision']['id'])}"
                (dest/name).mkdir()
                for n in ("inventory.json","package-receipt.json"):shutil.copy2(discovery/name/n,dest/name/n)
            (out/"request.json").write_text(json.dumps(req,ensure_ascii=False),encoding="utf-8")
        env=os.environ.copy()
        env["PYTHONPATH"]=str(ROOT)
        env["DECLIC_REFERENCE_LIBRARY_DIR"]=str(out/"library")
        env.setdefault("DECLIC_AUTHOR_MODEL","gemini-3.5-flash-lite")
        if model:
            env["DECLIC_AUTHOR_MODEL"]=model
            env["DECLIC_GEMINI_FALLBACK_MODELS"]=""
        env.setdefault("MUJOCO_GL","osmesa" if sys.platform.startswith("linux") else "glfw")
        env.setdefault("OPENBLAS_NUM_THREADS","2")
        # Interactive playback uses the exact solver track, not offline PNG/MP4 proof.
        env.setdefault("DECLIC_NATIVE_FRAME_PROOF","0")
        # Owner-scoped original PDF is needed only by the existing native author.
        # Remove the temporary copy even if the subprocess fails or times out.
        source=out/"source-input.pdf"
        try:
            if source_pdf is not None:
                if hashlib.sha256(source_pdf).hexdigest()!=digest:raise ValueError("PDF source digest mismatch")
                source.write_bytes(source_pdf)
            with (out/"execution.log").open("ab") as log:
                p=subprocess.Popen([sys.executable,"scripts/pdf_reference_lesson.py",str(out)],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=os.name=="posix")
                try:code=p.wait(timeout=900)
                except subprocess.TimeoutExpired:
                    if os.name=="posix":os.killpg(p.pid,signal.SIGKILL)
                    else:p.kill()
                    p.wait()
                    if not (out/"result.json").is_file():raise RuntimeError("Scientific lesson exceeded the execution budget")
                    code=0
        finally:
            source.unlink(missing_ok=True)
        if not (out/"result.json").is_file():raise RuntimeError("Scientific lesson generation failed; no substitute animation was shown")
        result=json.loads((out/"result.json").read_text(encoding="utf-8"))
        if result["status"] in ("generated","partial"):
            result["descriptor"]["id"]=out.name
            result["descriptor"]["native_pdf"]=True
            result["descriptor"]["document_id"]=did
        return result
    finally:LOCK.release()
def asset(uid,lesson_id,kind):
    if not re.fullmatch(r"[0-9a-f]{32}",lesson_id) or kind not in ("model","track"):raise ValueError("Invalid lesson asset")
    root=private_root(uid)/lesson_id
    if not (root/"result.json").is_file():raise ValueError("Lesson unavailable")
    result=json.loads((root/"result.json").read_text(encoding="utf-8"))
    if result.get("status") not in ("generated","partial"):raise ValueError("Lesson unavailable")
    path=root/"library"/"focused"/{"model":"model.glb","track":"track.json"}[kind]
    if not path.is_file() or path.stat().st_size>({"model":32,"track":128}[kind]*1024*1024):raise ValueError("Lesson asset unavailable")
    return path
