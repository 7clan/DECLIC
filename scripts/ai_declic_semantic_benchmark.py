"""CPU-only semantic ranking, using a small pretrained sentence encoder.
No target concept vocabulary is passed to retrieval or rankers. Each variant
uses the same bounded evidence inventory; results are not gold precision.
"""
import hashlib,json,resource,sys,time,re
from pathlib import Path
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
import spacy
from app.ai_declic_extractive import retrieve_pages,extract_candidates
from app.ai_declic_reader import verify,normalize
cases=[
    ("arm","Identify physical components of the two-link articulated manipulator.", "9f85e06dcb28e08b65cc45b4101132fbdb4f2873655f5efb1ffe1c32d55709b0", [["base"],["link"],["joint"],["end effector","end-effector"]]),
    ("heart","Identify physical components involved in the cardiac cycle.","d76d48f487af8f23ce494f89f2436f19efaf1b9f999a9704d5f21bf66d8d697a",[["atrium","atria"],["ventricle"],["valve"],["aorta"]]),
    ("pump","Identify physical components of a centrifugal pump.","a88e51547fd8368b35fa08aa54e6a90d952257753f02db5de132674cb841631b",[["impeller"],["casing","volute"],["inlet","suction"],["outlet","discharge"]]),
    ("nephron","Identify physical components of the nephron and filtration mechanism.","e759c49aec48a44586d85f728e9643501c7d97c89ecd4799c50a4ec603ba9eab",[["glomerul"],["bowman"],["tubule"],["henle"],["collecting"]]),
]


OUT=Path("ai-declic-semantic-proof");OUT.mkdir(exist_ok=True)
root=Path(sys.argv[1])
options=ort.SessionOptions();options.intra_op_num_threads=2;options.inter_op_num_threads=1
session=ort.InferenceSession(str(root/"model.onnx"),sess_options=options,providers=["CPUExecutionProvider"])
tokenizer=Tokenizer.from_file(str(root/"tokenizer.json"))
tokenizer.enable_truncation(max_length=96);tokenizer.enable_padding(pad_id=0,pad_token="[PAD]")
def embed(texts):
    rows=[]
    for i in range(0,len(texts),16):
        enc=tokenizer.encode_batch(texts[i:i+16])
        available={"input_ids":np.asarray([x.ids for x in enc],np.int64),"attention_mask":np.asarray([x.attention_mask for x in enc],np.int64),"token_type_ids":np.asarray([x.type_ids for x in enc],np.int64)}
        values=session.run(None,{x.name:available[x.name] for x in session.get_inputs()})[0]
        if values.ndim!=3:raise ValueError("Expected token embeddings")
        mask=available["attention_mask"][...,None]; pooled=(values*mask).sum(1)/np.maximum(mask.sum(1),1)
        pooled/=np.maximum(np.linalg.norm(pooled,axis=1,keepdims=True),1e-12)
        rows.extend(pooled)
    return np.asarray(rows)
