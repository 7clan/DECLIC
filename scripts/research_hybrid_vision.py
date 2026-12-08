"""Offline CPU VLM challenger. No scene templates, no cloud inference.
Preserve actual source images, prompts, raw answers and resource receipts.
A parsed answer is not a verified physical reconstruction.
"""
import base64,hashlib,json,os,re,subprocess,sys,time,resource
from pathlib import Path
import fitz
from app.figure_region_candidates import diversified_figure_candidates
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
# Discover the actual executable's accepted flags instead of assuming that
# server and multimodal CLI options are interchangeable.
help_result=subprocess.run([cli,"--help"],capture_output=True,text=True,timeout=30)
help_text=help_result.stdout+"\n"+help_result.stderr
(OUT/"runtime-help.txt").write_text(help_text)
def supports_flag(flag):
    return bool(re.search(r"(?<![\w-])"+re.escape(flag)+r"(?![\w-])",help_text))
reasoning_args=[]
reasoning_mode="runtime default; direct answer instruction only"
if supports_flag("--reasoning"):
    reasoning_args=["--reasoning","off"]
    reasoning_mode="explicit reasoning off"
elif supports_flag("--chat-template-kwargs"):
    reasoning_args=["--chat-template-kwargs",json.dumps({"enable_thinking":False})]
    reasoning_mode="template enable_thinking false; actual response separately inspected"
def run(prompt,image,stem,role_schema=None):
    args=[cli,"-m",model,"--mmproj",projector,"-ngl","0","-t","2","-c","4096","-n","768","--temp","0","--seed","42"]
    if supports_flag("--jinja"):args.append("--jinja")
    args.extend(reasoning_args)
    if role_schema is not None:
        if not supports_flag("--json-schema"):raise ValueError("Runtime cannot execute the JSON schema challenger")
        args.extend(["--json-schema",json.dumps(role_schema,separators=(",",":"))])
    args.extend(["-p",prompt])
    if image:args.extend(["--image",str(image)])
    start=time.perf_counter()
    r=subprocess.run(["/usr/bin/time","-v","-o",str(OUT/(stem+"-resources.txt")),*args],capture_output=True,text=True,timeout=240)
    (OUT/(stem+"-stdout.txt")).write_text(r.stdout)
    (OUT/(stem+"-stderr.txt")).write_text(r.stderr)
    output=r.stdout.strip()
    unfinished=output.count("<think>")>output.count("</think>")
    runs=re.findall(r"eval time\s*=.*?/\s*(\d+) runs",r.stderr)
    exhausted=bool(runs and int(runs[-1])>=767)
    complete=bool(r.returncode==0 and output and not unfinished and not exhausted)
    return {"output_complete":complete,"unfinished_reasoning":unfinished,"token_budget_exhausted":exhausted,"generated_token_runs":int(runs[-1]) if runs else None,"exit_code":r.returncode,"seconds":time.perf_counter()-start,"prompt":prompt,"image_sha256":digest(image) if image else None,"stdout_file":stem+"-stdout.txt","stderr_file":stem+"-stderr.txt","scope":"Unverified model answer, compare visually against supplied page"}
