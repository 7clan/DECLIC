"""Low-cost layout-aware evidence ranking. No LLM inference or target vocabulary.
Diagram labels are candidates, not automatically confirmed physical parts.
"""
import json,math,hashlib,time,sys,resource,re
from collections import defaultdict
from pathlib import Path
import fitz,spacy
from app.ai_declic_extractive import retrieve_pages,extract_candidates,terms
from app.ai_declic_reader import normalize,verify
cases=[
    ("arm","Identify physical components of the two-link articulated manipulator.", "9f85e06dcb28e08b65cc45b4101132fbdb4f2873655f5efb1ffe1c32d55709b0", [["base"],["link"],["joint"],["end effector","end-effector"]]),
    ("heart","Identify physical components involved in the cardiac cycle.","d76d48f487af8f23ce494f89f2436f19efaf1b9f999a9704d5f21bf66d8d697a",[["atrium","atria"],["ventricle"],["valve"],["aorta"]]),
    ("pump","Identify physical components of a centrifugal pump.","a88e51547fd8368b35fa08aa54e6a90d952257753f02db5de132674cb841631b",[["impeller"],["casing","volute"],["inlet","suction"],["outlet","discharge"]]),
    ("nephron","Identify physical components of the nephron and filtration mechanism.","e759c49aec48a44586d85f728e9643501c7d97c89ecd4799c50a4ec603ba9eab",[["glomerul"],["bowman"],["tubule"],["henle"],["collecting"]]),
]

OUT=Path("ai-declic-reader-proof/layout");OUT.mkdir(parents=True,exist_ok=True)
nlp=spacy.load("en_core_web_sm",disable=["ner"])
def rect_distance(a,b):
    return math.hypot(max(0,a.x0-b.x1,b.x0-a.x1),max(0,a.y0-b.y1,b.y0-a.y1))
def label_inventory(path,pages):
    source={p["page"]:normalize(p["text"]) for p in pages};rows=[]
    with fitz.open(path) as doc:
        for n,text in source.items():
            page=doc[n-1];scale=max(page.rect.width,page.rect.height)
            images=[fitz.Rect(x["bbox"]) for x in page.get_image_info() if fitz.Rect(x["bbox"]).get_area()>.02*page.rect.get_area()]
            vectors=[d["rect"] for d in page.get_drawings() if d["rect"].get_area()>.003*page.rect.get_area() and d["rect"].get_area()<.7*page.rect.get_area()]
            figures=images+vectors
            if not figures:continue
            for block in page.get_text("dict")["blocks"]:
                if block["type"]!=0:continue
                for line in block["lines"]:
                    name=" ".join(s["text"].strip() for s in line["spans"]).strip()
                    if not 3<=len(name)<=65 or not 1<=len(name.split())<=6 or normalize(name) not in text:continue
                    pos=fitz.Rect(line["bbox"]);distance=min(rect_distance(pos,b) for b in figures)/scale
                    if distance>.12:continue
                    parsed=nlp(name)
                    if not any(t.pos_ in ("NOUN","PROPN") and t.is_alpha for t in parsed):continue
                    if sum(ch.isalpha() for ch in name)<.65*len(name):continue
                    if any(t.pos_=="VERB" for t in parsed):continue
                    rows.append({"name":name,"page":n,"bbox":list(pos),"figure_distance":distance})
    return rows
def exact_evidence(name,page):
    # Obtain an exact original text substring, not reconstructed layout order.
    text=page["text"];m=re.search(r"(?<!\w)"+re.escape(name)+r"(?!\w)",text,re.I)
    if not m:return None
    return text[max(0,m.start()-35):min(len(text),m.end()+45)].strip()
