"""Scratch-trained relationship selector, separate from component retrieval.
Synthetic relation labels and held-out wording; real PDF candidates require review.
The pretrained spaCy parser supplies grammatical triples, not scientific labels.
"""
import hashlib,json,resource,sys,time
from pathlib import Path
import fitz,numpy as np,spacy
from app.ai_declic_controller import fit,predict
from app.ai_declic_reader import normalize
from app.ai_declic_extractive import retrieve_pages
TRAIN={
"attachment":["is attached to","is fastened to","connects directly to","joins at","is mounted on","is rigidly fixed to","is anchored to","is held by"],
"containment":["is contained within","encloses","is surrounded by","is located inside","houses","contains","is enclosed in","fits inside"],
"rotation":["rotates about","turns around","pivots on","revolves around","swings about","rotates relative to","spins about","oscillates around"],
"transport":["flows through","passes along","travels into","moves through","is transported to","is conveyed along","passes from","is carried through"],
"deformation":["contracts around","expands against","deforms under","is compressed by","stretches under","bends under","changes shape under","swells within"],
"other":["is described by","is measured using","is plotted against","is discussed in","depends on","is compared with","is equal to","is represented by"],
}
HOLD={
"attachment":["is secured to","is joined to","is firmly mounted to"],
"containment":["lies inside","is housed within","is enclosed by"],
"rotation":["pivots about","swings around","turns about"],
"transport":["travels through","flows into","is carried along"],
"deformation":["is stretched under","is compressed under","expands around"],
"other":["is measured by","is plotted versus","is compared against"],
}
cases=[("arm","Explain the components and physical relationships of the articulated mechanism."),
("heart","Explain the physical structures and relationships in the cardiac cycle."),
("pump","Explain the physical structures and relationships of the centrifugal pump."),
("nephron","Explain the physical structures and relationships of filtration in the nephron.")]
def phrase(tokens):
    return " ".join(t.text for t in sorted(tokens,key=lambda t:t.i))
def chunk(t):
    # Keep compound modifiers without absorbing an unrelated entire clause.
    return phrase([t,*[x for x in t.children if x.dep_ in ("compound","amod","nummod")]])
def relation_candidates(nlp,path,q,model):
    pages,docs=retrieve_pages(nlp,path,q,limit=48,include_zero=True)
    rows=[];seen=set()
    for page,doc in zip(pages,docs):
        for verb in doc:
            if verb.pos_!="VERB":continue
            if any(t.dep_=="neg" for t in verb.children):continue
            subjects=[t for t in verb.children if t.dep_ in ("nsubj","nsubjpass") and t.pos_ in ("NOUN","PROPN")]
            if not subjects:continue
            objects=[(t,None) for t in verb.children if t.dep_ in ("dobj","obj") and t.pos_ in ("NOUN","PROPN")]
            for prep in verb.children:
                if prep.dep_ not in ("prep","agent"):continue
                objects.extend((t,prep) for t in prep.children if t.dep_ in ("pobj","obj") and t.pos_ in ("NOUN","PROPN"))
            for sub in subjects:
                for obj,prep in objects:
                    tokens=[verb,*[t for t in verb.children if t.dep_ in ("aux","auxpass","prt","advmod")]]
                    if prep is not None:tokens.append(prep)
                    predicate=phrase(tokens);kind,conf=predict(model,predicate)
                    if kind=="other" or conf<.6:continue
                    left,right=chunk(sub),chunk(obj)
                    key=(normalize(left),normalize(right),kind,page["page"])
                    if key in seen:continue
                    seen.add(key)
                    sent=verb.sent.text.strip()
                    if len(sent)>800:continue
                    if normalize(sent) not in normalize(page["text"]):continue
                    rows.append({"left":left,"right":right,"predicate":predicate,"predicted_relation":kind,"confidence":conf,"page":page["page"],"source_evidence":sent,"scientifically_verified":False})
    return sorted(rows,key=lambda r:-r["confidence"])[:40]
def main():
    out=Path("ai-declic-reader-proof/relations");out.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter();m=fit(TRAIN,23);training=time.perf_counter()-start
    np.savez_compressed(out/"relation-weights.npz",**{k:np.asarray(v) for k,v in m.items()})
    held=[{"expected":k,"text":p,"predicted":predict(m,p)[0]} for k,ps in HOLD.items() for p in ps]
    report={"training_seconds":training,"weights_bytes":(out/"relation-weights.npz").stat().st_size,"heldout_accuracy":sum(x["expected"]==x["predicted"] for x in held)/len(held),"heldout":held,"cases":{},"scope":"scratch-trained predicate classifier with independently authored generic patterns; heldout lexical generalization, not scientific reasoning or verified PDF relationships"}
    nlp=spacy.load("en_core_web_sm",disable=["ner"])
    for name,q in cases:
        path=Path(sys.argv[1])/(name+".pdf");t=time.perf_counter();rows=relation_candidates(nlp,path,q,m)
        report["cases"][name]={"candidate_count":len(rows),"seconds":time.perf_counter()-t,"source_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"relations":rows}
    report["peak_rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
    (out/"relation-report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
    assert report["heldout_accuracy"]>=.65,"Heldout lexical relation selector insufficient"
if __name__=="__main__":main()
