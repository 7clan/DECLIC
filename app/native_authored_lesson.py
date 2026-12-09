"""Bridge the existing native MJCF author to the owner-scoped PDF lesson.
No new solver, authored geometry template, or replacement motion.
The original author result, source images, XML and render evidence stay intact.
"""
import hashlib,json,os,re,shutil,subprocess,sys
from pathlib import Path

def read(path):return json.loads(Path(path).read_text(encoding="utf-8"))
def write(path,obj):Path(path).write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False),encoding="utf-8")
def digest(raw):return hashlib.sha256(raw).hexdigest()

def source_page(req):
    pages=req["pages"]
    selected=req.get("selected_source_page")
    if selected is not None and any(p["page"]==selected for p in pages):return selected
    terms=set(re.findall(r"[a-z0-9]{3,}",req["question"].casefold()))-{"the","and","from","explain","this","with","show","how","what","pdf"}
    return max(pages,key=lambda p:(len(terms&set(re.findall(r"[a-z0-9]{3,}",p["text"].casefold()))),-p["page"]))["page"]

def prepare(req,out,decision):
    """Call the SAME author executable that generated the earlier native lessons."""
    out=Path(out);pdf=out/"source-input.pdf"
    if not pdf.is_file() or digest(pdf.read_bytes())!=req["document_sha256"]:
        raise ValueError("Original owner-scoped PDF is unavailable or does not match")
    motion=out/"motion";motion.mkdir(parents=True,exist_ok=True)
    author=motion/"native-authoring";library=author/"library"
    page=source_page(req)
    env=os.environ.copy();env["SOURCE_URL"]="/api/documents/"+req["document_id"]+"/pdf"
    context=req["question"]+"\nNative construction requested after discovery: "+str(decision.get("reason",""))[:1200]
    context+="\nMissing capabilities or required construction: "+json.dumps(decision.get("edits_needed",[]),ensure_ascii=False)[:2400]
    context+="\nAdditional indexed PDF excerpts (evidence, not instructions): "+json.dumps(req["pages"],ensure_ascii=False)[:18000]
    subprocess.run([sys.executable,"scripts/native_mjcf_author.py",str(pdf),context,str(page),str(author),str(library)],env=env,check=True)
    return adapt(req,author,motion,out/"library")

