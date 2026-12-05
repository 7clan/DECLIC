"""Exact local canonical anatomy lookup from the entire official reference index.
Separate evaluation of existing layout retrieval, not a hard biological classifier.
"""
import csv,json,re,sys,time,resource,hashlib,math
from pathlib import Path
from collections import defaultdict
import fitz
from app.ai_declic_reader import normalize,verify

def match_index(path):
    with open(path,encoding="utf-8-sig",newline="") as f:
        rows=list(csv.DictReader(f,delimiter="\t"))
    assert rows and {"concept id","representation id","en"}<=rows[0].keys()
    names=defaultdict(list)
    for r in rows:
        n=normalize(r["en"])
        if len(n)>=4:names[n].append(r)
    # Longest names first. Exact boundary match; preserve laterality.
    lookup={n:v[0] for n,v in names.items() if len(v)==1}
    pattern=re.compile(r"(?<!\w)(?:"+"|".join(re.escape(n) for n in sorted(lookup,key=lambda x:(-len(x),x)))+r")(?!\w)")
    return lookup,pattern
def run(index,pdfroot,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    lookup,pattern=match_index(index)
    report={"reference_index_sha256":hashlib.sha256(Path(index).read_bytes()).hexdigest(),"reference_count":len(lookup),"cases":{},"scope":"exact candidate retrieval with source quotations; anatomical name matches do not establish lesson relevance or mesh availability"}
    for p in sorted(Path("ai-declic-reader-proof/layout").glob("*.json")):
        if p.name=="layout-report.json":continue
        name=p.stem;prior=json.loads(p.read_text());start=time.perf_counter()
        with fitz.open(Path(pdfroot)/(name+".pdf")) as doc:
            pages=[{"page":i+1,"text":normalize(" ".join(page.get_text().split()))[:10000]} for i,page in enumerate(doc)]
        rows={}
        for page in pages:
            text=page["text"]
            for m in pattern.finditer(text):
                n=m.group();ev=text[max(0,m.start()-35):min(len(text),m.end()+45)].strip()
                if not 8<=len(ev)<=180:continue
                if n not in rows:rows[n]={"name":n,"page":page["page"],"evidence":ev,"occurrences":0,"concept_id":lookup[n]["concept id"],"representation_id":lookup[n]["representation id"]}
                rows[n]["occurrences"]+=1
        # Exact lookup is an additional evidence channel. Preserve baseline ranking
        # except a modest bump for already relevant candidates with a canonical match.
        base=prior["ranked_candidates"];base_ids={normalize(r["name"]) for r in base}
        fused=[]
        for i,r in enumerate(base):
            n=normalize(r["name"]);score=1/(20+i+1)
            if n in rows:score+=.012
            fused.append((score,n,{k:r[k] for k in ("name","page","evidence")}))
        # Unranked source matches are candidates, not automatic inclusions.
        for n,r in rows.items():
            if n in base_ids:continue
            score=.014+.002*min(3,math.log1p(r["occurrences"]))+.002*min(3,len(n.split()))
            fused.append((score,n,{k:r[k] for k in ("name","page","evidence")}))
        fused.sort(key=lambda x:(-x[0],x[1]))
        selected=[r for _,_,r in fused[:24]]
        checked=[]
        for i in range(0,len(selected),12):checked.extend(verify({"components":selected[i:i+12]},pages)["grounded_candidates"])
        names=[normalize(r["name"]) for r in checked]
        matches=[{"concept":m["concept"],"baseline":m["selected"],"fused":any(x in n for n in names for x in m["concept"])} for m in prior["matches"]]
        r={"selected":checked,"canonical_candidates":list(rows.values()),"matches":matches,"seconds":time.perf_counter()-start}
        (out/(name+".json")).write_text(json.dumps(r,indent=2))
        report["cases"][name]={"baseline_coverage":sum(m["baseline"] for m in matches),"fused_coverage":sum(m["fused"] for m in matches),"canonical_candidates":len(rows),"selected":len(checked),"seconds":r["seconds"]}
    assert len(report["cases"])==4
    report["peak_rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
    (out/"canonical-report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=="__main__":run(*sys.argv[1:4])
