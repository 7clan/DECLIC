"""Test-only prompt clarification; preserve original master and A3 renderer."""
import os,json,hashlib,base64
from pathlib import Path
from scripts.studio3d_pinned_server import app,providers,provider,model
import asyncio,httpx
from scripts.gemini_quota_fallback import GeminiFallback,MODELS,eligible_models
pinned=providers.route
assert provider=="gemini" and model==MODELS[0]
assert os.getenv("DECLIC_GEMINI_STAGE_FAILOVER")=="1"
fallback=None
catalog_lock=asyncio.Lock()
async def get_fallback():
    global fallback
    async with catalog_lock:
        if fallback is None:
            catalog=await providers.list_gemini_models()
            candidates=eligible_models(catalog)
            fallback=GeminiFallback(models=candidates)
            (root/"gemini-model-catalog.json").write_text(json.dumps({"status":catalog.get("status"),"listed_candidates":[x for x in catalog.get("models",[]) if x.get("id") in MODELS],"enabled_candidates":candidates,"generation_verified_by_listing":False},indent=2),encoding="utf-8")
        return fallback
async def original(prompt,validator,budget=3000,**kwargs):
    if kwargs.get("role","lesson") not in ("lesson","scene3d","custom3d"):return await pinned(prompt,validator,budget,**kwargs)
    if providers.mode() not in ("cloud","hybrid"):return None
    key=os.getenv("GEMINI_API_KEY") or os.getenv("GEMEINI")
    if not key:raise RuntimeError("Gemini audit credential missing")
    request_sequence=sequence
    async with httpx.AsyncClient(timeout=httpx.Timeout(45,connect=6,read=180),trust_env=False) as client:
        async def complete(candidate):
            return await asyncio.wait_for(providers.complete(client,"gemini",candidate,key,prompt,budget),timeout=210)
        def emit(event):
            receipt={"request_sequence":request_sequence,"role":kwargs.get("role","lesson"),**event}
            with (root/"gemini-fallback.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps(receipt)+"\n")
            print("GEMINI_FALLBACK",json.dumps(receipt),flush=True)
        selected=await get_fallback()
        return await selected.route(complete,validator,emit)
root=Path(os.environ.get("DECLIC_PROOF_OUT","engine-pdf-3d-proof"))
root.mkdir(parents=True,exist_ok=True)
from app.library_structural import ImagePrompt
policy=os.environ["DECLIC_PLACEMENT_POLICY"]
assert policy in ("control","placement-clarified","shape-fidelity","visible-action","material-transport","blueprint-library","blueprint-library-review","blueprint-instance-aware","blueprint-vector-evidence","blueprint-figure-regions","blueprint-projected-topology")
TRANSPORT_BLUEPRINT="Distinguish structural boundaries and physical bodies from transported material, signals or particles. For each source-required transport process, identify its real passage and direction, the supporting structural parts, and separately declared schematic moving markers if needed to show the process. Mark such markers as illustrative physical visualization components with explicit source_basis and connect them to their host passage. Do not add transport where not supported by the lesson. Preserve all necessary structural and independently moving mechanical parts. A transported substance must not be represented by translating, scaling or hiding the stationary wall that contains it."
TRANSPORT_GEOMETRY="For source-supported transport, build the structural boundary and any separately declared moving material markers as distinct components. Construct a continuous lumen or path where supported; preserve connections between consecutive passages. Use visible but small schematic markers, distinguish them from actual anatomical or mechanical parts through labels, and use deliberate educational openings or transparent boundaries when appropriate. Never replace the enclosing structure with the marker. Geometry remains faithful to the source, including structural and independently moving mechanical parts. No subject-specific template."
TRANSPORT_MOTION="Animate transported material markers through the already constructed passage, using actual local geometry and named anchors. Keep boundary structures at their rest local pose unless the source explicitly requires mechanical motion or deformation. Do not translate a tube to depict its internal flow. For a continuous cyclic teaching schematic, keep markers on the supported route, distinguish phase timing from measured velocity, and avoid arbitrary movement or scale of fixed components. Use source-supported mechanical motion separately. The transform-only API cannot manipulate material or meshes. If the geometry cannot express a source-required transport process, acknowledge the limitation in the source interpretation instead of faking it."
VISIBLE_GEOMETRY="Design the lesson camera-readable from an ordinary fixed view: if a required moving or flowing feature is physically enclosed, construct an intentional educational cut section, opening or suitable transparent shell, preserving the recognizable external form and the actual internal geometry. Never substitute disappearance of the moving component, motion of its enclosure, or a fake pulse of fixed parts. Explicitly distinguish schematic teaching sections from real openings. For every source-required movement ensure a visible feature of the moving part or independently declared justified flow marker exists; rotationally symmetric bodies need a source-supported visible feature if rotation must be seen. Use local axis and joint geometry consistently. Do not remove required physical components."
VISIBLE_MOTION="Preserve the geometry and the source physical roles. Static casing, supporting frame, fixed ducts and other fixed structures must retain their rest transforms. Derive the motion axis from the constructed local geometry and joint anchors rather than guess world axes. Do not introduce arbitrary scale pulses, translation of fixed parts or visibility toggles merely to satisfy a pixel-motion test. Drive the source-required moving parts or declared transport markers with source-supported motion, distinguishing schematic timing. If the correct motion is hidden by geometry, do not falsify motion to make it visible."
SHAPE_FIDELITY="Whole-object visual fidelity: interpret the locked blueprint as parts of one recognizable physical object, not an inventory of isolated symbols. Before emitting the graph, mentally assemble the entire scene and verify that the source-supported silhouette, relative proportions, actual junctions, curved profiles, openings and continuous passages are represented by the chosen meshes and local transforms. Use compound native or helper geometry where it expresses a required form; a rectangular or circular proxy is appropriate only when it represents that form. Use one geometry representation per intended solid unless distinct meshes are physically justified. Preserve every required independently moving component. For internal mechanisms, use deliberately constructed openings, sections or appropriate material transparency only where supported by the lesson; do not make moving parts disappear. No prior model, subject template, automatic attachment correction or additional solver."
CLARIFICATION="Coordinate placement semantics (the existing renderer): without attachment, local_offset is the complete translation relative to parent_id; the module and named anchors use that component-local origin. If using attachment, the renderer first snaps the part to the target and THEN adds local_offset as an extra displacement in its parent frame. Do not repeat an absolute or parent-relative position as this extra displacement. For a precise point connection, face=anchor aligns child_anchor to target_anchor; face=center/top/bottom/left/right/front/back instead aligns bounding boxes and ignores those anchor coordinates. Prefer a coherent parent-relative placement with attachment=null when you already know the intended local transform. If an attachment is genuinely useful, choose the correct mode and supply only an intentional residual offset, usually zero. Calculate the actual local endpoints and resulting relative poses together so the source-supported connections meet; do not force unrelated or non-contact relationships to coincide. Keep source proportions and shapes; this clarification does not restrict geometry helpers."
assert not any(os.getenv(k) for k in ("DECLIC_ARCHIVED_BLUEPRINT","DECLIC_STRUCTURAL_REPLAY","DECLIC_LIBRARY_REPLAY_RESPONSE","DECLIC_ZERO_AI_REPLAY","DECLIC_HELPER_VARIANT"))
sequence=0
def sha(b):return hashlib.sha256(b).hexdigest()
async def audited(prompt,validator,budget=3000,**kwargs):
    global sequence
    if kwargs.get("role")!="custom3d":return await original(prompt,validator,budget,**kwargs)
    sequence+=1
    text=str(prompt)
    stage=("functional_blueprint_recovery" if "\nReturn a populated strict JSON instance, not schema definitions." in text else "functional_blueprint") if text.startswith("Interpret the actual original PDF") else ("geometry_repair" if "\nRepair the original response\u0027s JSON syntax or schema" in text else "geometry") if text.startswith("Construct a detailed, recognizable original model") else "geometry_delta" if text.startswith("Append ONLY missing declared components") else "geometry_repair" if text.startswith("Correct ONLY the failing component module") else "ai_motion" if text.startswith("Animate the already constructed, locked scene") else "other"
    if text.startswith("Review source coverage of the existing functional blueprint"):stage="blueprint_coverage_review"
    if text.startswith("Repair only the identified module syntax"):stage="geometry_repair"
    if text.startswith("Animate the already constructed, locked scene") and ("Fix only the execution/interface error" in text or "Correct the response contract" in text):stage="ai_motion_repair"
    geometry_stage=stage in ("geometry","geometry_delta","geometry_repair")
    available=[{"page":x["page"],"sha256":sha(base64.b64decode(x["data"]))} for x in list(getattr(prompt,"declic_images",()))[:3]]
    # Single intervention: append one coordinate-semantics clarification to construction prompts only.
    changed=policy in ("placement-clarified","shape-fidelity","visible-action","material-transport") and geometry_stage
    motion_changed=policy in ("visible-action","material-transport") and stage in ("ai_motion","ai_motion_repair")
    blueprint_changed=policy=="material-transport" and stage in ("functional_blueprint","functional_blueprint_recovery")
    added=CLARIFICATION+("\n\n"+SHAPE_FIDELITY if policy in ("shape-fidelity","visible-action","material-transport") else "")+("\n\n"+VISIBLE_GEOMETRY if policy in ("visible-action","material-transport") else "")
    if changed and policy=="material-transport":added+="\n\n"+TRANSPORT_GEOMETRY+"\n\nInterface-first placement: for every source-supported physical contact, explicitly determine both endpoints on the actual constructed meshes in their component-local frames, including primitive offsets, helper mesh endpoints, and local rotations. Transform those endpoints into a common parent frame and solve the residual translation only once. Never combine a translated mesh center, a parent-relative offset, and attachment displacement for the same distance. Check the resulting world-space extents before emitting the graph; no floating joints, disconnected rigid bodies, detached ports or material markers outside their declared passages. Distinguish non-contact functional relationships; do not force them together. Preserve recognizable geometry and do not invent missing source dimensions."
    if changed:
        added+="\n\nFixed-camera observability contract: inspect the constructed geometry as a whole at rest and at two meaningfully different source-required poses. A rotation of a rotationally symmetric silhouette or an internal part hidden behind an opaque boundary does not explain the action. Use only source-supported asymmetric features, an educational section or suitable transparency, or separately declared illustrative tracers along a real passage. Preserve the actual solid geometry and all physical roles; do not invent a new mechanism to satisfy visibility."
    if changed:
        added+="\n\nFor each source-supported point-contact joint or physical junction that must coincide at rest, declare a named_anchors entry on BOTH existing components. Use the exact same functional_role string interface:<unique_id> on the two anchors, different globally unique anchor IDs, component-local point coordinates derived from the constructed meshes, and nonempty source-grounded justification on each. The components must be connected in the locked blueprint. Do not use a shared contact ID for remote relationships, intentional clearance, non-contact effects or uncertain topology; do not fabricate anchors. These declarations are measured by a separate advisory numerical solver and do not alter the geometry."
    if changed:
        added+="\n\nConstruction fidelity contract: choose each physical component's geometry from its source-visible profile and function, not a generic primitive chosen from its name. Before constructing, identify the silhouette, longitudinal centerline, cross-section changes, true openings or junctions and the actual local endpoints that matter. When a profile varies in width or has a nonrectangular outline, consider an extruded polygon; when it follows a curved centerline, consider a sweep; when it is rotationally symmetric with changing radius, consider a revolved profile. Use only supported helper signatures from the capability description, with source-supported or explicitly illustrative coordinates. A primitive is appropriate for a genuinely simple shape; do not add meaningless complexity or duplicate the same solid as a primitive and a helper mesh. For multi-piece bodies, keep the distinct solids physically connected and preserve the actual surface appearance and proportions. Use consistent, restrained material colors unless source meaning requires distinct colors. Keep each separately moving body distinct. Never copy a previous subject's geometry, add features absent from the source, or substitute visual polish for scientific correctness. Check the silhouette and assembly as a whole from more than one ordinary view before emitting the graph."
    if motion_changed:added=VISIBLE_MOTION+("\n\n"+TRANSPORT_MOTION if policy=="material-transport" else "")
    if motion_changed:
        added+="\n\nMotion execution contract: enumerate each required moving role, its exact existing component ID, constructed local axis or passage, and a nonconstant source-supported state trajectory across the lesson. The output motion program must actually assign that trajectory to that component in every relevant phase; a declared marker with unchanged transforms is not flow. Preserve static boundaries and actual physical connections. Evaluate a beginning, middle and later phase mentally for visible movement without camera motion. No invented velocities, quantities, hiding or arbitrary pulses."
    if blueprint_changed:added=TRANSPORT_BLUEPRINT
    lookup=None
    if policy in ("blueprint-library","blueprint-library-review","blueprint-instance-aware","blueprint-vector-evidence","blueprint-figure-regions","blueprint-projected-topology") and stage in ("functional_blueprint","functional_blueprint_recovery"):
        from scripts.blueprint_library_lookup import prepare
        added,lookup=prepare(text)
        if policy=="blueprint-instance-aware":
            added+="\nBefore returning, enumerate the individual source-required physical instances, not just their categories. When the source specifies a count, repeated or paired structures, serial stages, distinct interfaces, or different movement/flow roles, represent each necessary instance by its own component ID, function, silhouette and actual connections. Do not collapse separately required bodies into a plural category or one proxy. Use assembly records only for real grouping, with the necessary physical members still present. Preserve distinct members even when they share motion or shape; conversely do not split a continuous solid merely to increase count. Trace source-supported contacts and passage continuity between these instances, distinguishing contact from non-contact relationships. Check that the count, identities and connection chain match the text and figures, and record uncertainty rather than inventing missing parts. Keep the same schema and no coordinates."
            lookup["instance_aware"]=True
        blueprint_changed=True
    if policy=="blueprint-vector-evidence" and (geometry_stage or stage in ("functional_blueprint","functional_blueprint_recovery")):
        from scripts.pdf_vector_evidence import extract,compact
        from scripts.blueprint_library_lookup import context_from_prompt
        try:
            ctx=context_from_prompt(text) if not geometry_stage else None
            vector_file=root/"native-vector-evidence.json"
            if ctx is not None:
                page_ids=[x["page"] for x in ctx["sources"] if isinstance(x.get("page"),int)]
                data=extract(os.environ["DECLIC_TEST_PDF"],page_ids)
                vector_file.write_text(json.dumps(data,indent=2))
            elif vector_file.exists():data=json.loads(vector_file.read_text())
            else:data={"pages":[]}
            subset=compact(data)
        except (ValueError,KeyError,OSError,RuntimeError,TypeError) as exc:
            subset=[]
            (root/"native-vector-evidence-error.txt").write_text(str(exc)[:500])
        if geometry_stage:changed=True;added=""
        added+="\nNATIVE PDF VECTOR EVIDENCE (2D page coordinates only): "+json.dumps(subset,separators=(",",":"))+"\nUse these paths only when the original figure and labels establish their identity. Preserve relevant relative contour proportions and interfaces when identifiable; do not extrude arbitrary text, chart lines or decoration. Nearby words are candidates, not confirmed labels. A projected outline is not a measured 3D shape; depth and hidden geometry remain uncertain. Empty or truncated paths are not proof of absence."
    if policy=="blueprint-projected-topology" and (geometry_stage or stage in ("functional_blueprint","functional_blueprint_recovery")):
        from scripts.pdf_projected_topology import extract,compact
        from scripts.blueprint_library_lookup import context_from_prompt
        path=root/"projected-topology"/"topology.json"
        try:
            if geometry_stage:data=json.loads(path.read_text()) if path.exists() else []
            else:
                ctx=context_from_prompt(text)
                data=extract(os.environ["DECLIC_TEST_PDF"],[r["page"] for r in ctx["sources"] if isinstance(r.get("page"),int)],path.parent)
            evidence=compact(data)
        except (ValueError,KeyError,TypeError,OSError,RuntimeError) as exc:
            evidence=[];(root/"projected-topology-error.txt").write_text(str(exc)[:500])
        if geometry_stage:changed=True;added=""
        added+="\nPROJECTED SOURCE TOPOLOGY (measured 2D stroke endpoints, not confirmed physical connections): "+json.dumps(evidence,separators=(",",":"))+"\nUse only figure-supported paths after identifying the relevant diagram. Coordinates preserve source aspect ratio. Do not treat a text leader, projected intersection, graph axis, or nearby label as a physical interface. No inferred depth."
    region_receipt=None
    images=getattr(prompt,"declic_images",())
    if policy=="blueprint-figure-regions" and (geometry_stage or stage in ("functional_blueprint","functional_blueprint_recovery")):
        from scripts.pdf_figure_regions import enrich
        try:
            images,region_receipt=enrich(os.environ["DECLIC_TEST_PDF"],images,root/"figure-regions")
        except (ValueError,KeyError,OSError,RuntimeError,TypeError) as exc:
            region_receipt=[]; (root/"figure-region-error.txt").write_text(str(exc)[:500])
        if geometry_stage:changed=True;added=""
        added+="\nIf the attached page has an enlarged region, it is the same original page, not another view or another physical object. Identify the relevant figure from the source and ignore logos, decoration and unrelated images. Infer no hidden dimensions from a 2D crop."
    sent=ImagePrompt(text+"\n\n"+added,images) if changed or motion_changed or blueprint_changed else prompt
    delivered=[{"page":x["page"],"sha256":sha(base64.b64decode(x["data"]))} for x in list(getattr(sent,"declic_images",()))[:3]]
    stem="request-"+str(sequence).zfill(2)
    (root/(stem+"-base.txt")).write_text(text,encoding="utf-8")
    (root/(stem+".txt")).write_text(str(sent),encoding="utf-8")
    record={"sequence":sequence,"stage":stage,"geometry_stage":geometry_stage,"base_prompt_sha256":sha(text.encode()),"prompt_sha256":sha(str(sent).encode()),"prompt_chars":len(str(sent)),"clarification_applied":changed,"motion_clarification_applied":motion_changed,"blueprint_clarification_applied":blueprint_changed,"available_images":available,"sent_images":delivered,"provider":provider,"primary_model":model,"requested_budget":budget,"gemini_max_output_tokens":max(6000,budget),"temperature":0.4,"archived_blueprint":False}
    if lookup is not None:record["blueprint_library_lookup"]=lookup
    if region_receipt is not None:record["figure_region_receipt"]=region_receipt
    raw_count=0
    def capture(raw):
        nonlocal raw_count
        raw_count+=1
        if isinstance(raw,str):(root/(stem+"-response-"+str(raw_count)+".txt")).write_text(raw,encoding="utf-8")
        return validator(raw)
    try:
        result=await original(sent,capture,budget,**kwargs)
        record["parsed"]=bool(result)
        record["selected_model"]=result[2] if result else None
    finally:
        record["raw_response_count"]=raw_count
        with (root/"generation-requests.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps(record)+"\n")
    if result and policy=="blueprint-library-review" and stage in ("functional_blueprint","functional_blueprint_recovery"):
        from scripts.blueprint_coverage_review import review_prompt,apply_review
        plan,initial_provider,initial_model=result
        report={"initial_blueprint":plan.model_dump(mode="json"),"status":"original_retained","scientific_certification":False}
        try:
            prompt2=ImagePrompt(review_prompt(text,plan),getattr(prompt,"declic_images",()))
            reviewed=await audited(prompt2,lambda raw:apply_review(plan,raw),4000,**kwargs)
            if reviewed:
                (candidate,receipt),rp,rm=reviewed
                report.update(receipt=receipt,review_provider=rp,review_model=rm,candidate=candidate.model_dump(mode="json"))
                if (rp,rm)==(initial_provider,initial_model) and (receipt["added_ids"] or receipt["added_connections"]):
                    result=(candidate,initial_provider,initial_model)
                    report["status"]="additive_candidate_selected"
                elif (rp,rm)!=(initial_provider,initial_model):
                    report["status"]="original_retained_model_mismatch"
            else:report["status"]="original_retained_review_unavailable"
        except Exception as exc:
            report.update(status="original_retained_review_error",reason=str(exc)[:500])
        (root/"blueprint-coverage-review.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return result
providers.route=audited