report={"model_sha256":digest(model),"projector_sha256":digest(projector),"model":"OpenBMB MiniCPM-V 4.6 Q4_K_M","cpu_threads":2,"cloud_inference":False,"cases":{}}
instruction="Answer directly and concisely, without reasoning trace or code. Report ROLE (structural, behavioral, contextual, or irrelevant; multiple allowed), BODIES (visible material structures only), RELATIONSHIPS (visible attachments), QUANTITIES (non-material), and UNKNOWN. Use short lines. Do not convert graph axes, pressure, mathematical symbols, or processes into material bodies. Do not invent missing views, dimensions, or dynamics."
# Retain the same source hashes, model, CPU settings and inference parameters.
# The earlier run is the whole-page control; this run tests individually
# identifiable crops. No crop is accepted as a physical object by default.
queries={
    "arm":"Explain and animate the physical two-link manipulator and its joints.",
    "heart":"Explain and animate the physical parts involved in the cardiac cycle.",
    "pump":"Explain and animate the centrifugal pump and its impeller, flow and physical connections.",
    "nephron":"Explain and animate the nephron, filtration, renal tubules and collecting duct."
}
report["mode"]="image_only_visible_evidence_ablation"
report["comparison_control"]={"commit":"3ef43d1","workflow_run":47859977808,"artifact":16078029895,"scope":"Same model, selection, crop resolution, CPU and generation budget; no question or nearby source text in inference prompt"}
role_schema={"type":"object","properties":{
    "role":{"type":"string","enum":["structural","quantitative","context","mixed","uncertain"]},
    "visible_bodies":{"type":"array","items":{"type":"string"},"maxItems":10},
    "visible_connections":{"type":"array","items":{"type":"string"},"maxItems":8},
    "visible_basis":{"type":"string"},
    "missing_geometry":{"type":"string"}
},"required":["role","visible_bodies","visible_connections","visible_basis","missing_geometry"],"additionalProperties":False}
report["generation_budget"]=768
report["reasoning_mode"]=reasoning_mode
report["reasoning_arguments"]=reasoning_args
report["runtime_help_sha256"]=digest(OUT/"runtime-help.txt")
report["region_budget_per_document"]=4
report["scope"]="Offline image-only ablation on the same query-selected crops; compare actual crop hashes and observations with run 47859977808; no reconstructed scene or certified scientific interpretation"
for key,sha in cases.items():
    p=Path(pdfdir)/(key+".pdf")
    if digest(p)!=sha:raise ValueError("Source identity mismatch "+key)
    with fitz.open(p) as doc:
        selected=diversified_figure_candidates(doc,queries[key],limit=4)
        for i,r in enumerate(selected["regions"],1):
            page=doc[r["page"]-1]
            box=fitz.Rect(r["crop_bounds"])
            im=OUT/(f"{key}-region-{i}.png")
            scale=min(3,1200/max(box.width,box.height))
            page.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=box,alpha=False).save(im)
            r.update(image=im.name,image_sha256=digest(im),evidence_id=f"{key}:p{r['page']}:{r['id']}")
    row={"source_sha256":sha,"query":queries[key],"selection":selected,"inferences":[]}
    report["cases"][key]=row
    (OUT/"report.json").write_text(json.dumps(report,indent=2))
    # Test visual role classification as a separate, short inference. This is
    # not a scientific acceptance gate: every selected region stays available.
    for i,r in enumerate(selected["regions"],1):
        im=OUT/r["image"]
        # Blind image observation first: query and extracted text remain
        # metadata only. Compare with the previous context-conditioned run.
        # A graph line or written object name is not a visible material body.
        prompt=("Describe only the actual visible image, without assuming a requested subject. "
                "Classify role as structural (depiction of material objects), quantitative (graph/table/equation), context (text/title/decorative), mixed, or uncertain. "
                "List only visibly depicted material objects and visibly drawn physical attachments. "
                "If there are only words, graph axes, curves, arrows denoting quantities, tables or symbols, do not list them as bodies or connections. "
                "Use empty lists where no actual structure is visible. Do not infer hidden details from a caption or a familiar topic. "
                "Give a brief visible_basis and explicitly describe missing geometric information. No requested target has been provided; do not infer target relevance.")
        try:
            result=run(prompt,im,f"{key}-role-{i}",role_schema)
            raw=(OUT/result["stdout_file"]).read_text().strip()
            # The runtime may print separate reasoning markers. Preserve raw
            # bytes and parse only an entire final JSON answer.
            final=raw.rsplit("</think>",1)[-1].strip()
            parsed=json.loads(final)
            role=parsed.get("role") if isinstance(parsed,dict) and set(parsed)==set(role_schema["required"]) else None
            result["role"]=role if role in role_schema["properties"]["role"]["enum"] else None
            result["observation"]=parsed
            result["role_parse_complete"]=bool(result["exit_code"]==0 and result["output_complete"] and result["role"] and isinstance(parsed.get("visible_bodies"),list) and isinstance(parsed.get("visible_connections"),list))
        except Exception as e:result={"error":str(e),"scope":"Unavailable or unparseable role, not scientific evidence"}
        result.update(evidence_id=r["evidence_id"],page=r["page"],crop_pdf_points=r["crop_bounds"],image_sha256=r["image_sha256"])
        row["inferences"].append(result)
        (OUT/"report.json").write_text(json.dumps(report,indent=2))
    row["unreviewed_region_ids"]=[r["evidence_id"] for r in selected["regions"] if r["evidence_id"] not in {x["evidence_id"] for x in row["inferences"] if x.get("role_parse_complete")}]
    # Preserve all source candidates, exact crop identities and observations.
    # No unverified prediction authorizes geometry or silently drops a crop.
    observations={r["evidence_id"]:r for r in row["inferences"]}
    row["construction_evidence_packet"]=[
        {"evidence_id":r["evidence_id"],"source_sha256":sha,"page":r["page"],"crop_pdf_points":r["crop_bounds"],
         "image":r["image"],"image_sha256":r["image_sha256"],"nearby_text":r["nearby_text"],
         "image_only_observation":observations[r["evidence_id"]].get("observation"),
         "target_relevance_status":"unassessed; separate question-conditioned evaluation required",
         "status":"unverified_model_observation" if observations[r["evidence_id"]].get("role_parse_complete") else "unresolved_observation"}
         for r in selected["regions"]]
    # Do not use the model's own role label as evidence that a structure exists.
    # Preserve all candidates for later independent inspection.
    (OUT/"report.json").write_text(json.dumps(report,indent=2))
completed=sum(x.get("exit_code")==0 for r in report["cases"].values() for x in r["inferences"])
usable=sum(x.get("role_parse_complete",False) for r in report["cases"].values() for x in r["inferences"])
print(json.dumps({"completed_region_processes":completed,"parseable_complete_role_outputs":usable,"attempted":sum(len(r["inferences"]) for r in report["cases"].values()),"scope":"Output completion is not scientific accuracy"}))
if not completed:raise SystemExit("No successful multimodal inference")
# Execution is not scientific correctness; the final report keeps each raw output.