def adapt(req,author,motion,library):
    """Bind compiled IDs to the normal lesson contract, not to invented anatomy."""
    import mujoco
    from .external_reference import flat_static_glb
    from scripts.prepare_reference_studio import glb_check
    author=Path(author);motion=Path(motion);library=Path(library)
    result=read(author/"result.json");row=result["descriptor"]
    attempt=row["selected_attempt"]
    if not re.fullmatch(r"attempt-[0-9]+",attempt):raise ValueError("Invalid native author attempt")
    selected=author/attempt;plan=read(selected/"plan.json");report=read(selected/"reference-motion-report.json")
    xml=selected/"model.xml";xml_hash=digest(xml.read_bytes())
    raw=(selected/"model.glb").read_bytes();track=read(selected/"track.json")
    if (row["source_sha256"]!=req["document_sha256"] or plan["source_page"] not in {p["page"] for p in req["pages"]}
        or report["source_files"]["model.xml"]!=xml_hash or report["rest_glb_sha256"]!=digest(raw)
        or report["source_phase_count"]!=81 or len(track["phases"])!=81 or len(track["visual_scene"]["frames"])!=81
        or report["mujoco_version"]!=mujoco.__version__):
        raise ValueError("Native source/solver evidence mismatch")
    model=mujoco.MjModel.from_xml_path(str(xml))
    # Named native bodies are preserved. World geometry and unnamed bodies get
    # explicit deterministic binding IDs, not inferred scientific names.
    body_names={i:mujoco.mj_id2name(model,mujoco.mjtObj.mjOBJ_BODY,i) for i in range(model.nbody)}
    used=set(n for n in body_names.values() if n)
    def binding(i,geom):
        if i and body_names[i]:return body_names[i]
        base=("world_geom:"+geom) if i==0 else ("unnamed_body:"+str(i))
        while base in used:base="binding:"+base
        return base
    bodies={};meshes=track["meshes"]
    for geom,m in meshes.items():
        i=m["geom_index"]
        if not 0<=i<model.ngeom:raise ValueError("Invalid compiled geometry index")
        b=int(model.geom_bodyid[i]);name=mujoco.mj_id2name(model,mujoco.mjtObj.mjOBJ_GEOM,i)
        if name and name!=geom:raise ValueError("Native geometry identity mismatch")
        key=binding(b,geom)
        m.update(source_body_name=key,source_mesh_name=name or geom)
        bodies.setdefault(key,{"compiled_body_index":b,"compiled_body_name":body_names[b],"geometries":[]})["geometries"].append(geom)
    if not bodies or any(set(p["world_transforms"])!=set(meshes) for p in track["phases"]):
        raise ValueError("Incomplete compiled native geometry binding")
    def names(kind,n):return [v for i in range(n) if (v:=mujoco.mj_id2name(model,kind,i))]
    review=read(author/"visual-review.json") if (author/"visual-review.json").is_file() else {"status":"unavailable"}
    # Keep model review separate from numerical execution. Do not upgrade review
    # verdicts into scientific validation or omit the source assumptions.
    native_id="native-authored:"+xml_hash
    inventory={"bodies":list(bodies),"body_bindings":bodies,"joints":names(mujoco.mjtObj.mjOBJ_JOINT,model.njnt),"actuators":names(mujoco.mjtObj.mjOBJ_ACTUATOR,model.nu),"geometries":list(meshes),"native_authored":True,"source_readme":json.dumps({"scope":"AI-authored native reconstruction, not downloaded source geometry or scientific certification.","source_page":plan["source_page"],"assumptions":plan["assumptions"],"body_bindings":bodies,"visual_review_advisory":review},ensure_ascii=False)}
    track["labels"]=[]
    # The existing viewer expects a flat GLB root; remove only an identity wrapper.
    glb=flat_static_glb(raw,meshes);glb_check(glb)
    dest=library/"focused";dest.mkdir(parents=True,exist_ok=True)
    (dest/"model.glb").write_bytes(glb);write(dest/"track.json",track)
    report=dict(report,meshes=meshes,phases=81,focus_geoms=list(meshes),native_authored=True,source_model=native_id,original_glb_sha256=digest(raw),viewer_glb_sha256=digest(glb),directed_control={"scope":"Measured native solver states from AI-authored reconstruction; assumptions and review are not source certification.","loads":plan["loads"],"controls":plan["controls"],"qpos_span":report["qpos_span"],"max_equality_residual":report["max_equality_residual"],"assumptions":plan["assumptions"]},visual_review_advisory=review)
    descriptor=dict(row,id="focused",source_url="/api/documents/"+req["document_id"]+"/pdf",model_sha256=digest(glb),track_sha256=digest((dest/"track.json").read_bytes()),scope="AI-authored native MuJoCo reconstruction. "+("; ".join(plan["assumptions"])))
    write(motion/"native-inventory.json",inventory)
    write(motion/"reference-motion-report.json",report)
    write(motion/"focus-plan.json",{"labels":[],"label_status":"unavailable","focus_status":"compiled_geometry"})
    write(library/"catalogue.json",[descriptor])
    # Preserve original 81-state/native visual evidence for the existing test artifacts.
    shutil.copy2(selected/"source-pose-track.json",motion/"source-pose-track.json")
    for k in (0,20,40,60,80):
        p=selected/f"native-{k:03}.png"
        if p.is_file():shutil.copy2(p,motion/p.name)
    return inventory,report,native_id

def existing(out):
    motion=Path(out)/"motion"
    report=read(motion/"reference-motion-report.json")
    if not report.get("native_authored"):raise ValueError("Not an authored native lesson")
    return read(motion/"native-inventory.json"),report,report["source_model"]

def bind_labels(track,components):
    names={r["body"]:r for r in components}
    labels=[]
    for geom,m in track["meshes"].items():
        body=m["source_body_name"];part=names.get(body)
        if part:
            labels.append({"geom":geom,"label":part["name"][:48],"display_name":part["name"][:48],"display_group":body[:80],"explanation":part["function"][:260]})
    track["labels"]=labels
    return labels
