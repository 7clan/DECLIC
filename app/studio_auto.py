"""Experimental single-request selection of visual engines, not a reviewer."""
import json,re
from .custom_scene3d import CUSTOM_PROMPT,normalize_code
from .scene3d import TOOLS,normalize as normalize_3d
from .whiteboard import normalize_hosted_board

def normalize_auto(raw,lang,allow_code=True):
    if not isinstance(raw,str) or not raw.strip() or len(raw)>200000:
        raise ValueError("Invalid automatic lesson")
    data=None
    for m in list(re.finditer(r"\{",raw))[:256]:
        try:
            obj,_=json.JSONDecoder().raw_decode(raw[m.start():])
            if isinstance(obj,dict) and any(k in obj for k in ("steps","scenes","s","answer")):
                data=obj;break
        except (ValueError,RecursionError):pass
    if data is None:
        steps,checks,notes,visual=normalize_hosted_board(raw,lang)
        return steps,checks,notes,visual
    scenes=data.get("steps",data.get("scenes",data.get("s",[])))
    scenes=[s for s in scenes if isinstance(s,dict)] if isinstance(scenes,list) else []
    declared=data.get("presentation")
    # Use the actual supplied representation when the selector is omitted.
    # No scoring or extra AI request is involved.
    has_code=bool(data.get("world_code")) or any(s.get("code") for s in scenes)
    has_3d=any(s.get("objects3d") for s in scenes)
    if declared not in ("2d","3d","custom3d","text"):
        declared="custom3d" if has_code else "3d" if has_3d else "2d"
    clean=json.dumps(data,ensure_ascii=False)
    if declared=="custom3d" and allow_code:
        steps,notes,visual=normalize_code(clean)
        return steps,[],notes,visual
    if declared=="3d":
        steps,notes,visual=normalize_3d(clean,lang)
        return steps,[],notes,visual
    # With code execution disabled, preserve narration and safe 2D content;
    # never forward generated JavaScript to the client.
    steps,checks,notes,visual=normalize_hosted_board(clean,lang)
    if declared=="custom3d" and not allow_code:
        notes.append("Custom 3D execution disabled; retaining safe explanation")
    return steps,checks,notes,visual

def prompt_for(question,lang,sources,history):
    catalog="\n".join("- "+key+": "+value for key,value in TOOLS.items())
    return """Choose the simplest adequate presentation for this question and generate it directly in the SAME JSON response. Do not generate multiple alternatives or ask another model. Return top-level presentation: 2d, 3d, custom3d, or text. Use 2d for flat diagrams, plots, equations and proofs. Use data-only 3d for simple spatial geometry. Use custom3d only when coordinated motion, complex procedural geometry, internal structures or a persistent changing world would be better explained by it. Do not select 3D just because it is available. Text is acceptable when no visual is needed. Match the original question and the requested language. Previous history is relevant only for genuine follow-ups.
For 2d return {"presentation":"2d","steps":[{"title":"...","formula":"—","narration":"...","objects":[{"kind":"line","x":50,"y":180,"x2":500,"y2":180}]}]}. Canvas 600x330, Y down. Tools line/arrow x,y,x2,y2; circle x,y,r; ellipse x,y,rx,ry; rect x,y,w,h; polygon/polyline points; text x,y,text,size. Optional motion draw/fade/move/grow/rotate, at reveal fraction 0..1, dx/dy or angle. For text use the same schema with empty objects.
For data-only 3d return {"presentation":"3d","steps":[{"title":"...","formula":"—","narration":"...","objects3d":[{"kind":"box","size":[2,1,1],"position":[0,0,0]}]}]}. Coordinates Y up, rotation degrees; optional position, rotation, scale, color, opacity, label, label_offset, animation:{to_position:[x,y,z],to_rotation:[degrees],to_scale:[sx,sy,sz],end:1}. Data-only tools:
"""+catalog+"\nOnly if presentation is custom3d, use the following procedural builder contract (also include presentation:'custom3d'). Other presentations must not include executable code.\n"+CUSTOM_PROMPT+"\n"+json.dumps({"question":question,"language":{"en":"English","fr":"French","ar":"Arabic"}[lang],"excerpts":sources,"history":history[-6:]},ensure_ascii=False)

async def generate(question,lang,sources,history):
    from .providers import route
    result=await route(prompt_for(question,lang,sources,history),lambda raw:normalize_auto(raw,lang),8500,role="scene3d",max_candidates=8)
    if result is None:return None
    (steps,checks,notes,visual),provider,model=result
    return {"mode":"live_ai","visual_mode":visual,"provider":provider,"model":model,"steps":steps,"sources":sources,"numerical_checks":checks,"notice":"Automatic visual selection; AI illustration, not independently verified"+(" · "+" · ".join(notes) if notes else "")}
