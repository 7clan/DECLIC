"""Independently trained small lexical model. WordNet physical/abstract labels are weak, not scientific relevance."""
import hashlib,json,resource,sys,time
from pathlib import Path
import numpy as np
import spacy
from nltk.corpus import wordnet as wn
from sklearn.feature_extraction.text import HashingVectorizer
from sklearn.linear_model import SGDClassifier
from sklearn.metrics import balanced_accuracy_score,classification_report
from app.ai_declic_extractive import retrieve_pages,extract_candidates
from app.ai_declic_reader import verify,normalize
cases=[
    ("arm","Identify physical components of the two-link articulated manipulator.", "9f85e06dcb28e08b65cc45b4101132fbdb4f2873655f5efb1ffe1c32d55709b0", [["base"],["link"],["joint"],["end effector","end-effector"]]),
    ("heart","Identify physical components involved in the cardiac cycle.","d76d48f487af8f23ce494f89f2436f19efaf1b9f999a9704d5f21bf66d8d697a",[["atrium","atria"],["ventricle"],["valve"],["aorta"]]),
    ("pump","Identify physical components of a centrifugal pump.","a88e51547fd8368b35fa08aa54e6a90d952257753f02db5de132674cb841631b",[["impeller"],["casing","volute"],["inlet","suction"],["outlet","discharge"]]),
    ("nephron","Identify physical components of the nephron and filtration mechanism.","e759c49aec48a44586d85f728e9643501c7d97c89ecd4799c50a4ec603ba9eab",[["glomerul"],["bowman"],["tubule"],["henle"],["collecting"]]),
]

OUT=Path("ai-declic-scratch-proof");OUT.mkdir(exist_ok=True)
excluded={x for _,_,_,groups in cases for group in groups for x in group}
def descend(name):
    root=wn.synset(name)
    return {l.name().replace("_"," ").casefold() for s in {root,*root.closure(lambda s:s.hyponyms()+s.instance_hyponyms())} for l in s.lemmas()}
def bucket(s):
    return int(hashlib.sha256(s.split()[-1].encode()).hexdigest()[:8],16)%5
