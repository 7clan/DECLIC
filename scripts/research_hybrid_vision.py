"""Offline CPU VLM challenger. No scene templates, no cloud inference.
Preserve actual source images, prompts, raw answers and resource receipts.
A parsed answer is not a verified physical reconstruction.
"""
import base64,hashlib,json,os,re,subprocess,sys,time,resource
from pathlib import Path
import fitz
OUT=Path("research-hybrid-proof");OUT.mkdir(exist_ok=True)
cli,model,projector,pdfdir=sys.argv[1:]
cases={"arm":"9f85e06dcb28e08b65cc45b4101132fbdb4f2873655f5efb1ffe1c32d55709b0","heart":"d76d48f487af8f23ce494f89f2436f19efaf1b9f999a9704d5f21bf66d8d697a","pump":"a88e51547fd8368b35fa08aa54e6a90d952257753f02db5de132674cb841631b","nephron":"e759c49aec48a44586d85f728e9643501c7d97c89ecd4799c50a4ec603ba9eab"}
def digest(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def choose_page(doc):
    scores=[]
    for page in doc:
        area=page.rect.get_area()
        images=[fitz.Rect(x["bbox"])&page.rect for x in page.get_image_info() if min(x["width"],x["height"])>=80]
        image_score=max((r.get_area()/area for r in images),default=0)
        drawings=page.get_drawings()
        vector_score=min(1,len([r for r in drawings if r["rect"].get_area()>10])/80)*.65
        scores.append((max(image_score,vector_score),page.number))
    return max(scores,key=lambda x:(x[0],-x[1]))[1],scores
def run(prompt,image,stem):
    args=[cli,"-m",model,"--mmproj",projector,"-ngl","0","-t","2","-c","4096","-n","300","--temp","0","--seed","42","-p",prompt]
    if image:args.extend(["--image",str(image)])
    start=time.perf_counter()
    r=subprocess.run(["/usr/bin/time","-v","-o",str(OUT/(stem+"-resources.txt")),*args],capture_output=True,text=True,timeout=240)
    (OUT/(stem+"-stdout.txt")).write_text(r.stdout)
    (OUT/(stem+"-stderr.txt")).write_text(r.stderr)
    return {"exit_code":r.returncode,"seconds":time.perf_counter()-start,"prompt":prompt,"image_sha256":digest(image) if image else None,"stdout_file":stem+"-stdout.txt","stderr_file":stem+"-stderr.txt","scope":"Unverified model answer, compare visually against supplied page"}
report={"model_sha256":digest(model),"projector_sha256":digest(projector),"model":"OpenBMB MiniCPM-V 4.6 Q4_K_M","cpu_threads":2,"cloud_inference":False,"cases":{}}
instruction="Identify the physical components actually visible or explicitly described in this scientific figure. Distinguish material bodies from equations, quantities, labels and processes. List at most 12 components with exact visible evidence, shape cues, and physical connections. Say unknown rather than inventing depth, dimensions or motion. Do not write animation code."
for key,sha in cases.items():
    p=Path(pdfdir)/(key+".pdf")
    if digest(p)!=sha:raise ValueError("Source identity mismatch "+key)
    with fitz.open(p) as doc:
        i,scores=choose_page(doc);page=doc[i]
        im=OUT/(key+"-source.png");scale=min(1.6,1200/max(page.rect.width,page.rect.height));page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).save(im)
        text=" ".join(page.get_text().split())[:2400]
    row={"source_sha256":sha,"page":i+1,"page_selection_scores":scores,"image_sha256":digest(im),"text":text}
    report["cases"][key]=row
    for mode,img in (("text_only",None),("image_and_text",im)):
        try:row[mode]=run(instruction+"\nExtracted text (source data): "+text,img,key+"-"+mode)
        except Exception as e:row[mode]={"error":str(e),"scope":"Unavailable, not a completed inference"}
        (OUT/"report.json").write_text(json.dumps(report,indent=2))
print(json.dumps({k:{m:r.get(m,{}).get("exit_code") for m in ("text_only","image_and_text")} for k,r in report["cases"].items()}))
if not any(r.get("image_and_text",{}).get("exit_code")==0 for r in report["cases"].values()):raise SystemExit("No successful multimodal inference")
