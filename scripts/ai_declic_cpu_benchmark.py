"""Train and benchmark local controller on original held-out structured PDF fixtures."""
import os
# CPU budget and avoid OpenBLAS creating a thread per core.
for name in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):os.environ[name]="2"
import json,time,resource,hashlib
from pathlib import Path
import fitz
from app.ai_declic_controller import train,load,evaluate
from app.ai_declic_compile import compile_source

OUT=Path("ai-declic-proof");OUT.mkdir(exist_ok=True)
def row(id,name,desc,move,parent,offset,dimensions,axis="z",amplitude=0,color="#8899bb"):
    return {"id":id,"name":name,"description":desc,"motion_description":move,"parent":parent,"offset":offset,"dimensions":dimensions,"axis":axis,"amplitude":amplitude,"color":color}
# Independently authored test assemblies; not training examples or textbook PDFs.
# No named subject rules in the controller or compiler.
cases={
"pivot_chain":[row("mount","Mount","rectangular beam with flat faces","fixed static support",None,[0,0,0],{"size":[2,.4,2]}),row("hinge","Hinge","cylindrical solid round axle","periodic swing about pivot","mount",[0,.3,0],{"radius":.18,"height":.2},amplitude=.7),row("member","Member","rectangular beam with flat faces","fixed static support","hinge",[0,1.1,0],{"size":[.3,2.2,.3]}),row("tip","Tip","round spherical globe","fixed static support","member",[0,1.2,0],{"radius":.25},color="#e89236")],
"tube_and_slider":[row("sleeve","Sleeve","annular hollow sleeve with bore","fixed static support",None,[0,0,0],{"radius":.6,"inner_radius":.45,"height":2}),row("slider","Slider","cylindrical solid round axle","reciprocating translation along guide","sleeve",[0,.7,0],{"radius":.3,"height":1.6},axis="y",amplitude=.6,color="#e89236"),row("passage","Passage","bent tubular passage following a centerline","fixed static support",None,[0,-1,0],{"radius":.15,"points":[[.6,0,0],[1.2,0,0],[1.5,.5,0],[1.5,1.2,0]]})],
"ring_and_cone":[row("ring","Ring","toroidal doughnut ring","fixed static support",None,[0,0,0],{"radius":1,"tube_radius":.15}),row("rotor","Rotor","conical tapered tip","steady continuous revolution","ring",[0,0,.4],{"radius":.45,"height":1.1},axis="z",amplitude=6.283185,color="#e89236")]
}
report=train(OUT/"controller.npz");models=load(OUT/"controller.npz")
report["evaluation"]=evaluate(models)
report["cases"]={}
for name,rows in cases.items():
    # Wide PDF page prevents line wrapping, preserving controlled JSON records.
    doc=fitz.open();page=doc.new_page(width=1800,height=800)
    page.insert_text((30,40),"Original AI DECLIC constrained source fixture: "+name,fontsize=14)
    for i,r in enumerate(rows):page.insert_text((30,80+25*i),json.dumps(r,separators=(",",":")),fontsize=8)
    pdf=OUT/(name+".pdf");doc.save(pdf);doc.close()
    start=time.perf_counter()
    with fitz.open(pdf) as d:text="\n".join(p.get_text() for p in d)
    try:
        result=compile_source(text,models)
        (OUT/(name+".json")).write_text(json.dumps(result,indent=2))
        report["cases"][name]={"status":"compiled","seconds":time.perf_counter()-start,"source_sha256":hashlib.sha256(pdf.read_bytes()).hexdigest(),"decisions":result["decisions"]}
    except ValueError as e:report["cases"][name]={"status":"rejected","error":str(e)}
report["peak_process_rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
report["network_inference_calls"]=0
report["hardware"]="GitHub Linux CPU runner, not user laptop"
report["scientific_certification"]=False
(OUT/"training-report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
assert all(x["status"]=="compiled" for x in report["cases"].values()),report
