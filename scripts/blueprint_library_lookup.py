"""Source-only, deterministic retrieval before functional blueprint generation.

Candidates are capabilities, not a subject template or evidence that a part
exists. No generated code, extra cloud call, numerical assumptions or hard
scientific acceptance gate. Read only the versioned local registries.
"""
import hashlib,json,math,re
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]/"app"
STOP=set("a an the and or of to in on for is are be with as by from at it this that these those using use show explain construct animate actual source selected page pages english narration labels schematic illustrative measured model physical scientific geometry motion component components".split())

def words(s):
    return {w for w in re.findall(r"[a-z][a-z0-9_]+",str(s).lower()) if len(w)>2 and w not in STOP}

def catalogue():
    scientific=json.loads((ROOT/"scientific_capabilities.json").read_text(encoding="utf-8"))
    geometry=json.loads((ROOT/"library_geometry_contracts.json").read_text(encoding="utf-8"))["operations"]
    rows=[{"id":r["id"],"group":"geometry" if r["kind"]=="geometry" else "science","description":r["description"],"conditions":r["conditions"],"reference":r.get("reference")} for r in scientific]
    rows.extend({"id":r["id"],"group":"geometry","description":r["when"],"conditions":r["requirements"]} for r in geometry if r["id"] not in {x["id"] for x in rows if x["group"]=="geometry"})
    return rows

def select(context,rows=None):
    rows=catalogue() if rows is None else rows
    q=words(context.get("question",""));pages=[(r.get("page"),words(r.get("excerpt",""))) for r in context.get("sources",[]) if isinstance(r,dict)]
    vocab=[words(r["id"]+" "+r["description"]) for r in rows]
    df=Counter(t for v in vocab for t in v)
    idf=lambda t:1+math.log((1+len(rows))/(1+df[t]))
    ranked=[]
    for r,v in zip(rows,vocab):
        qhit=q&v;ph=[(p,t&v) for p,t in pages if t&v]
        sourcehit=set().union(*(h for _,h in ph))
        score=2*sum(idf(t) for t in qhit)+sum(idf(t) for t in sourcehit)
        if score>0:
            ranked.append({**r,"score":round(score,5),"question_terms":sorted(qhit),"page_terms":[{"page_zero_based":p,"terms":sorted(h)} for p,h in ph]})
    ranked.sort(key=lambda r:(-r["score"],r["group"],r["id"]))
    return [r for group,limit in (("geometry",5),("science",5)) for r in [x for x in ranked if x["group"]==group][:limit]]

def context_from_prompt(prompt):
    marker="\nSOURCE DATA "
    if marker not in prompt:raise ValueError("Missing source context")
    # raw_decode ignores recovery diagnostics after the original JSON.
    context,_=json.JSONDecoder().raw_decode(prompt.split(marker,1)[1])
    if not isinstance(context,dict):raise ValueError("Expected source context object")
    return context

def prepare(prompt):
    context=context_from_prompt(prompt)
    rows=select(context)
    compact=[{k:r[k] for k in ("id","group","description","conditions")} for r in rows]
    payload=json.dumps(compact,ensure_ascii=False,separators=(",",":"))
    guidance=("\n\nPRE-BLUEPRINT LIBRARY LOOKUP (candidate operations, not source evidence): "
              +payload+
              "\nBefore finalizing the existing blueprint, consult these candidates against the original PDF text and figures. "
              "Use applicable shape families and physical relationships to identify all required independently moving bodies, interfaces, and supporting structures. "
              "For each source-required relationship distinguish contact, containment, relative motion, transport, or non-contact interaction in the existing function/source_basis fields as appropriate. "
              "Use the existing silhouette_profile and geometry_intent fields for source-supported construction needs. "
              "Check the omission critique against the component list. Do not add a component, law, shape, or measurement just because it appears in the lookup. "
              "A lexical match is not evidence of applicability. If the source does not support a detail, state the uncertainty. Preserve the exact existing JSON schema; no code or coordinates.")
    receipt={"version":1,"catalogue_size":len(catalogue()),"candidates":rows,"candidate_ids":[r["id"] for r in rows],
             "context_sha256":hashlib.sha256(json.dumps(context,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
             "lookup_sha256":hashlib.sha256(payload.encode()).hexdigest(),"extra_chars":len(guidance),"scientific_certification":False}
    return guidance,receipt
