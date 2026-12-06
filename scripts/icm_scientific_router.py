"""Deterministic progressive-disclosure context routing for a scientific generator."""
from pathlib import Path
import hashlib,json,re
ROOT=Path(__file__).resolve().parents[1]/"scientific_context"
MAX_CHARS=4200
STAGES={"blueprint":"01-source/CONTEXT.md","geometry":"02-geometry/CONTEXT.md","motion":"03-motion/CONTEXT.md"}
def digest(s):return hashlib.sha256(s.encode("utf-8")).hexdigest()
def stage_of(text):
    if text.startswith("Interpret the actual original PDF"):return "blueprint"
    if text.startswith(("Construct a detailed, recognizable original model","Append ONLY missing declared components","Correct ONLY the failing component module")):return "geometry"
    if text.startswith("Animate the already constructed, locked scene"):return "motion"
    return None
def json_after(text,markers):
    for marker in markers:
        if marker in text:
            try:
                obj,_=json.JSONDecoder().raw_decode(text.split(marker,1)[1].lstrip())
                if isinstance(obj,dict):return obj
            except ValueError:pass
    return {}
def has_term(text,term):
    return bool(re.search(r"(?<!\w)"+re.escape(term)+r"(?!\w)",text,re.I))
def route(text):
    stage=stage_of(text)
    if stage is None:return "",{"stage":None,"files":[],"reason":"not a routed stage"}
    ctx=json_after(text,("\nSOURCE DATA ","\\nSOURCE DATA ","\nSOURCE "))
    bp=json_after(text,("\nLOCKED BLUEPRINT ","\\nLOCKED BLUEPRINT ","\nBLUEPRINT "))
    q=str(ctx.get("question",""))[:3000]
    sources=" ".join(str(x.get("excerpt",x.get("text",""))) for x in ctx.get("sources",[]) if isinstance(x,dict))[:20000]
    profile=" ".join(" ".join(str(c.get(k,"")) for k in ("name","function","silhouette_profile","geometry_intent")) for c in bp.get("components",[]) if isinstance(c,dict))[:12000]
    entries=json.loads((ROOT/"index.json").read_text(encoding="utf-8"))
    ranked=[]
    for e in entries:
        if stage not in e["stages"]:continue
        terms=[t for t in e["terms"] if any(has_term(x,t) for x in (q,sources,profile))]
        score=sum(3*has_term(q,t)+1.5*has_term(sources,t)+2*has_term(profile,t) for t in terms)
        if score:ranked.append({"id":e["id"],"path":e["path"],"score":score,"matched_terms":terms})
    ranked.sort(key=lambda r:(-r["score"],r["id"]))
    # Preserve one geometry-profile slot where the locked source actually
    # mentions curved or profiled structures; transport/rotation should not
    # crowd out construction knowledge. Keep the same character ceiling.
    chosen=ranked[:2]
    if stage=="geometry":
        shape=next((r for r in ranked if r["id"]=="profile"),None)
        if shape and shape not in chosen:chosen=chosen+[shape]
    selected=["CONTEXT.md",STAGES[stage]]+[r["path"] for r in chosen]
    chunks=[];files=[]
    for rel in selected:
        p=(ROOT/rel).resolve()
        if not p.is_relative_to(ROOT.resolve()) or p.suffix!=".md":raise ValueError("Unsafe context file")
        content=p.read_text(encoding="utf-8")
        block="\n["+rel+"]\n"+content
        if sum(map(len,chunks))+len(block)>MAX_CHARS-160:continue
        chunks.append(block);files.append({"path":rel,"sha256":digest(content),"chars":len(content)})
    context="\n\nROUTED SCIENTIFIC CONTEXT (procedures, not source evidence):"+"".join(chunks)
    assert len(context)<=MAX_CHARS
    return context,{"stage":stage,"files":files,"ranked":ranked,"context_sha256":digest(context),"context_chars":len(context),"source_context_found":bool(ctx),"scientific_certification":False}