# These generic semantic contrasts are not any benchmark's answer vocabulary.
positive=["a physical object, structural part or material in a scientific mechanism","a named tangible component in a technical diagram or physical assembly"]
negative=["an abstract process, numerical quantity, formula, parameter or property","a person's name, title, institution, heading or irrelevant background topic"]
prototype=embed(positive+negative)
nlp=spacy.load("en_core_web_sm",disable=["ner"])
report={"model":"sentence-transformers/all-MiniLM-L6-v2 ONNX","model_sha256":hashlib.sha256((root/"model.onnx").read_bytes()).hexdigest(),"model_bytes":(root/"model.onnx").stat().st_size,"cpu_threads":2,"cases":{},"scope":"extractive semantic relevance only","scientific_certification":False}
for name,question,digest,groups in cases:
    pdf=Path(sys.argv[2])/(name+".pdf")
    assert hashlib.sha256(pdf.read_bytes()).hexdigest()==digest
    t=time.perf_counter();pages,docs=retrieve_pages(nlp,pdf,question,limit=48,include_zero=True)
    candidates=extract_candidates(pages,docs,limit=256,diversify=True);retrieval=time.perf_counter()-t
    t=time.perf_counter()
    q=embed([question])[0]
    names=embed([r["name"] for r in candidates])
    contexts=embed([r["name"]+": "+r["evidence"] for r in candidates])
    relevance=contexts@q
    name_relevance=names@q
    physical=(names@prototype[:2].T).mean(1)-(names@prototype[2:].T).mean(1)
    # No fixed target words, and no per-document tuned coefficients.
    scores=.70*relevance+.30*physical
    ranking=sorted(range(len(candidates)),key=lambda i:(-float(scores[i]),candidates[i]["id"]))
    selected=[];seen=set()
    for i in ranking:
        r=candidates[i];key=normalize(r["name"])
        if key in seen:continue
        seen.add(key);selected.append({k:r[k] for k in ("name","page","evidence")})
        if len(selected)==24:break
    grounded=[]
    for i in range(0,len(selected),12):grounded.extend(verify({"components":selected[i:i+12]},pages)["grounded_candidates"])
    names=[normalize(r["name"]) for r in grounded]
    matches=[{"concept":g,"found":any(x in n for x in g for n in names),"available":any(x in normalize(r["name"]) for x in g for r in candidates)} for g in groups]
    # Separate experimental rank fusion (Cormack et al., SIGIR 2009).
    # No answer labels, model scaling, extra embeddings or changed candidate pool.
    fusion_start=time.perf_counter()
    import math
    # The embedding variable "names" was replaced by grounded strings above;
    # use the existing context ranking, physical contrast and source cues.
    channels=[relevance,physical,[r["score"]+.45*math.log1p(r["occurrences"]) for r in candidates]]
    fusion=np.zeros(len(candidates),dtype=float)
    for channel in channels:
        for rank,i in enumerate(sorted(range(len(candidates)),key=lambda i:(-float(channel[i]),candidates[i]["id"])),1):
            fusion[i]+=1/(60+rank)
    order=sorted(range(len(candidates)),key=lambda i:(-float(fusion[i]),candidates[i]["id"]))
    # Reserve one slot per distinct noun-phrase head before admitting variants.
    heads=[d[:].root.lemma_.casefold() if len(d) else normalize(r["name"]) for d,r in zip(nlp.pipe([r["name"] for r in candidates],batch_size=32),candidates)]
    unique=[];deferred=[];seen_heads=set()
    for i in order:
        if heads[i] in seen_heads:deferred.append(i)
        else:unique.append(i);seen_heads.add(heads[i])
    fused_selection=[{k:candidates[i][k] for k in ("name","page","evidence")} for i in (unique+deferred)[:24]]
    fused_grounded=[]
    for i in range(0,len(fused_selection),12):
        fused_grounded.extend(verify({"components":fused_selection[i:i+12]},pages)["grounded_candidates"])
    fused_names=[normalize(r["name"]) for r in fused_grounded]
    fusion_matches=[{"concept":g,"found":any(x in n for x in g for n in fused_names)} for g in groups]
    # Independent MMR challenger: favor fused relevance while reducing
    # redundant context and repeated noun heads. No target labels are used.
    mmr_start=time.perf_counter()
    priorities={i:1-rank/max(1,len(order)-1) for rank,i in enumerate(order)}
    chosen=[];remaining=set(order);redundancy=np.zeros(len(candidates));used_heads=set()
    while remaining and len(chosen)<24:
        i=max(remaining,key=lambda k:(.75*priorities[k]-.25*float(redundancy[k])-(.10 if heads[k] in used_heads else 0),-k))
        chosen.append(i);remaining.remove(i);used_heads.add(heads[i])
        redundancy=np.maximum(redundancy,contexts@contexts[i])
    mmr_selection=[{k:candidates[i][k] for k in ("name","page","evidence")} for i in chosen]
    mmr_grounded=[]
    for i in range(0,len(mmr_selection),12):
        mmr_grounded.extend(verify({"components":mmr_selection[i:i+12]},pages)["grounded_candidates"])
    mmr_names=[normalize(r["name"]) for r in mmr_grounded]
    mmr_matches=[{"concept":g,"found":any(x in n for x in g for n in mmr_names)} for g in groups]
    challenger_start=time.perf_counter()
    ch_order=sorted(range(len(candidates)),key=lambda i:(-float(.55*name_relevance[i]+.25*relevance[i]+.20*physical[i]),candidates[i]["id"]))
    ch_priority={i:1-rank/max(1,len(ch_order)-1) for rank,i in enumerate(ch_order)}
    picked=[];remaining=set(ch_order);redundancy=np.zeros(len(candidates));used=set()
    while remaining and len(picked)<24:
        i=max(remaining,key=lambda k:(.75*ch_priority[k]-.25*float(redundancy[k])-(.10 if heads[k] in used else 0),-k))
        picked.append(i);remaining.remove(i);used.add(heads[i]);redundancy=np.maximum(redundancy,contexts@contexts[i])
    selected_names=[{k:candidates[i][k] for k in ("name","page","evidence")} for i in picked]
    ch_grounded=[]
    for i in range(0,len(selected_names),12):
        ch_grounded.extend(verify({"components":selected_names[i:i+12]},pages)["grounded_candidates"])
    ch_names=[normalize(r["name"]) for r in ch_grounded]
    ch_matches=[{"concept":g,"found":any(x in n for x in g for n in ch_names)} for g in groups]
    # Separate layout challenger; do not replace the original retrieval.
    # Sorted text is a distinct derived evidence stream and is verified only
    # against its own page text, not falsely attributed to the original order.
    import fitz
    from app.ai_declic_extractive import terms
    layout_start=time.perf_counter()
    with fitz.open(pdf) as document:
        layout_pages=[{"page":i+1,"text":" ".join(p.get_text(sort=True).split())[:10000]} for i,p in enumerate(document)]
    layout_pages=[p for p in layout_pages if len(p["text"])>=20]
    query_terms=terms(nlp,question)
    for p in layout_pages:p["score"]=len(query_terms&set(re.findall(r"\w+",p["text"].casefold())))
    layout_pages=sorted(layout_pages,key=lambda p:(-p["score"],p["page"]))[:48]
    layout_docs=list(nlp.pipe([p["text"] for p in layout_pages],batch_size=8))
    layout_candidates=extract_candidates(layout_pages,layout_docs,limit=256,diversify=True)
    if layout_candidates:
        ln=embed([r["name"] for r in layout_candidates])
        lc=embed([r["name"]+": "+r["evidence"] for r in layout_candidates])
        lp=(ln@prototype[:2].T).mean(1)-(ln@prototype[2:].T).mean(1)
        channels=[lc@q,lp,[r["score"]+.45*math.log1p(r["occurrences"]) for r in layout_candidates]]
        lf=np.zeros(len(layout_candidates),dtype=float)
        for channel in channels:
            for rank,i in enumerate(sorted(range(len(layout_candidates)),key=lambda i:(-float(channel[i]),i)),1):lf[i]+=1/(60+rank)
        lo=sorted(range(len(layout_candidates)),key=lambda i:(-float(lf[i]),i))
        priorities={i:1-rank/max(1,len(lo)-1) for rank,i in enumerate(lo)}
        lh=[d[:].root.lemma_.casefold() if len(d) else normalize(r["name"]) for d,r in zip(nlp.pipe([r["name"] for r in layout_candidates],batch_size=32),layout_candidates)]
        chosen=[];remaining=set(lo);redundancy=np.zeros(len(lo));used=set()
        while remaining and len(chosen)<24:
            i=max(remaining,key=lambda k:(.75*priorities[k]-.25*float(redundancy[k])-(.10 if lh[k] in used else 0),-k))
            chosen.append(i);remaining.remove(i);used.add(lh[i]);redundancy=np.maximum(redundancy,lc@lc[i])
        layout_selected=[{k:layout_candidates[i][k] for k in ("name","page","evidence")} for i in chosen]
    else:layout_selected=[]
    layout_grounded=[]
    for i in range(0,len(layout_selected),12):layout_grounded.extend(verify({"components":layout_selected[i:i+12]},layout_pages)["grounded_candidates"])
    layout_names=[normalize(r["name"]) for r in layout_grounded]
    layout_matches=[{"concept":g,"found":any(x in n for x in g for n in layout_names)} for g in groups]
    # Advisory challenger: exact grammatical endpoints in positive, source-local
    # relationship candidates are an additional retrieval channel, not proof of
    # material identity. Keep the original ranking and evaluation unchanged.
    from app.ai_declic_extractive import extract_relation_candidates,rank_relation_candidates
    relation_start=time.perf_counter()
    rels=rank_relation_candidates(extract_relation_candidates(pages,docs,limit=256),limit=96)
    endpoint_scores={}
    for rel in rels:
        if rel.get("negated"):continue
        for endpoint in ("subject","object"):
            key=(rel["page"],normalize(rel[endpoint]))
            endpoint_scores[key]=max(endpoint_scores.get(key,0),rel["ranking_score"])
    relation_values=np.asarray([endpoint_scores.get((r["page"],normalize(r["name"])),0) for r in candidates])
    # Fuse only supported endpoints; tied zero-score candidates gain no arbitrary rank.
    fused=fusion.copy()
    supported=sorted((i for i in range(len(candidates)) if relation_values[i]>0),key=lambda i:(-relation_values[i],i))
    for rank,i in enumerate(supported,1):fused[i]+=1/(60+rank)
    ro=sorted(range(len(candidates)),key=lambda i:(-float(fused[i]),i))
    priority={i:1-rank/max(1,len(ro)-1) for rank,i in enumerate(ro)}
    chosen=[];remaining=set(ro);redundancy=np.zeros(len(candidates));used=set()
    while remaining and len(chosen)<24:
        i=max(remaining,key=lambda k:(.75*priority[k]-.25*float(redundancy[k])-(.10 if heads[k] in used else 0),-k))
        chosen.append(i);remaining.remove(i);used.add(heads[i]);redundancy=np.maximum(redundancy,contexts@contexts[i])
    relation_selection=[{k:candidates[i][k] for k in ("name","page","evidence")} for i in chosen]
    relation_grounded=[]
    for i in range(0,len(relation_selection),12):
        relation_grounded.extend(verify({"components":relation_selection[i:i+12]},pages)["grounded_candidates"])
    relation_names=[normalize(r["name"]) for r in relation_grounded]
    relation_matches=[{"concept":g,"found":any(x in n for x in g for n in relation_names)} for g in groups]
    relation_experiment={"method":"source-local relation endpoints plus reciprocal rank fusion and MMR; advisory, not geometry authorization","target_matches":relation_matches,"grounded":relation_grounded,"supported_candidate_count":len(supported),"seconds":time.perf_counter()-relation_start}
    data={"relation_experiment":relation_experiment,"layout_experiment":{"method":"spatially sorted page text, separate derived evidence stream, same encoder and MMR budget","target_matches":layout_matches,"grounded":layout_grounded,"seconds":time.perf_counter()-layout_start},"entity_name_experiment":{"method":"entity-name plus context relevance and diversity","target_matches":ch_matches,"grounded":ch_grounded,"seconds":time.perf_counter()-challenger_start},"mmr_experiment":{"method":"context similarity and soft head diversity on unchanged fused rank","target_matches":mmr_matches,"grounded":mmr_grounded,"seconds":time.perf_counter()-mmr_start},"fusion_experiment":{"method":"reciprocal rank fusion and noun-head diversity","target_matches":fusion_matches,"grounded":fused_grounded,"seconds":time.perf_counter()-fusion_start},"target_matches":matches,"grounded":grounded,"candidate_count":len(candidates),"retrieval_seconds":retrieval,"semantic_seconds":time.perf_counter()-t,"ranked":[{**candidates[i],"relevance":float(relevance[i]),"physical_contrast":float(physical[i]),"semantic_score":float(scores[i])} for i in ranking]}
    (OUT/(name+".json")).write_text(json.dumps(data,indent=2))
    report["cases"][name]={k:v for k,v in data.items() if k!="ranked"}
