"""Compare original whole-page input selection with figure-level alternatives.
No model call, no scientific interpretation. Source hashes must match the pinned
benchmark; retain images and exact crop coordinates for independent inspection."""
import hashlib,json,sys
from pathlib import Path
import fitz
from app.figure_region_candidates import document_figure_candidates,diversified_figure_candidates
OUT=Path("research-figure-proof");OUT.mkdir(exist_ok=True)
cases={"arm":"9f85e06dcb28e08b65cc45b4101132fbdb4f2873655f5efb1ffe1c32d55709b0","heart":"d76d48f487af8f23ce494f89f2436f19efaf1b9f999a9704d5f21bf66d8d697a","pump":"a88e51547fd8368b35fa08aa54e6a90d952257753f02db5de132674cb841631b","nephron":"e759c49aec48a44586d85f728e9643501c7d97c89ecd4799c50a4ec603ba9eab"}
report={}
queries={"arm":"Explain and animate the physical two-link manipulator and its joints.","heart":"Explain and animate the physical parts involved in the cardiac cycle.","pump":"Explain and animate the centrifugal pump and its impeller, flow and physical connections.","nephron":"Explain and animate the nephron, filtration, renal tubules and collecting duct."}
for name,sha in cases.items():
    p=Path(sys.argv[1])/(name+".pdf")
    assert hashlib.sha256(p.read_bytes()).hexdigest()==sha
    with fitz.open(p) as doc:
        scores=[]
        for page in doc:
            area=page.rect.get_area()
            images=[fitz.Rect(x["bbox"])&page.rect for x in page.get_image_info() if min(x["width"],x["height"])>=80]
            image_score=max((r.get_area()/area for r in images),default=0)
            vector_score=min(1,len([r for r in page.get_drawings() if r["rect"].get_area()>10])/80)*.65
            scores.append((max(image_score,vector_score),page.number))
        best=max(scores,key=lambda x:(x[0],-x[1]))[1]
        page=doc[best];s=min(1.6,1200/max(page.rect.width,page.rect.height))
        page.get_pixmap(matrix=fitz.Matrix(s,s),alpha=False).save(OUT/(name+"-baseline.png"))
        rows=document_figure_candidates(doc,limit=4)
        for i,r in enumerate(rows["regions"]):
            page=doc[r["page"]-1];box=fitz.Rect(r["crop_bounds"]);scale=min(3,1200/max(box.width,box.height))
            file=OUT/(f"{name}-region-{i+1}.png")
            page.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=box,alpha=False).save(file)
            r.update(image=file.name,image_sha256=hashlib.sha256(file.read_bytes()).hexdigest())
        alternative=diversified_figure_candidates(doc,queries[name],limit=4)
        for i,r in enumerate(alternative["regions"]):
            page=doc[r["page"]-1];box=fitz.Rect(r["crop_bounds"]);scale=min(3,1200/max(box.width,box.height))
            file=OUT/(f"{name}-diverse-{i+1}.png")
            page.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=box,alpha=False).save(file)
            r.update(image=file.name,image_sha256=hashlib.sha256(file.read_bytes()).hexdigest())
        report[name]={"source_sha256":sha,"baseline_page":best+1,**rows,"alternative":alternative}
(OUT/"report.json").write_text(json.dumps(report,indent=2))
