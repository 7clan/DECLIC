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
def row(id,name,desc,move,parent,offset,dimensions,axis="z",amplitude=0,color="#8899bb",unit="none"):
    return {"id":id,"name":name,"description":desc,"motion_description":move,"parent":parent,"offset":offset,"dimensions":dimensions,"axis":axis,"amplitude":amplitude,"motion_unit":unit,"color":color}
# Independently authored test assemblies; not training examples or textbook PDFs.
# No named subject rules in the controller or compiler.
cases={
"pivot_chain":[row("mount","Mount","rectangular beam with flat faces","fixed static support",None,[0,0,0],{"size":[2,.4,2]}),row("hinge","Hinge","cylindrical solid round axle","periodic swing about pivot","mount",[0,.3,0],{"radius":.18,"height":.2},amplitude=.7,unit="radians"),row("member","Member","rectangular beam with flat faces","fixed static support","hinge",[0,1.1,0],{"size":[.3,2.2,.3]}),row("tip","Tip","round spherical globe","fixed static support","member",[0,1.2,0],{"radius":.25},color="#e89236")],
"tube_and_slider":[row("sleeve","Sleeve","annular hollow sleeve with bore","fixed static support",None,[0,0,0],{"radius":.6,"inner_radius":.45,"height":2}),row("slider","Slider","cylindrical solid round axle","reciprocating translation along guide","sleeve",[0,.7,0],{"radius":.3,"height":1.6},axis="y",amplitude=.6,color="#e89236",unit="length"),row("passage","Passage","bent tubular passage following a centerline","fixed static support",None,[0,-1,0],{"radius":.15,"points":[[.6,0,0],[1.2,0,0],[1.5,.5,0],[1.5,1.2,0]]})],
"ring_and_cone":[row("ring","Ring","toroidal doughnut ring","fixed static support",None,[0,0,0],{"radius":1,"tube_radius":.15}),row("rotor","Rotor","conical tapered tip","steady continuous revolution","ring",[0,0,.4],{"radius":.45,"height":1.1},axis="z",amplitude=6.283185,color="#e89236",unit="radians")]
}
# Additional controlled-language fixtures, with independent source contracts.
cases["rail_and_joint"]=[
    row("rail","Rail","rectangular beam with flat faces","held motionless relative to its mount",None,[0,0,0],{"size":[3,.35,.8]}),
    row("carriage","Carriage","round spherical globe","alternating translational travel on a track","rail",[0,.45,0],{"radius":.3},axis="x",amplitude=.9,unit="length",color="#e89236"),
    row("pin","Pin","cylindrical solid round axle","angular rocking around its joint","carriage",[0,.45,0],{"radius":.12,"height":.7},axis="z",amplitude=45,unit="degrees",color="#336699")
]
cases["offset_rotor"]=[
    row("base","Base","rectangular beam with flat faces","fixed static support",None,[0,0,0],{"size":[2,.3,2]}),
    row("shaft","Shaft","cylindrical solid round axle","keeps rotating around the shaft","base",[0,.6,0],{"radius":.16,"height":1},axis="y",amplitude=360,unit="degrees",color="#336699"),
    row("indicator","Indicator","conical tapered tip","fixed static support","shaft",[.7,.3,0],{"radius":.18,"height":.4},color="#e89236")
]
expected={
"pivot_chain":{"mount":["box","fixed"],"hinge":["cylinder","oscillate"],"member":["box","fixed"],"tip":["sphere","fixed"]},
"tube_and_slider":{"sleeve":["hollowCylinder","fixed"],"slider":["cylinder","slide"],"passage":["sweep","fixed"]},
"ring_and_cone":{"ring":["torus","fixed"],"rotor":["cone","spin"]},
"rail_and_joint":{"rail":["box","fixed"],"carriage":["sphere","slide"],"pin":["cylinder","oscillate"]},
"offset_rotor":{"base":["box","fixed"],"shaft":["cylinder","spin"],"indicator":["cone","fixed"]}}
def sentence(r):
    dims=";".join(k+"="+json.dumps(v,separators=(",",":")) for k,v in r["dimensions"].items())
    return f'Part {r["id"]} named {r["name"]} | Shape: {r["description"]} | Motion: {r["motion_description"]} | Parent: {r["parent"] or "none"} | Offset: {json.dumps(r["offset"],separators=(",",":"))} | Dimensions: {dims} | Axis: {r["axis"]} | Amplitude: {r["amplitude"]} {r["motion_unit"]} | Color: {r["color"]}'