def rank(path,question):
    pages,docs=retrieve_pages(nlp,path,question,limit=48,include_zero=True)
    candidates=extract_candidates(pages,docs,limit=256,diversify=True)
    labels=label_inventory(path,pages)
    bypage={p["page"]:p for p in pages}
    pool={normalize(r["name"]):dict(r,layout_score=0.,label_bbox=None) for r in candidates}
    for r in labels:
        k=normalize(r["name"]);p=bypage[r["page"]];ev=exact_evidence(r["name"],p)
        if not ev or not 8<=len(ev)<=180:continue
        v=2.0-min(1.,r["figure_distance"]/.12)
        if k not in pool:pool[k]={"name":r["name"],"page":r["page"],"evidence":ev,"score":.7+min(1.8,p["score"]*.35),"occurrences":1,"layout_score":v,"label_bbox":r["bbox"]}
        elif v>pool[k]["layout_score"]:pool[k].update(layout_score=v,label_bbox=r["bbox"],layout_page=r["page"])
    query=terms(nlp,question)-{"identify","physical","component","involve","mechanism","describe","explain"}
    for r in pool.values():
        r["relevance"]=len(terms(nlp,r["evidence"])&query)
    data=list(pool.values())
    lists=[sorted(data,key=lambda r:(-r["score"]-.45*math.log1p(r["occurrences"]),normalize(r["name"]))),
           sorted(data,key=lambda r:(-r["layout_score"],-r["score"],normalize(r["name"]))),
           sorted(data,key=lambda r:(-r["relevance"],-r["score"],normalize(r["name"])))]
    fusion=defaultdict(float)
    for i,ranked in enumerate(lists):
        for j,r in enumerate(ranked):
            if i==1 and not r["layout_score"]:continue
            fusion[normalize(r["name"])]+=1/(20+j+1)
    ranked=sorted(data,key=lambda r:(-fusion[normalize(r["name"])],normalize(r["name"])))
    # Cap duplicate head terms: plural and singular variants consume the same budget.
    heads=defaultdict(int);selected=[]
    for r in ranked:
        d=nlp(r["name"]);head=d[-1].lemma_.lower() if len(d) else normalize(r["name"])
        if heads[head]>=2:continue
        heads[head]+=1
        selected.append({k:r[k] for k in ("name","page","evidence")})
        if len(selected)==24:break
    verified=[]
    for i in range(0,len(selected),12):verified.extend(verify({"components":selected[i:i+12]},pages)["grounded_candidates"])
    return ranked,verified,labels
report={"cases":{},"scope":"candidate retrieval and exact textual grounding, not final semantic precision or autonomous modeling","scientific_certification":False}
for name,question,digest,groups in cases:
    path=Path(sys.argv[1])/(name+".pdf")
    assert hashlib.sha256(path.read_bytes()).hexdigest()==digest
    start=time.perf_counter()
    ranked,selected,labels=rank(path,question)
    matches=[{"concept":g,"available":any(x in normalize(r["name"]) for x in g for r in ranked),"selected":any(x in normalize(r["name"]) for x in g for r in selected)} for g in groups]
    baseline=Path("ai-declic-reader-proof")/(name+".json")
    prev=json.loads(baseline.read_text()) if baseline.exists() else {}
    data={"selected":selected,"layout_candidates":labels,"ranked_candidates":ranked,"matches":matches,"seconds":time.perf_counter()-start,
          "previous_contrastive_selected":sum(x["found"] for x in prev.get("lesson_target_matches",[]))}
    (OUT/(name+".json")).write_text(json.dumps(data,indent=2))
    report["cases"][name]={k:v for k,v in data.items() if k not in ("layout_candidates","ranked_candidates")}
    report["cases"][name]["layout_candidate_count"]=len(labels)
    report["cases"][name]["candidate_count"]=len(ranked)
assert set(report["cases"])=={x[0] for x in cases}
report["coverage"]={k:sum(m[k] for c in report["cases"].values() for m in c["matches"]) for k in ("available","selected")}
report["coverage"]["total"]=sum(len(g) for _,_,_,g in cases)
report["peak_process_rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
(OUT/"layout-report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
assert all(len(c["selected"])<=24 for c in report["cases"].values())