assert set(report["cases"])=={x[0] for x in cases}
report["coverage"]={"selected":sum(m["found"] for c in report["cases"].values() for m in c["target_matches"]),"available":sum(m["available"] for c in report["cases"].values() for m in c["target_matches"]),"total":17}
report["fusion_coverage"]={"selected":sum(m["found"] for c in report["cases"].values() for m in c["fusion_experiment"]["target_matches"]),"total":17,"baseline_selected":report["coverage"]["selected"],"comparison_only":True}
report["mmr_coverage"]={"selected":sum(m["found"] for c in report["cases"].values() for m in c["mmr_experiment"]["target_matches"]),"total":17,"comparison_only":True}
report["entity_name_coverage"]={"selected":sum(m["found"] for c in report["cases"].values() for m in c["entity_name_experiment"]["target_matches"]),"total":17,"comparison_only":True}
report["layout_coverage"]={"selected":sum(m["found"] for c in report["cases"].values() for m in c["layout_experiment"]["target_matches"]),"total":17,"comparison_only":True}
report["relation_coverage"]={"selected":sum(m["found"] for c in report["cases"].values() for m in c["relation_experiment"]["target_matches"]),"total":17,"comparison_only":True}
report["peak_process_rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
(OUT/"semantic-report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
assert report["coverage"]["selected"]>=11 and all(any(m["found"] for m in c["target_matches"]) for c in report["cases"].values()),"Semantic candidate coverage insufficient"