contracts={name:[{"id":r["id"],"shape":expected[name][r["id"]][0],"motion":expected[name][r["id"]][1],"offset":r["offset"],"axis":r["axis"],"amplitude":r["amplitude"],"unit":r["motion_unit"]} for r in rows] for name,rows in cases.items()}
(OUT/"expected-contracts.json").write_text(json.dumps(contracts,indent=2))
report=train(OUT/"controller.npz");models=load(OUT/"controller.npz")
report["evaluation"]=evaluate(models)
report["evaluation"]["note"]="Previously failed holdout phrases are regression checks; new paraphrases expand the test but are not a blind independent benchmark."
report["cases"]={}
for name,rows in cases.items():
    # Wide PDF page prevents line wrapping, preserving controlled JSON records.
    doc=fitz.open();page=doc.new_page(width=1800,height=800)
    page.insert_text((30,40),"Original AI DECLIC constrained source fixture: "+name,fontsize=14)
    for i,r in enumerate(rows):page.insert_text((30,80+25*i),sentence(r) if name in ("rail_and_joint","offset_rotor") else json.dumps(r,separators=(",",":")),fontsize=8)
    pdf=OUT/(name+".pdf");doc.save(pdf);doc.close()
    start=time.perf_counter()
    with fitz.open(pdf) as d:text="\n".join(p.get_text() for p in d)
    try:
        result=compile_source(text,models)
        (OUT/(name+".json")).write_text(json.dumps(result,indent=2))
        actual={r["id"]:[r["shape"],r["motion"]] for r in result["decisions"]}
        report["cases"][name]={"status":"compiled" if actual==expected[name] else "semantic_mismatch","seconds":time.perf_counter()-start,"source_sha256":hashlib.sha256(pdf.read_bytes()).hexdigest(),"source_format":"controlled_sentence" if name in ("rail_and_joint","offset_rotor") else "json","decisions":result["decisions"],"expected":expected[name]}
    except ValueError as e:report["cases"][name]={"status":"rejected","error":str(e)}
# Negative controls: real lecture PDF must not be passed off as understood;
# invalid motion units must never silently become a different motion.
bad=[dict(r) for r in cases["tube_and_slider"]];bad[1]["motion_unit"]="radians"
negative={}
for name,text in [("conflicting_motion_units","\n".join(json.dumps(r) for r in bad)),("ordinary_text","A rotating impeller creates pressure head. No measured geometry is supplied.")]:
    try:compile_source(text,models);negative[name]="unexpectedly_accepted"
    except ValueError as e:negative[name]="rejected: "+str(e)
real_path=os.environ.get("DECLIC_UNSTRUCTURED_TEST_PDF")
if real_path:
    path=Path(real_path);digest=hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest=="9f85e06dcb28e08b65cc45b4101132fbdb4f2873655f5efb1ffe1c32d55709b0","lecture source changed"
    with fitz.open(path) as d:plain="\n".join(p.get_text() for p in d)
    try:compile_source(plain,models);negative["real_university_pdf"]="unexpectedly_accepted"
    except ValueError as e:negative["real_university_pdf"]="rejected: "+str(e)
    report["unstructured_source"]={"sha256":digest,"text_characters":len(plain),"scope":"negative control, not interpreted successfully"}
report["negative_controls"]=negative
report["peak_process_rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
report["network_inference_calls"]=0
report["hardware"]="GitHub Linux CPU runner, not user laptop"
report["scientific_certification"]=False
(OUT/"training-report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
assert all(x["status"]=="compiled" for x in report["cases"].values()),report
assert all(v.startswith("rejected:") for v in negative.values()),negative