start=time.perf_counter()
physical=descend("physical_entity.n.01");abstract=descend("abstraction.n.06")
amb=physical&abstract
rows=[(w,y) for y,words in [(1,physical-amb),(0,abstract-amb)] for w in sorted(words) if 2<=len(w)<=80 and not any(t in w for t in excluded)]
train=[r for r in rows if bucket(r[0])!=0];test=[r for r in rows if bucket(r[0])==0]
vector=HashingVectorizer(analyzer="char_wb",ngram_range=(2,5),n_features=2**16,alternate_sign=False,dtype=np.float32)
model=SGDClassifier(loss="log_loss",alpha=.0001,max_iter=30,tol=.0001,random_state=42,class_weight="balanced",average=True,n_jobs=1)
model.fit(vector.transform([r[0] for r in train]),[r[1] for r in train])
y=[r[1] for r in test];pred=model.predict(vector.transform([r[0] for r in test]))
np.savez_compressed(OUT/"scratch-lexical-weights.npz",coef=model.coef_,intercept=model.intercept_,classes=model.classes_)
report={"training":{"wordnet_version":wn.get_version(),"train_rows":len(train),"heldout_rows":len(test),"ambiguous_lemmas_excluded":len(amb),"balanced_accuracy":float(balanced_accuracy_score(y,pred)),"classification_report":classification_report(y,pred,output_dict=True,zero_division=0),"seconds":time.perf_counter()-start,"weights_bytes":(OUT/"scratch-lexical-weights.npz").stat().st_size},"cases":{},"scope":"from-scratch lexical classifier; pretrained spaCy parser; no pretrained LLM; weak labels do not establish scientific relevance","cloud_inference_calls":0,"scientific_certification":False}
nlp=spacy.load("en_core_web_sm",disable=["ner"])
for name,question,digest,groups in cases:
    pdf=Path(sys.argv[1])/(name+".pdf")
    assert hashlib.sha256(pdf.read_bytes()).hexdigest()==digest
    t=time.perf_counter();pages,docs=retrieve_pages(nlp,pdf,question);baseline_candidates=extract_candidates(pages,docs)
    pages,docs=retrieve_pages(nlp,pdf,question,limit=48,include_zero=True)
    candidates=extract_candidates(pages,docs,limit=512,diversify=True);retrieval=time.perf_counter()-t
    t=time.perf_counter();texts=[r["name"] for r in candidates]
    heads=[d[:].root.lemma_.casefold() if len(d) else "" for d in nlp.pipe(texts,batch_size=32)]
    p=model.predict_proba(vector.transform(texts))[:,1];h=model.predict_proba(vector.transform(heads))[:,1]
    ranked=sorted([{"id":r["id"],"name":r["name"],"head":head,"lexical":.65*float(x)+.35*float(y),"score":.65*float(x)+.35*float(y)+.04*min(1.,r["score"]/6.)} for r,head,x,y in zip(candidates,heads,p,h)],key=lambda r:(-r["score"],r["id"]))
    # Compare the independently learned model against exact unambiguous
    # lexical evidence from a trusted taxonomy; no LLM call or target hints.
    # The same held-out target vocabulary is excluded from the lexical lookup
    # for a fair comparison of generalization to the benchmark.
    lexical_physical=physical-amb
    lexical_abstract=abstract-amb
    for r in ranked:
        head=r["head"];candidate_name=r["name"].casefold()
        exact=None
        if not any(t in head or t in candidate_name for t in excluded):
            if head in lexical_physical and head not in lexical_abstract:exact=1
            elif head in lexical_abstract and head not in lexical_physical:exact=0
        r["taxonomy_label"]=exact
        r["hybrid_score"]=r["score"] if exact is None else .75*r["score"]+.25*exact
    # Generic evidence diversity: retain different page-local concepts, not
    # dozens of near-duplicate variants of the highest-frequency topic.
    from collections import Counter
    source_rows={r["id"]:r for r in candidates}
    page_count=Counter(); head_count=Counter(); chosen=set()
    pending=[r for r in ranked if r["lexical"]>=.38]
    def utility(r):
        row=source_rows[r["id"]]
        return (.72*r["lexical"]+.18*min(1.,row["score"]/6.)+
                .10*(1. if r["taxonomy_label"]==1 else .5 if r["taxonomy_label"] is None else 0.)
                -.075*page_count[row["page"]]-.18*head_count[r["head"]])
    while pending and len(chosen)<24:
        best=max(pending,key=lambda r:(utility(r),-r["id"]))
        pending.remove(best);chosen.add(best["id"])
        page_count[source_rows[best["id"]]["page"]]+=1;head_count[best["head"]]+=1
    pure={r["id"] for r in ranked[:24] if r["lexical"]>=.5}
    pure_names=[normalize(r["name"]) for r in candidates if r["id"] in pure]
    pure_matches=[{"concept":g,"found":any(x in n for x in g for n in pure_names)} for g in groups]
    selected=[{k:r[k] for k in ("name","page","evidence")} for r in candidates if r["id"] in chosen]
    grounded=[];rejected=[]
    for i in range(0,len(selected),12):
        result=verify({"components":selected[i:i+12]},pages)
        grounded.extend(result["grounded_candidates"]);rejected.extend(result["rejected"])
    names=[normalize(r["name"]) for r in grounded]
    matches=[{"concept":g,"found":any(x in n for x in g for n in names)} for g in groups]
    assert name not in report["cases"],"Duplicate document identity"
    (OUT/(name+".json")).write_text(json.dumps({"source_sha256":digest,"candidate_inventory":candidates,"ranking":ranked,"grounded":grounded,"rejected":rejected,"target_matches":matches},indent=2))
    report["cases"][name]={"selected":len(names),"candidate_count":len(candidates),"retrieved_pages":len(pages),"baseline_available":sum(any(x in normalize(r["name"]) for x in g for r in baseline_candidates) for g in groups),"expanded_available":sum(any(x in normalize(r["name"]) for x in g for r in candidates) for g in groups),"target_matches":matches,"pure_classifier_matches":pure_matches,"pure_classifier_count":len(pure),"selected_page_count":len(page_count),"selection_method":"diversity-aware rank; whole-document candidate pool capped at 512","retrieval_seconds":retrieval,"classification_seconds":time.perf_counter()-t,"names":names}
    (OUT/"scratch-reader-report.json").write_text(json.dumps(report,indent=2))
assert set(report["cases"])=={row[0] for row in cases},"Missing or renamed document result"
assert sum(len(c["target_matches"]) for c in report["cases"].values())==sum(len(row[3]) for row in cases),"Target accounting mismatch"
report["coverage"]={"selected":sum(m["found"] for c in report["cases"].values() for m in c["target_matches"]),"total":17,"pure_classifier_selected":sum(m["found"] for c in report["cases"].values() for m in c["pure_classifier_matches"]),"baseline_available":sum(c["baseline_available"] for c in report["cases"].values()),"expanded_available":sum(c["expanded_available"] for c in report["cases"].values())}
report["peak_process_rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
(OUT/"scratch-reader-report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
assert report["training"]["balanced_accuracy"]>=.65,"Weak-label heldout test below floor"
assert report["coverage"]["selected"]>=8 and all(any(m["found"] for m in c["target_matches"]) and 0<c["selected"]<=24 for c in report["cases"].values()),"Scientific candidate coverage insufficient"
