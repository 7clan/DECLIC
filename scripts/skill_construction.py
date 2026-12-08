"""AI selects a general construction skill and supplies source-derived parameters.
Native solver and independent matrix audit, with original frames preserved."""
import asyncio,base64,json,os,sys,shutil
from pathlib import Path
import fitz,httpx,mujoco,numpy as np
from app.experimental_gemini import complete
from app.library_structural import ImagePrompt,object_json
from app.construction_skills import compile_skill
from scripts.native_mjcf_author import native_model,write,sha
from scripts.native_render_repair import numerical
async def main():
    pdf=Path(sys.argv[1]);question=sys.argv[2];page=int(sys.argv[3]);out=Path(sys.argv[4]);lib=Path(sys.argv[5])
    out.mkdir(parents=True,exist_ok=True)
    with fitz.open(pdf) as doc:
        pg=doc[page-1];text=pg.get_text();image=pg.get_pixmap(matrix=fitz.Matrix(1.6,1.6),alpha=False).tobytes("png")
    (out/"source-page.png").write_bytes(image)
    guide={"skill":"linear_elastic_coordinates","when":"linear elastic systems with independent scalar translation coordinates, positive masses and a symmetric stiffness matrix. Native fixed-tendon eigendecomposition gives the exact supplied K. For supported slender flexural members, endpoint-based smooth bending is visual only.","arguments":{"title":"string","source_page":page,"up_axis":"Z","load_policy":"source_exact","undeformed_outline":True,"coordinates":[{"id":"unique name","mass":"positive normalized mass","origin":[0,0,0],"axis":[1,0,0]}],"stiffness":"n by n numerical symmetric K in coordinate order","force":"n constant generalized force values, initially at rest","solids":[{"id":"unique name","owner":"coordinate id or ground","center":"world xyz at rest","half_size":"xyz half extents","rgba":[0.6,0.7,0.8,1],"label":"concise component name","explanation":"physical role","evidence":"source description"}],"members":[{"id":"unique name","start":{"owner":"coordinate id or ground","point":"world xyz at rest"},"end":{"owner":"coordinate id or ground","point":"world xyz at rest"},"kind":"beam","radius":"display cross-section radius or spring wire radius","segments":12,"turns":4,"coil_radius":0.05,"rgba":[0.3,0.4,0.5,1],"label":"component name","explanation":"role","evidence":"source description"}],"duration":"0.2–8 seconds","camera":{"azimuth":130,"elevation":-15,"distance_factor":2.1},"assumptions":["explicit normalization and limitations as individual strings"]}}
    prompt=("You are a scientific construction agent. Read the source PDF page and user question. Choose whether the documented general construction skill suits this source. If appropriate return JSON {tool:'linear_elastic_coordinates',arguments:...} using exact documented arguments. Otherwise return {tool:'unresolved',reason:...}. Design complete source-grounded visible geometry with every actual connection and support, readable proportions, and meaningful labels; the tool computes motion and visible attachment deformation, never prescribe frames. Use a right-handed Z-up coordinate convention, explicit source axes, and small illustrative force relative to stiffness. Mark load_policy source_exact if numeric load is specified; otherwise illustrative_normalized only for a freely chosen force. Declare normalized constants, zero damping and initially at rest where specified. Forces and fixed support glyphs are derived by the tool. Choose the actual member kind; springs use connected helical geometry, not straight beam substitutes. Use readable educational component names rather than internal IDs. Keep actual physical parameters intact; display scaling is separate and disclosed. Do not manually draw them. Use actual source mass/stiffness order; do not substitute a guessed mechanism. Exact enum values only: up_axis X/Y/Z, load_policy source_exact/illustrative_normalized, member kind beam/spring/straight. Segments integer 4–16 or 6+ per turn and <=48 for spring; turns 2–8 for spring, coil_radius numeric. The skill's illustrative schema values are not a template or source. Source page "+str(page)+"\nTask "+question+"\nText "+text+"\nTool manual "+json.dumps(guide))
    async with httpx.AsyncClient(timeout=180,trust_env=False) as c:
        replay=os.environ.get("DECLIC_REPLAY_PLAN")
        if replay:
            replay_choice=json.loads(Path(replay).read_text());write(out/"replay-provenance.json",{"mode":"archived AI plan, controlled regression only","plan_sha256":sha(Path(replay).read_bytes())})
        if not replay and os.environ.get("DECLIC_REPRESENTATION_GUIDE")=="1":
            from scripts.representation_planner import plan_representation
            contract=await plan_representation(c,question,text,[{"page":page,"data":base64.b64encode(image).decode()}],out/"representation")
            prompt+="\nAdvisory representation contract (preserve original source science): "+json.dumps(contract)+"\nUse the source-supported spatial scene when the task requests physical shape or motion; graphs may supplement it. Do not substitute a graph for a requested structural animation."
        for attempt in range(4):
            folder=out/f"attempt-{attempt}";folder.mkdir()
            try:
                if replay:
                    choice=replay_choice;raw=json.dumps(choice)
                else:
                    raw=await complete(c,"gemini",os.environ["DECLIC_AUTHOR_MODEL"],os.environ["GEMINI_API_KEY"],ImagePrompt(prompt,[{"page":page,"data":base64.b64encode(image).decode()}]),7500);choice=object_json(raw)
                (folder/"raw.txt").write_text(raw);write(folder/"tool-call.json",choice)
                if choice["tool"]!="linear_elastic_coordinates":write(out/"unresolved.json",choice);return
                p=choice["arguments"]
                if p["source_page"]!=page:raise ValueError("Wrong source page")
                plan,update,labels=compile_skill(p);write(folder/"plan.json",plan)
                write(folder/"presentation-policy.json",update.presentation)
                p=update.effective_parameters
                report=native_model(plan,folder,visual_update=update)
                audit=numerical(folder)
                M=np.asarray(audit["mass_matrix_at_initial"]);K=np.asarray(audit["passive_stiffness_tangent_at_initial"])
                suppliedM=np.diag([r["mass"] for r in p["coordinates"]]);suppliedK=np.asarray(p["stiffness"])
                freq=np.sqrt(np.linalg.eigvalsh(np.diag(1/np.sqrt(np.diag(M)))@K@np.diag(1/np.sqrt(np.diag(M)))))
                F=np.asarray(p["force"]);tr=json.loads((folder/"track.json").read_text());t=np.array([r["time"] for r in tr["phases"]]);q=np.array([r["qpos"] for r in tr["phases"]]);S=np.diag(1/np.sqrt(np.diag(suppliedM)));lam,V=np.linalg.eigh(S@suppliedK@S);g=V.T@S@F
                modes=np.array([g[i]*(1-np.cos(np.sqrt(max(0,lam[i]))*t))/lam[i] if lam[i]>1e-9 else g[i]*t*t/2 for i in range(len(lam))]).T
                expected=modes@V.T@S
                check={"mass_error":float(np.max(abs(M-suppliedM))),"stiffness_error":float(np.max(abs(K-suppliedK))),"analytic_step_response_max_error":float(np.max(abs(q-expected))),"natural_frequencies":freq.tolist(),"supplied_mass":suppliedM.tolist(),"supplied_stiffness":suppliedK.tolist(),"force":F.tolist(),"q_range":[q.min(0).tolist(),q.max(0).tolist()],"source_matrix_agreement_requires_independent_PDF_comparison":True}
                write(folder/"skill-audit.json",check)
                # A separate visual review receives the source and actual rendered evidence, not just the plan.
                from scripts.native_render_repair import evidence
                review_prompt="Compare original source image and actual native render sheets. Audit orientation, continuous attachment, load/support cues, scale, lighting, framing, labels and scientific correctness. Distinguish physical parameters from display scaling. Return JSON {verdict,defects,proposed_changes}. Check whether the model is too small or motion too subtle, whether undeformed outlines are readable rather than cluttered, whether component labels use human-readable names, and whether each depicted member matches its intended type. Do not declare success from compiler or numerical error alone. Question: "+question+"\nRepresentation contract: "+json.dumps(locals().get("contract",{}))+"\nPresentation audit: "+json.dumps(update.presentation)+"\nEffective plan: "+json.dumps(p)+"\nNumerical audit: "+json.dumps(check)
                review=None
                try:
                    review=object_json(await complete(c,"gemini",os.environ["DECLIC_AUTHOR_MODEL"],os.environ["GEMINI_API_KEY"],ImagePrompt(review_prompt,evidence(folder,out/"source-page.png",page)),5000));write(folder/"visual-review.json",review)
                except Exception as exc:(folder/"visual-review-error.txt").write_text(str(exc))
                tr["labels"]=[l for l in labels if l["geom"] in tr["meshes"]];write(folder/"track.json",tr)
                mid="native";dest=lib/mid;dest.mkdir(parents=True,exist_ok=True)
                for filename in ("model.glb","track.json"):shutil.copy2(folder/filename,dest/filename)
                row={"id":mid,"label":p["title"],"animated":True,"native_authored":True,"source_url":os.environ["SOURCE_URL"],"scope":"AI-designed source-derived scene; native solver plus visual interpolation. Display displacement factor: "+str(update.presentation["display_displacement_factor"])+"; illustrative load factor: "+str(update.presentation["illustrative_load_factor"]),"selected_attempt":folder.name}
                write(lib/"catalogue.json",[row]);write(out/"result.json",{"descriptor":row,"audit":check,"labels":tr["labels"],"source_sha256":sha(pdf.read_bytes()),"report":report,"presentation":update.presentation,"visual_review":locals().get("review")});return
            except Exception as e:
                (folder/"diagnostic.txt").write_text(str(e));print(f"Attempt {attempt}: {str(e)[:500]}",flush=True)
                if replay:raise
                if isinstance(e,httpx.HTTPStatusError) and e.response.status_code in (401,403):raise
                if isinstance(e,httpx.HTTPStatusError) and e.response.status_code in (429,500,502,503,504):
                    retry=e.response.headers.get("Retry-After","")
                    delay=min(120,max(30*2**attempt,int(retry) if retry.isdigit() else 0))
                    if attempt<3:await asyncio.sleep(delay)
                else:
                    prompt+="\nPrevious tool diagnostic: "+str(e)[:1200]
                    if attempt<3:await asyncio.sleep(2**attempt)
    raise ValueError("No completed skill model")
if __name__=="__main__":asyncio.run(main())
