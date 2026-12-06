"""Scratch-trained relationship selector, separate from component retrieval.
Synthetic relation labels and held-out wording; real PDF candidates require review.
The pretrained spaCy parser supplies grammatical triples, not scientific labels.
"""
import hashlib,json,resource,sys,time,re
from pathlib import Path
import fitz,numpy as np,spacy
from app.ai_declic_controller import fit,predict,features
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
def build_reference(nlp):
    rows=[]
    for kind,patterns in TRAIN.items():
        for pattern in patterns:
            # Parsing in a complete context distinguishes the action from
            # ambiguous nominal forms. References come from training only.
            doc=nlp("The component "+pattern+" the structure.")
            verbs={t.lemma_.casefold() for t in doc if t.pos_=="VERB"}
            rows.append((kind,pattern,verbs,features(pattern)))
    return rows
def evidence_support(predicate,verb,kind,reference):
    same=[(float(np.dot(features(predicate),vec)),pattern) for label,pattern,verbs,vec in reference if label==kind and verb in verbs]
    return max(same,default=(0.,""),key=lambda r:r[0])
def plausible_entity(s):
    words=re.findall(r"[A-Za-z]+",s)
    return bool(words) and len(s)<=100 and sum(ch.isalpha() or ch.isspace() or ch in "-'" for ch in s)/max(1,len(s))>=.85 and any(len(w)>1 for w in words)
# Extract nominal physical relations as a second channel: e.g. "rotation
# of a member about an axis". No subject vocabulary or forced assignments.
def nominal_candidates(page,doc,reference):
    result=[]
    nominal={"attachment":"attachment","connection":"attachment","containment":"containment","rotation":"rotation","translation":"other","transport":"transport","flow":"transport","deformation":"deformation","contraction":"deformation","expansion":"deformation"}
    for noun in doc:
        kind=nominal.get(noun.lemma_.casefold())
        if noun.pos_!="NOUN" or not kind or kind=="other":continue
        subjects=[];objects=[]
        for prep in noun.children:
            if prep.dep_!="prep":continue
            targets=[x for x in prep.children if x.dep_ in ("pobj","obj") and x.pos_ in ("NOUN","PROPN")]
            if prep.lemma_=="of":subjects.extend(targets)
            elif prep.lemma_ in ("about","around","through","into","within","to","against","between","along"):objects.extend((x,prep) for x in targets)
        for sub in subjects:
            for obj,prep in objects:
                left,right=chunk(sub),chunk(obj);sent=noun.sent.text.strip()
                if not plausible_entity(left) or not plausible_entity(right) or len(sent)>800 or normalize(sent) not in normalize(page["text"]):continue
                result.append({"left":left,"right":right,"predicate":noun.text+" of ... "+prep.text,"predicted_relation":kind,"page":page["page"],"source_evidence":sent,"scientifically_verified":False,"method":"nominal_candidate_not_neural_prediction"})
    return result
def relation_candidates(nlp,path,q,model,reference):
    pages,docs=retrieve_pages(nlp,path,q,limit=48,include_zero=True)
    rows=[];seen=set();nominal=[]
    for page,doc in zip(pages,docs):
        nominal.extend(nominal_candidates(page,doc,reference))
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
                    similarity,pattern=evidence_support(predicate,verb.lemma_.casefold(),kind,reference)
                    accepted=plausible_entity(left) and plausible_entity(right) and similarity>=.35
                    rows.append({"left":left,"right":right,"predicate":predicate,"predicted_relation":kind,"confidence":conf,"page":page["page"],"source_evidence":sent,"training_verb_similarity":similarity,"matched_training_pattern":pattern,"conservative_candidate":accepted,"scientifically_verified":False})
    return sorted(rows,key=lambda r:-r["confidence"]),nominal
def main():
    out=Path("ai-declic-reader-proof/relations");out.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter();m=fit(TRAIN,23);training=time.perf_counter()-start
    np.savez_compressed(out/"relation-weights.npz",**{k:np.asarray(v) for k,v in m.items()})
    held=[{"expected":k,"text":p,"predicted":predict(m,p)[0]} for k,ps in HOLD.items() for p in ps]
    report={"training_seconds":training,"weights_bytes":(out/"relation-weights.npz").stat().st_size,"heldout_accuracy":sum(x["expected"]==x["predicted"] for x in held)/len(held),"heldout":held,"cases":{},"scope":"scratch-trained predicate classifier with independently authored generic patterns; heldout lexical generalization, not scientific reasoning or verified PDF relationships"}
    nlp=spacy.load("en_core_web_sm",disable=["ner"])
    reference=build_reference(nlp)
    # Explicitly compare lexical open-set behavior, including negative
    # statements and mathematical fragments absent from the training set.
    negatives=["dominates downstream head loss","loses ability","lasts at normal rate","is plotted against","is discussed in","was written inside","is proportional to","equals the derivative"]
    report["open_set_examples"]=[]
    for phrase0 in negatives:
        doc=nlp("The component "+phrase0+".")
        verb=next((t.lemma_.casefold() for t in doc if t.pos_=="VERB"),"")
        kind,conf=predict(m,phrase0);similarity,pattern=evidence_support(phrase0,verb,kind,reference)
        report["open_set_examples"].append({"predicate":phrase0,"predicted":kind,"confidence":conf,"conservative_candidate":kind!="other" and similarity>=.35,"similarity":similarity,"matched_training_pattern":pattern})
    for name,q in cases:
        path=Path(sys.argv[1])/(name+".pdf");t=time.perf_counter();rows,nominal=relation_candidates(nlp,path,q,m,reference)
        strict=[r for r in rows if r["conservative_candidate"]]
        report["cases"][name]={"raw_candidate_count":len(rows),"candidate_count":len(strict),"seconds":time.perf_counter()-t,"source_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"relations":strict[:40],"raw_top40":rows[:40],"nominal_candidate_count":len(nominal),"nominal_candidates":nominal[:40]}
    report["peak_rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
    (out/"relation-report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
    assert report["heldout_accuracy"]>=.65,"Heldout lexical relation selector insufficient"
if __name__=="__main__":main()
