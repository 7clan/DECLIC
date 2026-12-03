"""Live, opt-in research pipeline: source -> BOM -> graph -> rendered evidence -> critique -> refinement.
Only public fixture PDF pages are sent. Actual generated code executes only in the existing browser sandbox.
"""
import argparse,base64,hashlib,json,math,os,time
from pathlib import Path
import fitz,httpx
from PIL import Image,ImageDraw
from playwright.sync_api import sync_playwright,expect
from browser_wait import wait_for
from app.structural_scene3d import Blueprint,Graph,Critique,assemble_payload,mapping_diagnostics,assembly_yield,functional_interface_audit,silhouette_geometry_audit,MissingPartsPatch,missing_components,merge_missing_parts,merge_missing_parts_partial,repair_missing_parts_delta,require_component_coverage,EmptyGeometryPatch,empty_physical_components,merge_empty_geometry,anchor_inventory,normalize_duplicate_anchors,normalize_equation_anchor_refs,normalize_behavior_anchor_refs,DiscoveryPatch,promote_discoveries,preserve_provenance,preserve_refinement_interfaces,classify_spatial_assembly_groups,reconcile_discovery_items
from app.structural_scene3d import GeometrySchemaPatch,geometry_schema_isolation,apply_geometry_schema_patch
from app.physical_behavior import PhysicalBehaviorModel,behavior_diagnostics,compile_bound_behavior
from app.mechanism_compiler import MechanismGraph,compile_mechanism,scoped_declaration_change,audit_mechanism_declaration
from app.mechanism_repair import DeclarationRepairPatch,normalize_declaration,full_audit,repair_scope,repair_transaction,measured_span_inventory
from app.coincident_joints import normalize_pin_observations,pin_geometry_guidance,pin_sample_audit,pin_ids
from pydantic import ValidationError
from app.spatial_interfaces import BehaviorProposal,reconcile,verify_rest_frames
from scripts.behavior_audit_metrics import summarize_frames,compare_frames
from app.causal_diagnostics import summarize as summarize_causal,moving_guide_reference_audit
from app.endpoint_consistency import endpoint_audit,dynamic_audit,compare_residuals
from app.behavior_patch import BehaviorPatchProposal,apply_patch,schema_scope,physical_scope,normalize_telemetry,ownership_repair_guidance,parse_lenient_patch,retry_scope,primitive_repair_examples,motion_only_scope,rigid_joint_repair_guidance
from app.gemini_retry import post_gemini_with_retry,RequestPacer,structured_generation_config
from app.kinematic_chain import KinematicChainPatch,chain_scope,apply_chain_patch,downstream_motion_gain,select_chain_candidate
from app.rigid_geometry_repair import RigidGeometryPatch,geometry_repair_scope,apply_geometry_patch,geometry_rest_verification,unchanged_motion,select_geometry_candidate
from app.source_review_routing import select_source_review_models,try_source_review_models
from app.candidate_selection import candidate_score,select_candidate,rigid_ids,choose_refinement,motion_only_selection,choose_combined_variant,motion_repair_eligibility
from app.source_equations import EquationContract,audit_equations,parse_equation_items,apply_equation_item_patch,EquationItemPatch,measurement_binding_inventory,EquationQuantityReview,quantity_compatibility
from app.behavioral_review import SourceProcess,SourceContractReview,BehavioralCritique,evaluate_process,combine_review,static_rotation_checks,audit_source_contract,reconcile_source_review,SourceProcessPatch,parse_source_items,apply_source_item_patch,repair_redundant_actor_static_conditions,parse_source_review_items,reconcile_source_review_items,ActorCoveragePatch,component_mechanism_coverage,merge_actor_coverage,QuantitativeTravelReview,quantitative_completeness,merge_quantitative_travel,QuantitativeSecondLookReview,quantitative_second_look_scope,add_sequential_rotation_floors,audit_linear_advisories

ARGS=argparse.ArgumentParser(description=__doc__)
ARGS.add_argument("--compile-only",action="store_true",help="Compile and inspect 81 runtime phases without visual refinement, screenshots, TTS or video")
COMPILE_ONLY=ARGS.parse_args().compile_only
AUDIT_STARTED=time.monotonic()
PHYSICAL=os.getenv("DECLIC_PHYSICAL_BEHAVIOR")=="1"
UNIFIED=os.getenv("DECLIC_UNIFIED_SCIENTIFIC")=="1"
if UNIFIED and not COMPILE_ONLY:raise SystemExit("Unified structural generation currently requires --compile-only; render its saved lesson separately")
if COMPILE_ONLY and (not PHYSICAL or os.getenv("DECLIC_DECLARATIVE_MECHANISMS")!="1"):raise SystemExit("--compile-only requires declarative physical behavior")
OUT=Path("structural-3d-proof")
OUT.mkdir(exist_ok=True)
PDF=Path(os.environ["DECLIC_TEST_PDF"])
MODEL=os.environ["DECLIC_AUDIT_MODEL"]
# The single sequential audit shares one pacer across stages and retries.
REQUEST_PACER=RequestPacer(4.2,token_budgets={"gemini-3.1-flash-lite":210000})
KEY=os.environ.get("GEMINI_API_KEY") or os.environ.get("GEMEINI")
DEFAULT_SOURCE_URL="https://engineering.purdue.edu/~wassgren/teaching/ME20000/NotesAndReading/Lec38_LectureNotes.pdf"
SOURCE_URL=os.environ.get("DECLIC_TEST_PDF_URL") or DEFAULT_SOURCE_URL
QUESTION=os.environ.get("DECLIC_TEST_QUESTION") or os.environ.get("DECLIC_STRUCTURAL_QUESTION") or "Explain the actual four-stroke spark-ignition engine in the selected PDF. Show its essential functional components, connections, coordinated motion and internal flow across the four stages. Distinguish it from the ideal Otto cycle. Titles, narration and labels in Arabic."
LANG=os.environ.get("DECLIC_PROOF_LANG","ar")
assert LANG in ("ar","en")
LANGUAGE={"ar":"Arabic","en":"English"}[LANG]
with fitz.open(PDF) as source_doc:
    page_spec=os.environ.get("DECLIC_STRUCTURAL_PAGES") or ("2,3" if SOURCE_URL==DEFAULT_SOURCE_URL else ",".join(str(i+1) for i in range(source_doc.page_count)))
    PAGES=[int(x) for x in page_spec.split(",")]
    assert PAGES and len(set(PAGES))==len(PAGES) and all(1<=n<=source_doc.page_count for n in PAGES),"Invalid source page selection"
report={"physical_behavior_enabled":PHYSICAL,"model":MODEL,"source_url":SOURCE_URL,"source_sha256":hashlib.sha256(PDF.read_bytes()).hexdigest(),"source_pages":PAGES,"question":QUESTION,"stages":[],"educational_review":"pending","limits":"Exploratory one sample. No automated approval of scientific accuracy. Actual source pages are the reference; external taxonomy retrieval and exact mesh occupancy are not implemented."}

def save():
    (OUT/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
def dump(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2))
def image_part(path):
    return {"inline_data":{"mime_type":"image/jpeg" if path.suffix==".jpg" else "image/png","data":base64.b64encode(path.read_bytes()).decode()}}
def ask(stage,prompt,schema,images,raw_patch=False,model=None):
    if not KEY:raise RuntimeError("Missing Gemini credential")
    model=model or MODEL
    record={"stage":stage,"provider":"gemini","model":model};report["stages"].append(record);start=time.monotonic()
    # JSON mode plus local schema/relationship validation. Do not assume that
    # every provider accepts the entire Pydantic JSON schema vocabulary.
    try:
        text=prompt+"\nUse "+LANGUAGE+" for human-readable lesson titles, labels and narration. Keep identifiers and schema enums unchanged.\nReturn a single JSON object matching this schema:\n"+json.dumps(schema.model_json_schema(),ensure_ascii=False)
        parts=[{"text":text}]+[image_part(p) for p in images]
        generation_config=structured_generation_config(model)
        record["generation_config"]=generation_config
        with httpx.Client(timeout=httpx.Timeout(100,connect=10),trust_env=False) as client:
            response=post_gemini_with_retry(client,"https://generativelanguage.googleapis.com/v1beta/models/"+model+":generateContent",headers={"x-goog-api-key":KEY},payload={"contents":[{"parts":parts}],"generationConfig":generation_config},stage=stage,model=model,report=report,save=save,pacer=REQUEST_PACER)
            record["http_status"]=response.status_code
            response.raise_for_status()
        data=response.json()
        record["usage"]=data.get("usageMetadata",{})
        candidate=data["candidates"][0]
        record["finish_reason"]=candidate.get("finishReason")
        raw="".join(p.get("text","") for p in candidate["content"]["parts"] if not p.get("thought"))
        (OUT/(stage+"-raw.json")).write_text(raw)
        if raw_patch:
            result=json.loads(raw)
            record["parsed_json"]=True
            record["item_validation"]="deferred_to_lenient_patch"
            return result
        if UNIFIED and schema is Blueprint:
            from app.unified_semantics import reconcile_blueprint
            normalized,receipt=reconcile_blueprint(json.loads(raw))
            dump(OUT/(stage+"-semantic-reconciliation.json"),receipt)
            result=schema.model_validate(normalized)
        else:result=schema.model_validate_json(raw)
        record["parsed"]=True
        dump(OUT/(stage+".json"),result.model_dump(mode="json"))
        return result
    except Exception as e:
        record["error"]=type(e).__name__
        if not isinstance(e,httpx.HTTPStatusError):
            record["detail"]=str(e)[:1200]
        raise
    finally:
        record["seconds"]=round(time.monotonic()-start,2);save()

def ask_geometry_graph(stage,prompt,images,context):
    raw=ask(stage,prompt,Graph,images,raw_patch=True)
    audit=geometry_schema_isolation(raw)
    history={"initial":audit,"attempts":[]}
    report.setdefault("geometry_schema_repair",{})[stage]=history
    dump(OUT/(stage+"-schema-isolation.json"),audit);save()
    for attempt in range(1,3):
        if not audit["pending"] or audit["blocking"]:break
        label=stage+f"-schema-item-repair-{attempt}"
        request=("Repair ONLY the malformed slots in the exact pending list. Return GeometrySchemaPatch edits keyed by repair_key. "
            "For each edit item copy the original raw item, changing only editable_fields (null means the malformed primitive object may be replaced). "
            "Keep all other supplied fields exactly equal, including component IDs, valid sibling primitives, transforms and anchors. "
            "A part_metadata item excludes shapes. Include every required_explicit_field with a physically consistent, source-grounded value. "
            "Use radius as the outer radius for hollowCylinder; inner_radius must be strictly smaller. Do not enlarge a valid outer radius to hide an omitted inner radius. "
            "Do not guess exact source dimensions: justify schematic proportions using source evidence and existing geometry, or omit an unsupported correction. "
            "Never delete a part or primitive to pass validation.\nSource:\n"+context+
            "\nRead-only complete raw graph:\n"+json.dumps(raw,ensure_ascii=False)+
            "\nExact pending slots:\n"+json.dumps(audit["pending"],ensure_ascii=False))
        try:
            patch=ask(label,request,GeometrySchemaPatch,images,raw_patch=True)
            raw,merged=apply_geometry_schema_patch(raw,patch)
            audit=merged["after"];history["attempts"].append(merged)
            dump(OUT/(label+"-merge-audit.json"),merged)
            dump(OUT/(label+"-merged-raw.json"),raw)
        except (ValueError,httpx.HTTPError) as error:
            history["attempts"].append({"stage":label,"error":type(error).__name__,
                **({"detail":str(error)[:1000]} if not isinstance(error,httpx.HTTPStatusError) else {})})
        finally:save()
    history["final"]=audit
    dump(OUT/(stage+"-schema-final-audit.json"),history);save()
    # Do not pass partial or malformed geometry to the renderer.
    if audit["pending"] or audit["blocking"]:
        raise ValueError("Unresolved geometry schema slots after bounded item repair: "
                         +str(len(audit["pending"]))+" pending, "+str(len(audit["blocking"]))+" blocking")
    result=Graph.model_validate(raw)
    dump(OUT/(stage+".json"),result.model_dump(mode="json"))
    history["full_graph_valid"]=True;save()
    return result

def source_context():
    pages=[];images=[]
    with fitz.open(PDF) as doc:
        for number in PAGES:
            page=doc[number-1];pages.append({"page":number,"text":page.get_text()[:14000]})
            pix=page.get_pixmap(matrix=fitz.Matrix(1.5,1.5),alpha=False)
            name=OUT/f"source-page-{number}.png";pix.save(name);images.append(name)
    return json.dumps({"question":QUESTION,"source":pages},ensure_ascii=False),images

def inspect(lesson,name,plan):
    folder=OUT/name;folder.mkdir(exist_ok=True)
    dump(folder/"lesson.json",lesson)
    views=[];diagnostics=[];behavior_frames=[]
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(headless=True,args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader"])
        page=browser.new_page(viewport={"width":1440,"height":1000})
        page.goto("http://127.0.0.1:8000")
        page.locator("#demo-login").click();expect(page.locator("#auth-overlay")).to_be_hidden()
        page.locator('[data-view="studio"]').click()
        page.evaluate("""({code,lang})=>{
         const host=document.getElementById('studio-3d');host.hidden=false;host.replaceChildren();document.getElementById('studio-svg').style.display='none';
         window.sandboxEvents=[];const f=document.createElement('iframe');f.setAttribute('sandbox','allow-scripts');f.style.cssText='width:100%;height:100%;border:0';f.src='/studio3d-sandbox';
         addEventListener('message',e=>{if(e.source!==f.contentWindow||e.origin!=='null'||e.data?.channel!=='declic-custom3d')return;window.sandboxEvents.push(e.data);if(e.data.kind==='loaded')f.contentWindow.postMessage({channel:'declic-custom3d',kind:'init',code,progress:0,lang},'*');});host.append(f);
        }""",{"code":lesson["world_code"],"lang":LANG})
        host=page.locator("#studio-3d");host.scroll_into_view_if_needed()
        wait_for(page,"sandboxEvents.some(e=>e.kind==='rendered'||e.kind==='error')",timeout=15000)
        ev=page.evaluate("sandboxEvents")
        if any(e["kind"]=="error" for e in ev):
            host.screenshot(path=str(folder/"runtime-error.png"));dump(folder/"runtime-error.json",ev[-1]);raise RuntimeError(str(ev[-1]))
        cameras=[("front",[0,0,1]),("side",[math.pi/2,0,1]),("top",[0,1.56,1]),("isometric",[.72,.42,1])]
        # Actual browser composites from four views, sampled across motion.
        samples=[0,.5,1]
        for camera,pose in cameras:
            for phase in samples:
                previous=page.evaluate("sandboxEvents.length")
                page.evaluate("""([camera,progress])=>document.querySelector('#studio-3d iframe').contentWindow.postMessage({channel:'declic-custom3d',kind:'inspect',camera,progress},'*')""",[pose,phase])
                wait_for(page,"n=>sandboxEvents.slice(n).some(e=>e.kind==='error'||(e.kind==='rendered'&&e.graph))",previous,timeout=10000)
                event=page.evaluate("sandboxEvents.at(-1)")
                if event["kind"]=="error":raise RuntimeError(event["message"])
                assert abs(event["progress"]-phase)<.001
                inventory=event["graph"].get("inventory",[])
                if inventory:
                    physical={c.id for c in plan.components if c.kind=="physical"}
                    instantiated={x["id"] for x in inventory if x["geometry_objects"]>0}
                    entry={"phase":phase,"physical_components_instantiated":len(physical&instantiated),"physical_instantiation_yield":len(physical&instantiated)/len(physical) if physical else None,"physical_ids_without_geometry":sorted(physical-instantiated),"mesh_count":sum(x["meshes"] for x in inventory),"inventory":inventory}
                    metric=report["assembly_yield"][name]
                    if metric["runtime_instantiation"] is None:
                        metric["runtime_instantiation"]=entry
                        save()
                page.wait_for_timeout(150)
                filename=folder/f"{camera}-{phase:.2f}.png";host.screenshot(path=str(filename))
                views.append((filename,f"{camera} | p={phase:.2f}"))
                if camera=="isometric":diagnostics.append({"progress":phase,"visual_inspection":event.get("visual"),**event["graph"]})
        if PHYSICAL:
            def frame_at(phase,section=False):
                previous=page.evaluate("sandboxEvents.length")
                page.evaluate("""([progress,section])=>document.querySelector('#studio-3d iframe').contentWindow.postMessage({channel:'declic-custom3d',kind:'inspect',camera:[.72,.42,1],progress,section},'*')""",[phase,section])
                wait_for(page,"n=>sandboxEvents.slice(n).some(e=>e.kind==='error'||(e.kind==='rendered'&&e.graph))",previous,timeout=10000)
                event=page.evaluate("sandboxEvents.at(-1)")
                if event["kind"]=="error":
                    dump(folder/"runtime-error.json",event)
                    host.screenshot(path=str(folder/"runtime-error.png"))
                    raise RuntimeError(event["message"])
                assert abs(event["progress"]-phase)<.001 and bool(event["section"])==section
                return {"progress":phase,**event["graph"]["behavior"],"transforms":event["graph"]["transforms"]}
            try:
                for i in range(81):
                    behavior_frames.append(frame_at(i/80))
                for i in range(len(lesson["steps"])):
                    phase=(i+.5)/len(lesson["steps"])
                    frame_at(phase,True)
                    page.wait_for_timeout(120)
                    filename=folder/f"cutaway-{i+1}.png";host.screenshot(path=str(filename))
                    views.append((filename,f"cutaway | p={phase:.3f}"))
                frame_at(0,False)
            finally:
                dump(folder/"behavior-frames.json",behavior_frames)
                summary=summarize_frames(behavior_frames)
                dump(folder/"behavior-summary.json",summary)
                report.setdefault("physics_runtime",{})[name]=summary
                save()
        # Additional stage-midpoint screenshots expose local events that could
        # be absent at global phase endpoints.
        n=len(lesson["steps"])
        for i in range(n):
            phase=(i+.5)/n;previous=page.evaluate("sandboxEvents.length")
            page.evaluate("""p=>document.querySelector('#studio-3d iframe').contentWindow.postMessage({channel:'declic-custom3d',kind:'inspect',camera:[.72,.42,1],progress:p},'*')""",phase)
            wait_for(page,"n=>sandboxEvents.slice(n).some(e=>e.kind==='error'||(e.kind==='rendered'&&e.graph))",previous,timeout=10000)
            event=page.evaluate("sandboxEvents.at(-1)")
            if event["kind"]=="error":raise RuntimeError(event["message"])
            page.wait_for_timeout(150)
            filename=folder/f"chapter-{i+1}.png";host.screenshot(path=str(filename))
            views.append((filename,f"chapter {i+1} midpoint"))
        browser.close()
    dump(folder/"diagnostics.json",diagnostics)
    # Preserve originals and send an explicitly labelled contact sheet.
    cols=3;w=480;h=310
    sheet=Image.new("RGB",(cols*w,math.ceil(len(views)/cols)*h),"white");draw=ImageDraw.Draw(sheet)
    for i,(filename,label) in enumerate(views):
        im=Image.open(filename).convert("RGB");im.thumbnail((w-12,h-26))
        x=(i%cols)*w;y=(i//cols)*h
        draw.text((x+8,y+5),label,fill="black")
        sheet.paste(im,(x+(w-im.width)//2,y+24))
    contact=folder/"contact.jpg";sheet.save(contact,quality=88)
    return contact,diagnostics

BUILD="""Construct the provided blueprint as a complete declarative graph. Every declared component appears exactly once with its original ID. The blueprint describes functional systems and connects_to interfaces, NOT spatial parenting. Choose parent_id yourself for correct transform inheritance and kinematics (null for roots). You may add empty transform-only helper parts with new IDs, helper:true, no shapes, module_code, label or expose; these represent pivots or coordinate frames, not additional physical components. Declared components must not be helpers. Functional connections may be cyclic; spatial parent/attachment dependencies must be acyclic. Connect functional interfaces using actual geometry, anchor positions and motion; a functional connection need not be a parent-child relationship. Use independently animated parts when appropriate. No need for renderer, camera or lights. All transforms are parent-local, rotations in radians, Y up. Shapes automatically become meshes; use optional module_code for complex original geometry. A module receives THREE, group, api, must add its own geometry to group or return a THREE.Object3D. Example module: const m=new THREE.Mesh(new THREE.TorusGeometry(1,.15),new THREE.MeshStandardMaterial({color:0x4488cc}));group.add(m);. Do not use scene, external assets, DOM, timers or imports. For relative attachment: attachment:{target_id:'base',face:'top',gap:0} aligns actual world bounding boxes and centers transverse axes, then applies local_offset; use face:'anchor', child_anchor and target_anchor local vectors for exact joints. Do not use box snapping when it breaks the real connection. Parent and attachment dependencies must be acyclic. The deterministic assembler orders them for you. Attachment sets the initial pose; maintain moving joints during motion_code where needed. For internal visibility set expose:true on the ENCLOSURE component only; inner components should be distinct physical objects. Each physical part must create geometry, assembly groups may be empty. Follow each physical component silhouette_profile and geometry_intent. A declared multi_part or curved_profile component requires distinct meaningful meshes or a bounded procedural curved profile; use a single primitive only where supported by the source. Use source-supported geometry and explicit interfaces, not isolated generic primitive placeholders unless the source warrants them. Provide concise labels in the requested lesson language for physical parts. motion_code receives THREE, parts, api, p (0..1) and deterministically sets transforms by p. parts is a mapping of component ID to Object3D root. No renderer manipulation. For example: parts.moving.position.y+=2*api.phase(p,.25,.75); (initial poses restored before each update). Use native math for joint kinematics and continuous motion; every chapter covers equal global time. Explain in the requested lesson language. Mark schematic approximations. Do not force every component to touch: functional gaps, cavities and separated entities may be correct. Use concise code; serialized graph must fit 24000 characters."""
BUILD+="\nDISCOVERY: If a genuinely necessary physical subcomponent is absent from the blueprint, construct it with a new stable ID and helper:false, and include a discovered_components record with the exact ID, name, function, existing system_id, connects_to (at least one original declared component), source_basis and a specific justification. Distinguish PDF-supported details from inferred standard anatomy or schematic choices. Do not promote decorative clutter. Empty transform helpers are not discoveries. Return no discovery records for existing IDs."

if PHYSICAL:
    BUILD+="\nPHYSICS MODE: Do not generate motion_code; leave it empty. Construct initial geometry in coherent local coordinates. Declare globally unique named_anchors on parts for every moving joint, guide origin, path waypoint and connection needed by the physics planner. Each named anchor has id and local_point in its component's local coordinate system; locate it on the real geometry. Include any required visible markers (e.g. transport) in the functional blueprint before constructing. Use explicit axes, dimensions and initial poses, and avoid arbitrary parenting of independently constrained components. For every moving guide, declare a named origin on the actual supporting reference frame and a distinct target anchor on the moving part itself. At a joint shared by independently moving parts, declare separate globally unique local anchors on the appropriate owners, coincident in the initial assembled pose where the source requires it. A component ID is never a substitute for an anchor ID. Prefer independent transform roots for separately driven bodies unless inheriting the parent transform is physically intended. Provide anchors for each required connection, including both ends of rigid links, and avoid assuming a geometric center is the actual joint. The separate behavior planner will own animation."

PHYSICS_BUILD="""Design a domain-independent PhysicalBehaviorModel from the source and completed geometry. Every target_component_id must be a real constructed part/helper. Consider all constructor_discovered components and their functional interfaces; a static part may be appropriate, but do not ignore required dynamics. Existing anchors are immutable except through explicit proposed_spatial_interfaces. Use exact locked IDs and coordinates for unmodified anchors; request missing physical interfaces instead of inventing references. Deformation must change local shape, not move every vertex by the same vector. Use coordinate-dependent displacement fields or justified local scale changes; distinguish rigid-body motion from elastic shape change. For any slender flexible shape ensure geometry has sufficient bounded subdivisions along its deformation axis. Implement source-derived proportional equations using shared states and exact rational coefficients in derived expressions; no independent clocks for variables tied by a common factor. Apply the same physical-to-visual scale to linked displacement quantities and preserve their signs. Measure actual geometry rather than only declaring correct state variables. Use normalized_domain clock across the whole lesson, unless physical_time is explicitly justified. Use shared states with units and source-grounded ranges; derive dependent states via arithmetic expressions (Python math syntax, **, sin/cos in radians). Choose generic primitives for actual coupled physical relationships, not independent arbitrary tweens. Rotation ratio is dimensionless and offset is radians; guide_axis is world or origin-local as specified. For guided link projection use a real driver anchor, positive rigid length and correct branch. guide_origin must be a named anchor ID, not a component ID. target_anchor_id must be owned by the constraint target_component_id. Reference existing named anchor IDs directly in constraints. Do not repeat existing anchor definitions in anchors[]; the authoritative spatial inventory is hydrated by code. Use proposed_spatial_interfaces only for a genuinely new interface or a justified transfer. Do not substitute unrelated anchors just to compile. Bridge endpoints are target-local, rigid links must not scale. Use explicit dependencies for semantic ordering when necessary; spatial dependencies are inferred automatically. For activation use intervals or predicates. Always explicitly specify coordinate_space for interval events: normalized_progress means [0,1] lesson phase and MUST omit state_var_id; state_variable means actual values in that variable\'s declared units and requires state_var_id. Predicates use actual state units and omit coordinate_space. Do not confuse phase windows with physical state ranges. Transport uses cycles_per_state_unit or world_units_per_state_unit, is schematic not a fluid solver, and requires an existing marker geometry. Use spatial_expression only on suitable subdivided meshes. Include joint separation, guide deviation and event activation telemetry where applicable. Distinguish illustrative approximations from source equations. Do not claim scientific approval. Return the complete behavior schema, not JavaScript."""

PHYSICS_BUILD+="\nFor source-coupled rigid loops, use an explicit shared loop_group ID on each participating rigid two_anchor_connection and on guided_translation with mode closed_loop (guide_origin, guide_axis, guide_space, target_anchor_id, loop_group, optional seed_displacement; never independent state_var_id or link_length). Each rigid bridge must reference two distinct external owners, neither on the bridge itself. Supply actual target-local endpoints. The deterministic solver derives rigid distances from the assembled geometry and solves the group after upstream driver transforms. For planar mechanisms supply a source-supported world-space plane_normal on a group bridge; only endpoint-equivalent interfaces are supported in this solver. Do not force unsupported 3D rotational degrees of freedom into this approximation. Preserve source phase ranges, branch/initial pose and meaningful dimensions; solve reports are not scientific validation. For a source-supported continuous interval motion with return to rest, use numeric custom_property or state_dependent_activation easing smoothstep_pulse over a positive-duration interval, or an explicit source-derived continuous expression for a different motion profile. Never substitute visibility toggling for a moving solid."

# Schematic, non-subject-specific reference patterns, not a predefined animation.
# IDs and dimensions below are illustrative; the model must use actual source anchors.
PHYSICS_BUILD+="""
REFERENCE PATTERNS (adapt relationships, never copy IDs or numbers into the scene):
1. Coupled linkage: shared angular state spans the entire SOURCE process, not one rotation by default. Example sequence (partial model): {"id":"drive","type":"driven_rotation","target_component_id":"rotor","params":{"state_var_id":"angle","axis":[0,0,1],"ratio":1,"offset":0}}; {"id":"slide","type":"guided_translation","target_component_id":"slider","depends_on":["drive"],"params":{"mode":"link_projection","guide_origin":"guide_origin","guide_axis":[0,1,0],"guide_space":"world","target_anchor_id":"slider_pin","driver_anchor_id":"rotor_pin","link_length":4,"branch":1}}; {"id":"join","type":"two_anchor_connection","target_component_id":"link","depends_on":["drive","slide"],"params":{"anchor_a_id":"rotor_pin","anchor_b_id":"slider_pin","local_endpoint_a":[0,-2,0],"local_endpoint_b":[0,2,0],"stretch_mode":"rigid"}}. Driver anchor must belong to the actual driver, not the dependent link or slider; independent transforms must not inherit unintended rotations. Guide direct mode instead uses {"mode":"direct_state","guide_origin":"fixed","guide_axis":[0,1,0],"target_anchor_id":"moving","state_var_id":"phase","amplitude":2,"offset":0}. Never mix mode fields.
2. Gated transport: derived state {"id":"input","unit":"V","inputs":["time"],"expression":"5*sin(2*pi*time)"}; predicate event {"id":"gate","predicate":{"inputs":["input"],"expression":"input > 0.7"},"target_component_id":"gate_part","effect":"custom_property","effect_params":{"property":"position.y","inactive_value":0,"active_value":0.2,"easing":"step"}}; transport {"id":"flow","type":"directed_transport","target_component_id":"marker","params":{"waypoint_anchor_ids":["inlet","outlet"],"gate_event_id":"gate","flow_rate":1,"state_var_id":"time","rate_unit":"cycles_per_state_unit"}}. This illustrates a gate, not an exact diode circuit law. Physical actuators move; hiding a solid part is not mechanical opening.
3. Continuous field: {"id":"wave","type":"spatial_expression","target_component_id":"field_mesh","params":{"inputs":["time"],"expression":"0.1*sin(3*x-2*pi*time)","displacement_axis":[0,0,1],"max_displacement":0.1,"max_vertices":12000}}. A scalar threshold predicate can trigger a color shift or pulse. Only use a spatially sampled mesh if it actually exists. Match the complete source sequence and check each required functional interface and event. Use rad or deg for rotations. Do not assert numerical accuracy when dimensions are schematic.
"""

def assembled_rest_frames(plan,graph,name,behavior=None):
    """Exact assembled transforms from the same isolated worker, without drawing."""
    from scripts.studio3d_rest_inspection import inspect_assembled_world
    static=graph.model_copy(update={"motion_code":""})
    lesson=assemble_payload(plan,static,behavior)
    trace={}
    try:
        result=inspect_assembled_world(lesson["world_code"],causal=behavior is not None,inspection_only=True,trace=trace)
    finally:
        dump(OUT/(name+"-rest-inspection-timing.json"),trace)
    if behavior is not None:
        raw_causal=result.get("causal_audit")
        if raw_causal is None:raise RuntimeError("Causal inspection report unavailable")
        dump(OUT/(name+"-causal-samples.json"),raw_causal)
        return raw_causal
    frames=result["rest_frames"]
    dump(OUT/(name+"-rest-frames.json"),frames)
    return frames

def repair_actor_coverage(name,plan,contract,context,reference):
    """One bounded, source-grounded additive pass after discovery; gaps remain
    explicit if the provider fails or the source cannot support a requirement."""
    before=component_mechanism_coverage(contract,plan,PAGES)
    history={"before":before,"after":before}
    if contract is not None and (not before["complete"] or not contract.actor_dispositions):
        try:
            patch=ask(name+"-source-actor-coverage","Re-read the source and requested task. Account for each listed omitted physical component using its exact blueprint ID. Return actor_dispositions (active/static/uncertain, underlying action_families, source page/location and reason) and additions with stage_id or null for global, complete source-grounded requirements for missing mechanisms. Keep all existing requirements unchanged; do not invent motion for passive supports, frames, or containers, or claim static simply because a component was omitted. Account for each explicitly required transport path or other process not represented by ANY blueprint component in unmodeled_mechanisms. Cite source page and location; do not invent an actor ID. Preserve existing stage timing. Use physical_expected and physical metrics for motion, illustration_convention separately.\n"+context+"\nBlueprint:\n"+plan.model_dump_json()+"\nContract:\n"+contract.model_dump_json()+"\nCoverage:\n"+json.dumps(before,ensure_ascii=False),ActorCoveragePatch,reference)
            contract,history=merge_actor_coverage(contract,plan,patch,PAGES)
        except Exception as error:history["repair_error"]=type(error).__name__
    dump(OUT/(name+"-source-actor-coverage.json"),history)
    if contract is not None:dump(OUT/(name+"-source-process-covered.json"),contract.model_dump(mode="json"))
    report.setdefault("source_actor_coverage",{})[name]=history;save()
    return contract

def repair_quantitative_coverage(name,plan,contract,context,reference):
    before=quantitative_completeness(contract,PAGES)
    audit={"before":before,"after":before,"accepted":[],"scientific_certification":False}
    if contract is not None and contract.kind in ("staged","continuous") and before["rotation_targets"]:
        try:
            review=ask(name+"-quantitative-travel-review","Independently re-read original source text and page images. For EACH listed rotating component review total cumulative angular travel over the entire requested process and each distinct stage separately, BEFORE seeing any proposed behavior. Derive radians from source-supported angular increments, kinematic geometry or explicit revolution counts; cite page and precise location and explain arithmetic. Do not infer a numerical angle from stage count alone. Distinguish cumulative absolute travel from net rotation and period from displacement; account for dwell and reversals. For each scope (global stage_id=null, or existing stage ID) return source_supported with a new unique rotation_travel_rad Requirement and minimum_rotation_rad only if justified; otherwise not_quantifiable or not_applicable with no requirement. Never replace existing requirements or invent a value. Source-supported stage minima may be added only for the actual source-linked stage; do not assume equal increments. If stage mapping or physical units are ambiguous explain in derivation. Scene length is not calibrated physical distance.\nOriginal source:\n"+context+"\nBlueprint:\n"+plan.model_dump_json()+"\nCurrent contract (locked):\n"+contract.model_dump_json()+"\nQuantitative scope:\n"+json.dumps(before,ensure_ascii=False),QuantitativeTravelReview,reference)
            contract,audit=merge_quantitative_travel(contract,plan,review,PAGES)
            dump(OUT/(name+"-quantitative-travel-review.json"),review.model_dump(mode="json"))
            # Only contradictory/ambiguous angular rows are reopened. Keep
            # accepted siblings and all original source requirements intact.
            retry_history=[]
            for attempt in range(2):
                pending=[r for r in audit.get("rejected",[]) if r.get("repairable_quantitative_scope")] if not retry_history else retry_history[-1].get("pending",[])
                if not pending:break
                keys={(r["finding"]["component_id"],r["finding"]["stage_id"]) for r in pending}
                try:
                    repaired=ask(name+f"-quantitative-scope-repair-{attempt+1}","Re-read the exact source and correct ONLY these component/stage findings. stage_id=null means the complete process, not a single stage. State one final explicit cumulative angular value in degrees or radians for the requested scope and put the equivalent value in minimum_rotation_rad. Do not repeat unrelated stage/total values in the derivation; do not substitute another scope. Return not_quantifiable with no requirement if the source does not justify a value. Preserve other findings and existing checks.\nSource:\n"+context+"\nRejected findings:\n"+json.dumps(pending,ensure_ascii=False),QuantitativeTravelReview,reference)
                    scoped=QuantitativeTravelReview(findings=[f for f in repaired.findings if (f.component_id,f.stage_id) in keys])
                    contract,delta=merge_quantitative_travel(contract,plan,scoped,PAGES)
                    repaired_keys={(r["component_id"],r["stage_id"]) for r in delta["accepted"]+delta["unquantified"]}
                    replacement={(r["finding"]["component_id"],r["finding"]["stage_id"]):r for r in delta["rejected"] if r.get("repairable_quantitative_scope")}
                    remaining=[replacement.get((r["finding"]["component_id"],r["finding"]["stage_id"]),r) for r in pending if (r["finding"]["component_id"],r["finding"]["stage_id"]) not in repaired_keys]
                    retry_history.append({"attempt":attempt+1,"audit":delta,"pending":remaining})
                    audit["accepted"].extend(delta["accepted"]);audit["unquantified"].extend(delta["unquantified"]);audit["after"]=delta["after"]
                except Exception as error:
                    retry_history.append({"attempt":attempt+1,"error":type(error).__name__,"pending":pending})
            audit["quantitative_scope_repair_history"]=retry_history
            audit["unresolved_quantitative_scope_findings"]=retry_history[-1]["pending"] if retry_history else [r for r in audit["rejected"] if r.get("repairable_quantitative_scope")]
        except Exception as error:
            audit["review_error"]=type(error).__name__
            if not isinstance(error,httpx.HTTPStatusError):audit["detail"]=str(error)[:1000]
    # A failed first review, a not_quantifiable claim, an omitted stage, or an
    # insufficient global lower bound all get a source-only second look.
    # Run before physics planning; never use rendered motion as source proof.
    if contract is not None and contract.kind in ("staged","continuous"):
        scope=quantitative_second_look_scope(contract,PAGES,audit)
        second={"scope":scope,"attempted":False,"scientific_certification":False}
        if scope["rotation_slots"] or scope["linear_advisories"]:
            second["attempted"]=True
            try:
                repaired=ask(name+"-quantitative-second-look","Independently re-read the ORIGINAL source text and figures for the specific unresolved slots. Inspect source diagrams, labelled stages, endpoints, geometry, paths, angular increments and complete revolutions, not merely the absence of speed or dimensions. A travel count can be derived from diagram evidence even without angular velocity or calibrated lengths. Review the exact stage and its actor, and explicitly explain any prior not_quantifiable rationale; if a value really cannot be inferred, return not_quantifiable with the specific missing physical relation and exact inspected page/location. Never force a number. For rotation return a unique new Requirement in radians with one final explicit cumulative angular value for THAT scope. For global lower-bound reconciliation, inspect each source-linked stage contribution and reconcile the complete process; an insufficient global minimum does not contradict stage minima, but a stronger justified global check must cover their sum. Do not sum overlapping stages, arbitrary stage counts, duplicate requirements, net displacements or different reference frames. Do not overwrite valid checks. For linear advisories only, return source_supported with a positive minimum_m converted from explicit physical units and quantity cumulative_absolute_travel, net_displacement or excursion, source citation and conversion; otherwise return not_quantifiable with no numeric value. Do not convert schematic scene dimensions into metres. Linear findings are advisory only, not runtime requirements. Return only requested component/stage slots, no unrelated changes.\nSource:\n"+context+"\nLocked source contract:\n"+contract.model_dump_json()+"\nSecond-look scope:\n"+json.dumps(scope,ensure_ascii=False),QuantitativeSecondLookReview,reference)
                keys={(r["component_id"],r["stage_id"]) for r in scope["rotation_slots"]}
                scoped=QuantitativeTravelReview(findings=[f for f in repaired.findings if (f.component_id,f.stage_id) in keys])
                contract,delta=merge_quantitative_travel(contract,plan,scoped,PAGES)
                second["rotation_merge"]=delta
                second["linear_review"]=audit_linear_advisories(contract,PAGES,scope,repaired)
                audit["accepted"].extend(delta["accepted"]);audit.setdefault("unquantified",[]).extend(delta["unquantified"])
                second["unresolved_scope"]=quantitative_second_look_scope(contract,PAGES,delta)
            except Exception as error:
                second["error"]=type(error).__name__
                if not isinstance(error,httpx.HTTPStatusError):second["detail"]=str(error)[:1000]
        audit["quantitative_second_look"]=second
        # A full set of disjoint, comparable source-linked numeric minima
        # entails a lower bound independent of provider availability. Keep
        # the weaker global check and archive every contributing source.
        contract,floors=add_sequential_rotation_floors(contract,PAGES)
        audit["sequential_lower_bound_reconciliation"]=floors
        audit["after"]=quantitative_completeness(contract,PAGES)
        audit["remaining_quantitative_scope"]=quantitative_second_look_scope(contract,PAGES,{"unquantified":audit.get("unquantified",[])})
        dump(OUT/(name+"-quantitative-second-look-audit.json"),second)
        dump(OUT/(name+"-sequential-lower-bound-audit.json"),floors)
    report.setdefault("quantitative_source_review",{})[name]=audit
    dump(OUT/(name+"-quantitative-source-audit.json"),audit)
    if contract is not None:dump(OUT/(name+"-source-process-quantitative.json"),contract.model_dump(mode="json"))
    save()
    return contract

def review_equation_quantities(name,contract,context,reference,plan):
    """Separate source interpretation from geometry availability; no invented conversions."""
    if contract is None or not contract.ratios:return contract
    review=EquationQuantityReview()
    error_info={}
    try:
        review=ask(name+"-equation-quantity-review","Independently read the original source pages FIRST. For each candidate ratio, identify the actual source variables and physical quantities in its exact formula. Determine whether the proposed observable for each indexed term is the SAME physical quantity and target, not merely a quantity with the same dimension or an available geometry channel. Report one finding per ratio_id with exact original source page/location, mapping_supported, reason, and indexed source_variable/source_quantity/component_id/mapping_explanation for each term. For example, a ratio of absolute volumes cannot be replaced by a ratio of rigid lengths or changes in position; a conversion needs an independently source-supported relation including offsets, and this runtime only measures direct length change, projected displacement or same-component anchor distance change. Angular, volume, mass, temperature, pressure or other unsupported observables remain explicitly unverified. Never relabel physical quantities to match the schema. Do not change any formula, coefficient, phase window or target. If source interpretation is uncertain mark mapping_supported=false.\nOriginal source:\n"+context+"\nFunctional blueprint:\n"+plan.model_dump_json()+"\nCandidate ratios:\n"+json.dumps([r.model_dump(mode="json") for r in contract.ratios],ensure_ascii=False),EquationQuantityReview,reference)
    except Exception as error:
        error_info={"error":type(error).__name__}
        if not isinstance(error,httpx.HTTPStatusError):error_info["detail"]=str(error)[:1000]
    result=contract.model_copy(update={"quantity_review":review})
    audit={"findings":review.model_dump(mode="json"),"compatibility":{r.id:quantity_compatibility(r,review) for r in result.ratios},"scientific_certification":False,**error_info}
    dump(OUT/name/"equation-quantity-review-audit.json",audit)
    report.setdefault("equation_quantity_review",{})[name]=audit
    save()
    return result

def plan_behavior(name,plan,graph,context,reference,feedback=None,source_process=None,motion_seed=None,evaluate_seed_only=False):
    require_component_coverage(plan,graph)
    folder=OUT/name;folder.mkdir(exist_ok=True)
    graph,namespace_audit=normalize_duplicate_anchors(graph)
    aliases=namespace_audit["anchor_namespaces"]
    dump(folder/"anchor-namespaces.json",namespace_audit)
    report.setdefault("anchor_namespaces",{})[name]=namespace_audit
    save()
    anchors=anchor_inventory(graph)
    dump(folder/"original-construction.json",graph.model_dump(mode="json"))
    frames=assembled_rest_frames(plan,graph,name)
    interfaces=functional_interface_audit(plan,graph,frames)
    silhouette=silhouette_geometry_audit(plan,graph,report.get("silhouette_geometry_audit",{}).get("original") if name=="refined" else None)
    dump(folder/"silhouette-geometry-audit.json",silhouette)
    report.setdefault("silhouette_geometry_audit",{})[name]=silhouette
    interfaces["diagnostics"].extend(silhouette["diagnostics"])
    dump(folder/"functional-interface-audit.json",interfaces)
    report.setdefault("functional_interface_audit",{})[name]=interfaces;save()
    bindings=measurement_binding_inventory(frames,anchors)
    dump(folder/"equation-measurement-bindings.json",bindings)
    if source_process is not None and (name=="refined" or motion_seed is not None) and (OUT/"original/source-process-with-equations.json").exists():
        original_contract=SourceProcess.model_validate_json((OUT/"original/source-process-with-equations.json").read_text())
        source_process=source_process.model_copy(update={"governing_equations":original_contract.governing_equations})
        dump(folder/"source-process-with-equations.json",source_process.model_dump(mode="json"))
    elif source_process is not None:
        # Retain early source equations, repair only malformed slots with actual geometry/anchor identities.
        prior_equations=source_process.governing_equations
        try:
            early_path=OUT/"source-process-raw.json"
            early_raw=json.loads(early_path.read_text()).get("governing_equations") if early_path.exists() else None
            if early_raw is not None:
                raw_eq=early_raw
            else:
                raw_eq=ask(name+"-governing-equations","Read the original source pages and task independently. Transcribe governing formulas and their page/figure locations, including all solved coefficients, equilibrium and compatibility relationships. Do not infer a ratio solely from the illustration. Where the source establishes proportional signed changes under a shared factor, emit a ratio group of exact rational coefficients with one common_factor, factor_direction, phase_window and terms bound to real physical component IDs. Use the same quantity kind for all terms. For length_change use the actual local axis_index (0=x,1=y,2=z); for projected_displacement use a canonical world direction_axis and optional owned named anchor; for anchor_distance_change use two existing owned anchors. Use a shared visual magnification, never separate gain per component. If an equation cannot be measured, list it in formulas with not_observable or not_implemented and explain; never fabricate ratios or measurements. Mark uncertain when extraction is incomplete. Preserve complete original source formulas even if the runtime cannot solve them. Return EquationContract.\n"+context+"\nBlueprint:\n"+plan.model_dump_json()+"\nRest frames:\n"+json.dumps(frames,ensure_ascii=False)+"\nNamed anchors:\n"+json.dumps(anchors,ensure_ascii=False)+"\nAvailable measurement bindings (not proof of physical equivalence):\n"+json.dumps(bindings,ensure_ascii=False),EquationContract,reference,raw_patch=True)
            raw_eq,alias_audit=normalize_equation_anchor_refs(raw_eq,aliases)
            dump(folder/"equation-anchor-alias-resolution.json",alias_audit)
            eq,items=parse_equation_items(raw_eq,bindings)
            history=[{"initial":items}]
            for i in range(2):
                pending=[x for x in items["pending"] if x["kind"] in ("ratio","formula")]
                if not pending:break
                try:
                    patch=ask(name+f"-equation-item-repair-{i+1}","Repair ONLY the listed malformed equation slots. Preserve valid equations, exact source formula text, source location and stable IDs. For a missing ratio group add exactly one source-supported group referenced by the repaired formula, or use not_implemented/not_observable when measurement is unsupported. Never invent ratios. Use exact errors and actual geometry bindings. Return edits with repair_key, item and optional additional_ratios.\\nSource:\\n"+context+"\\nBlueprint:\\n"+plan.model_dump_json()+"\\nRest frames:\\n"+json.dumps(frames,ensure_ascii=False)+"\\nAnchors:\\n"+json.dumps(anchors,ensure_ascii=False)+"\\nMalformed slots:\\n"+json.dumps(pending,ensure_ascii=False)+"\nExact available measurement bindings:\n"+json.dumps(bindings,ensure_ascii=False)+"\nDo not substitute distance or length for mass, volume, pressure, entropy or any other physically different quantity. Keep an unsupported equation explicitly unverified.",EquationItemPatch,reference,raw_patch=True)
                    raw_eq,eq,merged=apply_equation_item_patch(raw_eq,patch,bindings)
                    items=merged["after"];history.append(merged)
                except Exception as error:
                    history.append({"repair_error":type(error).__name__,"detail":str(error)[:1000]})
                dump(folder/f"governing-equations-merged-{i+1}.json",raw_eq)
            dump(folder/"governing-equations-item-audit.json",history)
            source_process=source_process.model_copy(update={"governing_equations":eq})
            if eq is not None:dump(folder/"governing-equations.json",eq.model_dump(mode="json"))
        except Exception as error:
            source_process=source_process.model_copy(update={"governing_equations":prior_equations})
            dump(folder/"governing-equations-error.json",{"error":type(error).__name__,"detail":str(error)[:1000],"prior_contract_preserved":prior_equations is not None})
        reviewed=review_equation_quantities(name,source_process.governing_equations,context,reference,plan)
        source_process=source_process.model_copy(update={"governing_equations":reviewed})
        if reviewed is not None:dump(folder/"governing-equations.json",reviewed.model_dump(mode="json"))
        dump(folder/"source-process-with-equations.json",source_process.model_dump(mode="json"))
    text=PHYSICS_BUILD+"\nOriginal source:\n"+context+"\nFunctional blueprint:\n"+plan.model_dump_json()+"\nSpatial graph:\n"+graph.model_dump_json()+"\nLOCKED named anchors:\n"+json.dumps(anchors,ensure_ascii=False)
    text+="\nAnchor namespace aliases (read-only provenance; use canonical IDs, never reintroduce an old colliding name; resolve ambiguous cross-component references from source and owner):\n"+json.dumps(aliases,ensure_ascii=False)
    text+="\nThe original geometry is immutable, but you may explicitly request missing local anchors or justified ownership transfers via proposed_spatial_interfaces. New anchors need stable IDs, component IDs, local coordinates, functional roles and justification. Transfers specify the existing anchor ID, actual owner and correct new owner; code preserves the world point and computes local coordinates. Reference the requested IDs in constraints. Never invent unrequested locked anchor changes. Explicit justified reparent_requests may repair unintended transform inheritance while preserving the assembled rest world pose. No mesh or unrelated transform edits. External reference frames are permitted with justification. The actual assembled rest frames and local bounds are: "+json.dumps(frames,ensure_ascii=False)
    text+="\nSource actor coverage (unmodeled mechanisms are not executable until represented; do not invent IDs):\n"+json.dumps(component_mechanism_coverage(source_process,plan,PAGES),ensure_ascii=False)
    if source_process:text+="\nIndependent source-process requirements (source evidence takes priority; normalized windows are pedagogical mappings):\n"+source_process.model_dump_json()
    if feedback:text+="\nPrevious behavior and evidence to improve:\n"+json.dumps(feedback,ensure_ascii=False)
    text+="\nAvailable measurement bindings (rest capability, not yet measured):\n"+json.dumps(bindings,ensure_ascii=False)
    if motion_seed is not None:text+="\nMOTION ONLY: preserve every existing mesh, transform, parent, attachment, anchor ID, owner and local point. Do not request new spatial interfaces. Repair only source-grounded states, constraints or events within the supplied scope. Disputed review notes are hypotheses: derive the required motion from the original source, never treat a note as certified physics."
    # Repair prompts retain exact source, immutable identities/anchors, rest
    # matrices and bounds, but omit repeated mesh/module bodies. Geometry edits
    # remain forbidden. Initial planning still sees the complete graph.
    compact_parts=[p.model_dump(mode="json",exclude={"shapes","module_code"}) for p in graph.parts]
    repair_context=("Localized physical-behavior repair, not construction. Use exact schema, source and locked anchor inventory. "
        "New interfaces require explicit source justification; never edit meshes or invent coordinates. "
        "Moving guides may be physically legitimate: only correct source-inconsistent frames. "
        "A linear slider needs the correct source-supported guide reference; the rotating driver remains distinct. "
        "A rigid connector must measure its actual external attachment points, not both of its own endpoints. "
        "Preserve rigid lengths, existing valid mechanisms and unrelated actors.\nSource:\n"+context+
        "\nBlueprint:\n"+plan.model_dump_json()+"\nLocked part metadata:\n"+json.dumps(compact_parts,ensure_ascii=False,separators=(",",":"))+
        "\nLocked canonical anchors:\n"+json.dumps(anchors,ensure_ascii=False,separators=(",",":"))+
        "\nAlias provenance:\n"+json.dumps(aliases,ensure_ascii=False,separators=(",",":"))+
        "\nAssembled rest frames and bounds:\n"+json.dumps(frames,ensure_ascii=False,separators=(",",":"))+
        "\nMeasurement bindings:\n"+json.dumps(bindings,ensure_ascii=False,separators=(",",":"))+
        "\nSource contract:\n"+(source_process.model_dump_json() if source_process else "unavailable")+
        ("\nMotion-only: no spatial interface changes, reparenting or new anchors." if motion_seed is not None else ""))
    report.setdefault("repair_prompt_context",{})[name]={"initial_context_utf8_bytes":len(text.encode()),
        "compact_context_utf8_bytes":len(repair_context.encode()),"mesh_bodies_omitted":True}
    attempt_log=[]
    report.setdefault("physics_repair",{})[name]=attempt_log
    parents={p.id:p.parent_id for p in graph.parts}
    components=list(parents)
    initial_stage=name+"-physics-planner"
    mechanism_plan=None;mechanism_report=None
    declarative=os.getenv("DECLIC_DECLARATIVE_MECHANISMS")=="1" and motion_seed is None
    mechanism_context=("Describe the physical relationships shown by the source, not runtime instructions. "
        "A pin_joint or revolute_joint is a PASSIVE undirected connection between two canonical anchors on DISTINCT bodies. Never give a passive joint an angle state, pivot command or actuator. Revolute joints additionally state the source-supported world-space rest axis; only planar point-network hinge kinematics are supported. "
        "Declare each physical joint ONCE, even when shared by two passive members. Do not fill passive_rigid_body_ids: the compiler derives body roles, one rigid pose writer and coupled groups from actual joints, guides, hierarchy and actuators. "
        "A prismatic_slider is only a physical guide and moving anchor; when actively driven, add ONE separate linear_actuator referencing that slider, with a continuous signed scene-length displacement expression and either assembled_rest or guide_origin reference. Never add a second transform writer for the same slider. "
        "Only a rotary_actuator prescribes an angle state, local axis, degrees or radians per state unit and radian offset; the supported rotary actuator pivot is the component-local origin. A passive pin may be anywhere on its body. "
        "Choose a single unwrapped state domain covering the complete source-defined sequence, not a repeating state that loses cycle-stage identity. Derive cumulative travel from the number of source-defined motion stages where justified; distinguish source measurements from illustrative parameters. "
        "Use source-supported planes only where the mechanism is planar. Do not write loop_group, execution_order, projection_seed, raw transform writers or guessed local endpoints. "
        "Preserve physical dimensions and shared source clock. Use explicit governing equations only for executable scalar RHS expressions of declared inputs, without assignment syntax. Preserve matrix/vector equations and symbolic conditions in equation_annotations with exact text and source_note; these are not executable or verified. Do not invent scalar equations to satisfy a symbolic contract. "
        "Continuous stage motion is a return-to-rest pulse; for source-required dwell or other motion profiles use an explicit continuous prescribed_motion expression. "
        "Visual indicators are illustration only, not the movement of solids. Transport requires a real marker and distinct canonical waypoints. "
        "Use a named canonical bearing or pin at the actual assembled joint point. A bare exact component ID means its local origin, not an arbitrary contact or a bearing elsewhere on that body. Request any missing physical interface or independent reference frame explicitly with source justification; never edit meshes or fabricate coordinates. "
        "Source and geometry:\n"+repair_context)
    if feedback:mechanism_context+="\nPrior measured evidence:\n"+json.dumps(feedback,ensure_ascii=False)
    if declarative:
        label=initial_stage+"-declaration"
        spans=measured_span_inventory(graph,frames)
        dump(OUT/(label+"-measured-spans.json"),spans)
        mechanism_context+="\nMeasured same-body anchor spans (scene_length, not SI; select only source-justified quantities):\n"+json.dumps(spans,ensure_ascii=False)+"\nDo not guess unbound formula symbols. For a rigid child already attached to an actuated parent chain, use inherited motion unless the source explicitly requires independent relative movement. Avoid duplicate rotation commands."
        authored=ask(label,mechanism_context,MechanismGraph,reference,raw_patch=True)
        if UNIFIED:
            from app.unified_live_pipeline import build_unified_lesson,summarize_inspection
            from scripts.studio3d_rest_inspection import inspect_assembled_world
            lesson,solved=build_unified_lesson(plan,graph,authored,frames,semantic=True)
            dump(folder/"unified-solver-report.json",solved)
            dump(folder/"lesson.json",lesson);dump(OUT/"selected-lesson.json",lesson)
            observed=inspect_assembled_world(lesson["world_code"],causal=True,inspection_only=True,unified_behavior=lesson["unified_behavior"])
            dump(folder/"unified-browser-inspection.json",observed)
            status=summarize_inspection(observed,meaningful=True,report=solved)
            report["compile_only"]=status;dump(OUT/"compile-only-result.json",status);save()
            if status["status"]!="compiled_and_sampled":raise RuntimeError("Incomplete unified browser evidence")
            raise SystemExit(0)
        candidate_raw,normalization=normalize_declaration(authored,graph,frames,source_process)
        dump(OUT/(label+"-normalization.json"),normalization)
        dump(OUT/(label+"-normalized.json"),candidate_raw)
        audit=full_audit(candidate_raw,graph,frames,source_process)
        dump(OUT/(label+"-preflight.json"),audit)
        # Bounded localized transactions. Preserve the raw authored candidate
        # and every rejected patch; no silent whole-graph regeneration.
        for attempt in range(2):
            if not audit["error_count"] and not audit["review_count"]:break
            scope=repair_scope(candidate_raw,audit,graph)
            rel_ids=set(scope["implicated_relationship_ids"]);eq_ids=set(scope["implicated_equation_ids"])
            if not (rel_ids or eq_ids or scope["implicated_state_ids"] or scope["allowed_additions"] or scope["allowed_spatial_owner_ids"]):break
            stage=label+f"-scoped-repair-{attempt+1}"
            payload={"scope":scope,"implicated_relationships":[r for r in candidate_raw.get("relationships",[]) if r.get("id") in rel_ids],
                "implicated_equations":[r for r in candidate_raw.get("governing_equations",[]) if r.get("id") in eq_ids],
                "state_variables":candidate_raw.get("state_variables",[]),"measured_spans":audit["measured_spans"],"interface_projection":audit["interface_projection"],"findings":audit["findings"]}
            request=("Return ONLY DeclarationRepairPatch operations addressing the exact scoped IDs and measured evidence. Partial field updates merge onto existing items; omit unaffected fields. If an implicated governing equation contains non-executable symbolic syntax, use equation_reclassifications with id, kind symbolic_equation or singularity_condition, exact original expression text and source_note; do not bind its symbols as if they were scalar states. Static anchor spans supply only positive lengths, never velocity, angular rate or point identity. Use measured_equation_bindings to explicitly select same-body anchor pairs for unresolved symbols, label scene_length (or scene_length_squared for area) rather than SI metres. If a span is missing, include new_anchors with exact same-body local endpoint coordinates from measured frames and explicit justification in the SAME patch: these requests are reconciled before measurement. Do not select two anchors on different moving bodies. Keep existing geometry intact; use actual joint centers rather than nominal mesh size. A trajectory inherited through an attached moving chain does not need a separate transport writer. Remove a redundant pose writer only through redundant_writer_removals with a source-based justification and preserve its remaining driver. Do not rewrite unrelated relationships or shared state clocks. Preserve joint identity; do not move named anchors to hide measured separation. If rest geometry needs a physical correction, retain the measured discrepancy for the geometry stage. Respect the source action windows; use supported continuous math expressions. Explicitly request only source-justified missing interfaces.\n"+json.dumps(payload,ensure_ascii=False)+"\nSource and canonical geometry context:\n"+repair_context)
            try:
                patch=ask(stage,request,DeclarationRepairPatch,reference,raw_patch=True)
                candidate_raw,audit,receipt=repair_transaction(candidate_raw,patch,scope,graph,frames,source_process,audit)
            except ValueError as exc:
                receipt={"committed":False,"rollback_reason":str(exc)}
            dump(OUT/(stage+"-transaction.json"),receipt)
            dump(OUT/(stage+"-preflight.json"),audit)
            dump(OUT/(stage+"-candidate.json"),candidate_raw)
        if audit["error_count"]:
            dump(OUT/(label+"-compiler-error.json"),{"error":json.dumps(audit,ensure_ascii=False)})
            raise ValueError(json.dumps(audit,ensure_ascii=False))
        candidate_declaration=MechanismGraph.model_validate(candidate_raw)
        proposal,_,candidate_report=compile_mechanism(candidate_declaration,graph,frames)
        candidate_report["declarative_preflight"]=audit
        mechanism_plan=candidate_declaration;mechanism_report=candidate_report
        dump(OUT/(label+"-compiler-report.json"),candidate_report)
        dump(folder/"initial-mechanism-declaration.json",mechanism_plan.model_dump(mode="json"))
        raw=proposal.model_dump(mode="json")
        dump(OUT/(initial_stage+"-compiled-behavior.json"),raw)
        report.setdefault("mechanism_compiler",{})[name]={"enabled":True,"initial_stage":label,"fallback":False,"unresolved_review_findings":audit["review_count"]}
    elif motion_seed is None:
        try:
            ask(initial_stage,text,BehaviorProposal,reference)
        except ValidationError:
            # The raw JSON is deliberately retained before Pydantic validation.
            pass
        raw=json.loads((OUT/(initial_stage+"-raw.json")).read_text())
    else:
        raw=BehaviorProposal.model_validate(motion_seed.model_dump(mode="json")).model_dump(mode="json")
        dump(folder/"frozen-behavior-seed.json",raw)
        dump(folder/"frozen-graph.json",graph.model_dump(mode="json"))
    if not isinstance(raw,dict):raise ValueError("Behavior proposal must be a JSON object")
    raw,alias_resolution=normalize_behavior_anchor_refs(raw,aliases)
    dump(folder/"initial-behavior-anchor-alias-resolution.json",alias_resolution)
    raw,pin_normalizations=normalize_pin_observations(raw,anchors)
    dump(folder/"initial-coincident-joint-normalization.json",pin_normalizations)
    report.setdefault("coincident_joint_normalization",{})[name]=pin_normalizations
    save()
    required_pins=pin_ids(raw)
    patch_instruction="Coincident pins: fixed_distance distance 0, observe mode measures closure after all writers. move_target translates only B to A, with B owned by target. Never use two competing translations for one rigid link. For two distinct local pins use their actual local coordinates in a nonzero rigid bridge between external anchors, where source-supported. Retain closure observations and check parent inheritance. Return only localized BehaviorPatchProposal operations keyed by existing IDs (telemetry uses zero-based indices). Include full valid items for requested edits, not the whole behavior. For a diagnosed wrong primitive collection, atomically pair remove_constraint_ids with upsert_events, remove_event_ids with upsert_constraints, remove_state_ids with upsert_derived_state_variables, or remove_derived_state_ids with upsert_state_variables. Preserve target component and include source-grounded justification; remove only explicitly diagnosed IDs. For a different-ID replacement, include replacement_ids mapping old ID to new ID and the paired valid upsert. If omitted, only mutually unique same-target diagnosed mechanism matches can be inferred. For conflicting_channel_writers use one source-grounded writer per overlapping channel; to remove a redundant writer explicitly list its removal ID and consolidate_into mapping to the unchanged existing implicated writer ID, preserving all channels and typed references. Do not delete rigid/bridge constraints. Prefer same ID if readers refer to it. Bare removals and replacements invalidating existing typed references are rejected. Do not change locked readers. Use events only for intended appearance/disappearance or transient indicators; mechanical opening, closing and contraction require meaningful rotation, translation or spatial_expression deformation, never hiding a solid component. Unrelated existing items are immutable. Do not remove intended motion, shorten physical dimensions arbitrarily, make rigid links elastic, or change geometry. New physical items require a source-grounded justification. Explicitly request missing interfaces and update their references. Use the exact diagnostic scope; unrelated edits are rejected individually. For ownership_repair_guidance, examine the actual upstream writer candidates and prospective transfer coordinates. Transfer only a physically valid joint; if it is on-axis or misplaced, create a source-justified distinct off-axis driver interface and update its readers. Do not merely delete an inferred or explicit dependency to hide the problem. A stationary constrained target with varying upstream state requires investigation even if its joint residual is zero. Preserve legitimate supports, observe-only constraints and dwell. For negligible_motion_propagation or low_guide_axis_projection inspect the actual local/world axes, initial orientation, relative guide/driver motion and link projection. Correct implicated upstream driver orientation only where source and geometry support it. For source-process contradictions, repair the implicated state domain, rotation ratio, event timing or observable effect without inventing missing source stages. Static rotation deficits are local commanded-span evidence, not measured motion. For hierarchy_induced_cycle use the exact listed component and source-justified new independent parent via reparent_requests; preserve valid constraints and rest pose. Optional unresolvable telemetry is quarantined, not a reason to stop physical simulation. Correct suspected normalized interval coordinates by explicitly choosing the source-appropriate coordinate_space, not blindly rescaling narrow physical events. Correct negligible_stage_motion and stage_direction_mismatch by checking the specific stage trajectory and documented coordinate reference; preserve other stages. A short pulse is not required to remain active throughout a whole stage."
    from app.behavior_reference_graph import reference_graph,transaction_scope,binding_delta,action_mapping,infer_coupled_groups,physics_snapshot
    from app.behavior_patch import apply_atomic_patch
    last_transaction_failure=None
    def patch_once(stage,scope,evidence):
        nonlocal raw,last_transaction_failure,mechanism_plan,mechanism_report
        if mechanism_plan is not None and scope["stage"]=="physical":
            # Repair source relationships, not emitted execution primitives.
            before=physics_snapshot(raw,graph,frames)
            implicated={i for ids in scope.get("ids",{}).values() for i in ids}
            allowed=[r for r,ids in mechanism_report["relationship_to_runtime"].items() if implicated&set(ids)]
            request=mechanism_context+"\nReturn the complete corrected declaration, preserving every relationship/state outside the indicated repair scope and retaining individual joint IDs. Resolve coupled joint relationships together.\n"+json.dumps({"editable_relationship_ids":allowed,"scope":scope,"current_declaration":mechanism_plan.model_dump(mode="json"),"evidence":evidence},ensure_ascii=False)
            candidate_declaration=ask(stage+"-declaration",request,MechanismGraph,reference)
            audit=full_audit(candidate_declaration.model_dump(mode="json"),graph,frames,source_process)
            dump(OUT/(stage+"-declaration-preflight.json"),audit)
            if audit["error_count"]:
                attempt_log.append({"stage":stage,"mechanism_transaction_committed":False,"preflight_errors":audit["error_count"]});save()
                return
            preservation=scoped_declaration_change(mechanism_plan,candidate_declaration,mechanism_report,scope)
            proposal,_,candidate_report=compile_mechanism(candidate_declaration,graph,frames)
            candidate_report["declarative_preflight"]=audit
            proposed=proposal.model_dump(mode="json")
            after=physics_snapshot(proposed,graph,frames)
            delta=binding_delta(before["typed_reference_graph"],after["typed_reference_graph"],before,after)
            dump(OUT/(stage+"-mechanism-transaction.json"),{"preservation":preservation,"binding_delta":delta,"compiler":candidate_report})
            if delta["committed"]:
                raw=proposed;mechanism_plan=candidate_declaration;mechanism_report=candidate_report
            attempt_log.append({"stage":stage,"mechanism_transaction_committed":delta["committed"]});save()
            return
        before_transaction=raw
        preflight=None
        before_physics=None
        removal_rollback=False
        if scope["stage"]=="physical":
            before_physics=physics_snapshot(raw,graph,frames)
            preflight=before_physics["typed_reference_graph"]
            scope=transaction_scope(scope,raw,preflight)
            scope["physical_action_mapping"]=action_mapping(raw,source_process,PAGES)
            for row in scope["physical_action_mapping"]:
                if row["event_id"] not in scope["ids"]["events"]:scope["ids"]["events"].append(row["event_id"])
        if motion_seed is not None:scope={**scope,"interfaces":False,"reparent_component_ids":[]}
        def merge_response(label,request,active_scope):
            nonlocal raw,removal_rollback,last_transaction_failure
            unvalidated=ask(label,request,BehaviorPatchProposal,reference,raw_patch=True)
            patch,invalid=parse_lenient_patch(unvalidated,frames)
            dump(OUT/(label+".json"),patch.model_dump(mode="json"))
            raw,patch_audit=apply_atomic_patch(raw,patch,active_scope,invalid)
            if not patch_audit["atomic_replacement_transaction"]["committed"]:
                removal_rollback=True
                last_transaction_failure=patch_audit["atomic_replacement_transaction"]
            raw,alias_resolution=normalize_behavior_anchor_refs(raw,aliases)
            patch_audit["anchor_alias_resolution"]=alias_resolution
            patch_audit["validation_rejected"]=invalid
            dump(OUT/(label+"-patch-audit.json"),patch_audit)
            dump(OUT/(label+"-merged-raw.json"),raw)
            attempt_log.append({"stage":label,"patch_audit":patch_audit});save()
            return invalid
        examples=primitive_repair_examples(scope)
        template_note="\nSchema-validated illustrative primitive templates (replace every example ID, dimension, phase and axis with source-supported values and existing IDs; not prescriptions):\n"+json.dumps(examples,ensure_ascii=False) if examples else ""
        request=repair_context+"\n"+patch_instruction+"\nFor source-coupled rigid loops, use an explicit shared loop_group ID on each participating rigid two_anchor_connection and on guided_translation with mode closed_loop (guide_origin, guide_axis, guide_space, target_anchor_id, loop_group, optional seed_displacement; never independent state_var_id or link_length). Each rigid bridge must reference two distinct external owners, neither on the bridge itself. Supply actual target-local endpoints. The deterministic solver derives rigid distances from the assembled geometry and solves the group after upstream driver transforms. For planar mechanisms supply a source-supported world-space plane_normal on a group bridge; only endpoint-equivalent interfaces are supported in this solver. Do not force unsupported 3D rotational degrees of freedom into this approximation. Preserve source phase ranges, branch/initial pose and meaningful dimensions; solve reports are not scientific validation. For a source-supported continuous interval motion with return to rest, use numeric custom_property or state_dependent_activation easing smoothstep_pulse over a positive-duration interval, or an explicit source-derived continuous expression for a different motion profile. Never substitute visibility toggling for a moving solid."+template_note+"\nCanonical joint geometry:\n"+json.dumps(pin_geometry_guidance(raw,anchors,frames),ensure_ascii=False)+"\nRepair scope:\n"+json.dumps(scope,ensure_ascii=False)+"\nCurrent raw behavior:\n"+json.dumps(raw,ensure_ascii=False)+"\nExact diagnostics:\n"+json.dumps(evidence,ensure_ascii=False)
        if last_transaction_failure is not None:
            request+="\nPrevious transaction rolled back; repair the complete implicated operation, including explicit replacement_ids or a valid source-grounded same-ID correction. Never leave rejected removals with new writers.\n"+json.dumps(last_transaction_failure,ensure_ascii=False)
        invalid=merge_response(stage,request,scope)
        if invalid and not removal_rollback:
            narrow=retry_scope(scope,invalid)
            rejected=[x for x in invalid if [x["group"],x["id"]] in narrow["retry_items"]]
            if rejected:
                label=stage+"-item-retry"
                retry_prompt=template_note+"\nCorrect ONLY the rejected operations listed below. Return full valid items in BehaviorPatchProposal format. Do not repeat accepted siblings or unrelated IDs. Preserve their previously valid dependencies, functional roles and physical lengths. Inspect the supplied target-local rest frames; never infer exact joints from bounds alone. If an item cannot be repaired safely, omit it and explain why in justification.\n"+json.dumps({"retry_items":rejected,"scope":narrow},ensure_ascii=False)
                # Keep accepted siblings even if the targeted retry fails.
                try:
                    merge_response(label,retry_prompt,narrow)
                except (ValueError,httpx.HTTPError) as error:
                    attempt_log.append({"stage":label,"error":type(error).__name__,"accepted_siblings_retained":True});save()
        if preflight is not None and not removal_rollback:
            try:
                after_physics=physics_snapshot(raw,graph,frames)
            except ValueError as error:
                raw=before_transaction
                last_transaction_failure={"committed":False,"reason":"invalid_transaction_schema","error":str(error)[:2000]}
                dump(OUT/(stage+"-binding-transaction-final.json"),last_transaction_failure)
                return
            delta=binding_delta(preflight,after_physics["typed_reference_graph"],before_physics,after_physics)
            dump(OUT/(stage+"-binding-transaction-initial.json"),delta)
            if delta["introduced"]:
                # One focused closure repair, not a blind new full-plan attempt.
                graph_after=after_physics["typed_reference_graph"]
                narrow=transaction_scope(scope,raw,{**graph_after,"unresolved":delta["introduced"]})
                implicated={(x["collection"],x["id"]) for g in narrow["typed_reference_repair_clusters"] for x in g["actors"]}
                narrow["ids"]={g:[i for i in ids if (g,i) in implicated] for g,ids in narrow["ids"].items()}
                narrow["allow_new"]=["constraints","events","state_variables","derived_state_variables"]
                try:
                    merge_response(stage+"-reference-closure",repair_context+"\\nResolve only the introduced dangling typed references in this transaction. Include all required source-supported spatial interfaces with their canonical owner and local coordinates in the same patch. Do not delete unrelated motion or invent anchors.\\n"+json.dumps({"scope":narrow,"delta":delta,"current":raw},ensure_ascii=False),narrow)
                except (ValueError,httpx.HTTPError) as error:
                    attempt_log.append({"stage":stage+"-reference-closure","error":str(error)});save()
            try:
                final_physics=physics_snapshot(raw,graph,frames)
                final_delta=binding_delta(preflight,final_physics["typed_reference_graph"],before_physics,final_physics)
            except ValueError as error:
                final_delta={"committed":False,"reason":"invalid_transaction_schema","error":str(error)[:2000]}
            committed=final_delta["committed"] and not removal_rollback
            dump(OUT/(stage+"-binding-transaction-final.json"),{**final_delta,"committed":committed})
            if not committed:
                raw=before_transaction
                last_transaction_failure=final_delta
            else:last_transaction_failure=None
        elif removal_rollback:
            raw=before_transaction
            dump(OUT/(stage+"-binding-transaction-final.json"),{"committed":False,"reason":"atomic_replacement_rollback","diagnostics":last_transaction_failure})
    # Phase 1: complete only invalid schema items; valid siblings cannot change.
    for i in range(3):
        try:
            proposal=BehaviorProposal.model_validate(raw);break
        except ValidationError as error:
            errors=error.errors(include_url=False,include_context=False,include_input=False)
            dump(OUT/(name+f"-schema-diagnostics-{i}.json"),errors)
            if i==2:raise
            patch_once(name+f"-schema-patch-{i+1}",schema_scope(raw,errors),errors)
    selected=None
    evaluated=[];required_rigid=rigid_ids(raw)
    # Phase 2: collect ALL static diagnostics even if compilation fails.
    # A compiled candidate is retained if a subsequent repair cannot compile.
    for i in range(3):
        stage=name+f"-physical-candidate-{i+1}"
        raw,normalizations=normalize_telemetry(raw,components)
        dump(OUT/(stage+"-telemetry-normalization.json"),normalizations)
        dump(OUT/(stage+"-merged-raw.json"),raw)
        proposal=BehaviorProposal.model_validate(raw)
        candidate_graph,candidate,reconciliation=reconcile(graph,proposal,frames)
        if motion_seed is not None and candidate_graph.model_dump(mode="json")!=graph.model_dump(mode="json"):raise ValueError("Frozen motion-only graph changed")
        candidate_frames=frames
        if any(r["operation"]=="reparent" and r["applied"] for r in reconciliation["requests"]):
            try:
                measured=assembled_rest_frames(plan,candidate_graph,stage+"-reparent-verification")
                verification=verify_rest_frames(frames,measured)
            except Exception as exc:
                verification={"all_preserved":False,"error":type(exc).__name__,"detail":str(exc)[:500]}
            dump(OUT/(stage+"-reparent-verification.json"),verification)
            if verification["all_preserved"]:
                candidate_frames=measured
                reconciliation["reparent_rest_verification"]=verification
            else:
                rejected=[{**r,"applied":False,"status":"renderer_verification_failed"} for r in reconciliation["requests"] if r["operation"]=="reparent"]
                fallback=proposal.model_copy(update={"proposed_spatial_interfaces":proposal.proposed_spatial_interfaces.model_copy(update={"reparent_requests":[]})})
                candidate_graph,candidate,reconciliation=reconcile(graph,fallback,frames)
                reconciliation["requests"].extend(rejected)
                reconciliation["unapplied"]+=len(rejected);reconciliation["requires_review"]=True
                reconciliation["reparent_rest_verification"]=verification
        candidate_parents={p.id:p.parent_id for p in candidate_graph.parts}
        dump(OUT/(stage+"-anchor-reconciliation.json"),reconciliation)
        dump(OUT/(stage+"-reconciled-construction.json"),candidate_graph.model_dump(mode="json"))
        # Only promote exact, measured link-projection matches. Preserve the AI raw plan and archive derived IR separately.
        normalized,couplings=infer_coupled_groups(candidate.model_dump(mode="json"),candidate_frames,candidate_parents)
        if couplings:candidate=PhysicalBehaviorModel.model_validate(normalized)
        dump(OUT/(stage+"-inferred-couplings.json"),couplings)
        d=behavior_diagnostics(candidate,components,candidate_parents)
        inference=d["dependency_inference"]
        dump(OUT/(stage+"-dependencies.json"),inference)
        endpoint=endpoint_audit(candidate.model_dump(mode="json"),candidate_frames)
        data=candidate.model_dump(mode="json")
        guidance=ownership_repair_guidance(data,inference,candidate_frames,candidate_parents)
        static_checks=static_rotation_checks(source_process,data,PAGES)
        dump(OUT/(stage+"-static-source-contract.json"),static_checks)
        dump(OUT/(stage+"-ownership-repair-guidance.json"),guidance)
        # Structural blockers remain visible even if sampling cannot run.
        causal=summarize_causal(data,[],inference["inferred_edges"],dependency_inference=inference)
        causal["measurement_errors"]=[]
        process_frames=[]
        compilation_error=None
        try:
            compile_bound_behavior(candidate,candidate_graph)
        except ValueError as error:compilation_error=str(error)
        if compilation_error is None:
            try:
                causal_raw=assembled_rest_frames(plan,candidate_graph,stage,candidate)
                process_frames=causal_raw["frames"]
                causal=summarize_causal(candidate.model_dump(mode="json"),causal_raw["frames"],inference["inferred_edges"],causal_raw["probes"],dependency_inference=inference)
                causal["measurement_errors"]=causal_raw["errors"]
                causal["unprobed_state_ids"]=causal_raw["unprobed_state_ids"]
                causal["unprobed_event_ids"]=causal_raw["unprobed_event_ids"]
                endpoint["sampled"]=dynamic_audit(candidate.model_dump(mode="json"),causal_raw["frames"])
            except (RuntimeError,ValueError) as error:causal["measurement_errors"]=[str(error)]
        coverage=evaluate_process(source_process,data,process_frames,causal,PAGES,source_review=report.get("source_contract_review"),semantic_review=True,plan=plan,strict_deformation=True)
        guide_rows,guide_flags=moving_guide_reference_audit(data,process_frames,coverage.get("checks",[]))
        causal["guide_reference_audit"]=guide_rows
        causal["diagnostics"].extend(guide_flags)
        dump(OUT/(stage+"-guide-reference-audit.json"),{"observations":guide_rows,"diagnostics":guide_flags})
        joint_geometry=pin_geometry_guidance(data,data.get("anchors",[]),candidate_frames)
        joint_audit=pin_sample_audit(data,process_frames,joint_geometry)
        causal["coincident_joint_audit"]=joint_audit
        causal["diagnostics"].extend(joint_audit["diagnostics"])
        dump(OUT/(stage+"-coincident-joints.json"),{"geometry":joint_geometry,**joint_audit})
        coverage["static_rotation_checks"]=static_checks
        eq=audit_equations(source_process.governing_equations if source_process else None,data,process_frames,PAGES,candidate_frames)
        coverage["equation_audit"]=eq
        dump(OUT/(stage+"-measured-equation-bindings.json"),measurement_binding_inventory(candidate_frames,data.get("anchors",[]),data,process_frames))
        if eq["status"]=="contradicted":coverage["behavioral_status"]="incorrect"
        elif eq["status"] in ("unavailable","unverifiable") and coverage["behavioral_status"]!="incorrect":coverage["behavioral_status"]="unverifiable"
        dump(OUT/(stage+"-equation-audit.json"),eq)
        causal["source_stage_coverage"]=coverage["behavioral_status"]
        dump(OUT/(stage+"-source-process-coverage.json"),coverage)
        dump(OUT/(stage+"-causal-propagation.json"),causal)
        dump(OUT/(stage+"-endpoint-consistency.json"),endpoint)
        evidence={"compilation_error":compilation_error,"unresolved_bindings":d["unresolved_bindings"],"executable_physics_errors":d["executable_physics_errors"],"telemetry_binding_warnings":d["telemetry_binding_warnings"],"dependency_error":d["dependency_error"],"dependency_inference":inference,"anchor_reconciliation":reconciliation,"telemetry_normalization":normalizations,"ownership_repair_guidance":guidance,"endpoint_consistency":endpoint,"causal_propagation":{"diagnostics":causal["diagnostics"],"anchor_excursion":causal.get("anchor_excursion"),"component_excursion":causal.get("component_excursion"),"state_paths":causal.get("state_paths"),"meaningful_motion":causal.get("meaningful_motion")},"source_process_coverage":coverage,"event_intervals":d["event_intervals"],"event_coordinate_diagnostics":d["event_coordinate_diagnostics"]}
        evidence["typed_reference_graph"]=d["typed_reference_graph"]
        evidence["physical_action_mapping"]=action_mapping(data,source_process,PAGES)
        evidence["rigid_joint_repair_guidance"]=rigid_joint_repair_guidance(data,endpoint,inference)
        evidence["coincident_joint_audit"]={"geometry":joint_geometry,**joint_audit}
        if aliases:
            _,alias_diagnostics=normalize_behavior_anchor_refs(raw,aliases)
            evidence["anchor_alias_resolution"]=alias_diagnostics
        dump(OUT/(stage+"-diagnostics.json"),evidence)
        needs_repair=bool(compilation_error or inference["requires_repair"] or reconciliation["requires_review"] or causal["diagnostics"] or endpoint["diagnostics"] or endpoint.get("sampled",{}).get("diagnostics",[]) or any(e["status"]!="reachable" for e in d["event_intervals"]) or d["event_coordinate_diagnostics"] or coverage["behavioral_status"]=="incorrect" or any(x["status"]!="supported_by_samples" and x.get("repairable_by_motion",True) for x in eq["checks"]) or any(r["diagnostics"] for r in coverage.get("semantic_mechanism_checks",[])) or any(x["status"]=="contradicted" for x in static_checks) or evidence["physical_action_mapping"])
        if motion_seed is not None and (coverage["behavioral_status"]=="unverifiable" or coverage.get("component_mechanism_coverage",{}).get("gap_count",0)):needs_repair=True
        attempt_log.append({"stage":stage,"compilation_error":compilation_error,"requires_repair":needs_repair,"preview_available":compilation_error is None})
        save()
        if compilation_error is None:
            score=candidate_score(data,process_frames,causal,endpoint,coverage,evidence,required_rigid,required_pins=required_pins)
            dump(OUT/(stage+"-candidate-score.json"),score)
            dump(OUT/(stage+"-resolved-behavior.json"),data)
            evaluated.append({"stage":stage,"score":score})
            # A candidate with incomplete evidence is still a permissible
            # preview, never a verified physical solution.
            preview=needs_repair or not score["complete_81_phase_scan"] or bool(score["missing_rigid_measurements"] or score["measurement_errors"]) or coverage["behavioral_status"] not in ("sampled_requirements_supported","not_applicable")
            if select_candidate(evaluated)==stage:
                selected=(candidate,candidate_graph,reconciliation,causal,endpoint,stage,preview,coverage)
            if not needs_repair and score["complete_81_phase_scan"] and not score["missing_rigid_measurements"] and not score["measurement_errors"]:break
        if i==2 or evaluate_seed_only:break
        scope=physical_scope(raw,d,endpoint,causal,reconciliation,guidance,coverage,resolved_data=data)
        if motion_seed is not None:scope=motion_only_scope(raw,scope,coverage)
        dump(OUT/(stage+"-rigid-joint-repair-guidance.json"),scope.get("rigid_joint_repair_guidance",[]))
        before_patch=raw
        try:
            patch_once(name+f"-physical-patch-{i+1}",scope,evidence)
            BehaviorProposal.model_validate(raw)
        except (ValueError,ValidationError,httpx.HTTPError) as error:
            raw=before_patch
            attempt_log.append({"stage":name+f"-physical-patch-{i+1}","error":str(error),"retained_prior_raw":True});save()
            if selected is not None:break
            if i==1:raise
    if selected is None:raise ValueError("No compilable behavior candidate after bounded incremental repairs; inspect per-candidate diagnostics")
    behavior,selected_graph,selected_audit,selected_causal,selected_endpoints,selected_stage,preview_only,selected_coverage=selected
    selection={"selected_stage":selected_stage,"candidates":evaluated,"selection_method":"lexicographic_measured_compliance_then_relative_residual","preview_only":preview_only}
    dump(folder/"candidate-selection.json",selection)
    report.setdefault("candidate_selection",{})[name]=selection
    attempt_log.append({"stage":selected_stage,"accepted":True,"preview_only":preview_only})
    dump(OUT/(name+"-physics-final.json"),behavior.model_dump(mode="json"))
    d=behavior_diagnostics(behavior,[p.id for p in selected_graph.parts],{p.id:p.parent_id for p in selected_graph.parts})
    d["spatial_anchor_count"]=len(anchor_inventory(selected_graph))
    dump(folder/"reconciled-construction.json",selected_graph.model_dump(mode="json"))
    dump(folder/"anchor-reconciliation.json",selected_audit)
    dump(folder/"causal-propagation.json",selected_causal)
    dump(folder/"endpoint-consistency.json",selected_endpoints)
    dump(folder/"source-process-coverage.json",selected_coverage)
    report.setdefault("anchor_reconciliation",{})[name]=selected_audit
    d["untargeted_physical_ids"]=sorted({p.id for p in plan.components if p.kind=="physical"}-{c.target_component_id for c in behavior.constraints}-{e.target_component_id for e in behavior.events})
    report.setdefault("physics_planning",{})[name]=d;save()
    compile_bound_behavior(behavior,selected_graph)
    return behavior,selected_graph

def selected_score(name):
    selection=report["candidate_selection"][name]
    return next(x["score"] for x in selection["candidates"] if x["stage"]==selection["selected_stage"])

def try_kinematic_chain(plan,graph,behavior,baseline,context,reference,contract):
    """Separate from motion-only: explicitly unlock only diagnosed interfaces."""
    name="kinematic-chain";folder=OUT/name;folder.mkdir(exist_ok=True)
    audit={"attempted":False,"rendered":False,"selected":False,"baseline_variant":baseline,"scientific_certification":False}
    report["kinematic_chain_repair"]=audit
    try:
        baseline_causal=json.loads((OUT/baseline/"causal-propagation.json").read_text())
        if not any(d.get("code") in ("blocked_by_ownership_inversion","cyclic_anchor_ownership") for d in baseline_causal.get("diagnostics",[])):
            audit["reason"]="No diagnosed ownership inversion";return None
        rest=assembled_rest_frames(plan,graph,name+"-baseline")
        raw=behavior.model_dump(mode="json")
        parents={p.id:p.parent_id for p in graph.parts}
        inference=behavior_diagnostics(behavior,list(parents),parents)["dependency_inference"]
        scope=chain_scope(raw,inference,baseline_causal,rest,parents)
        audit["scope"]=scope
        if not scope["eligible"]:
            audit["reason"]="No grounded independent-driver candidate and stationary follower scope";return None
        audit["attempted"]=True;save()
        patch=ask(name+"-patch","Read the original PDF text and figures. Repair ONLY the diagnosed ownership inversion in the supplied scope. Select an independent driver ONLY from the listed driver_candidates; explain the source page and exact location and why the SAME preserved world joint belongs on this owner. A transfer does not move the rest world point; its new local coordinate is computed by the assembler. If it lies outside the owner's mesh bounds, explicitly state the geometric limitation and whether the source supports this as a schematic interface; do not invent a physical joint. If no justified transfer exists, return no transfers and explain the limitation. Preserve all clocks, link dimensions, rigid endpoints, mesh shapes, unrelated anchors and unrelated constraints. Optional dependency edits can only affect listed constraint IDs; preserve independent upstream drivers and do not hide a genuine cycle. Optional reparent requests can only affect explicitly listed hierarchy-cycle components; rest pose must be preserved. Return KinematicChainPatch, no full graph or arbitrary new anchors.\nSource:\n"+context+"\nBlueprint:\n"+plan.model_dump_json()+"\nScope and measured rest point options:\n"+json.dumps(scope,ensure_ascii=False)+"\nExisting behavior:\n"+json.dumps(raw,ensure_ascii=False),KinematicChainPatch,reference)
        dump(folder/"scoped-patch.json",patch.model_dump(mode="json"))
        candidate_graph,seed,transfer_audit=apply_chain_patch(graph,behavior,patch,scope,rest,PAGES)
        dump(folder/"scoped-transfer-audit.json",transfer_audit)
        audit["transfer_audit"]=transfer_audit
        new_rest=assembled_rest_frames(plan,candidate_graph,name+"-transfer-verification")
        verified=verify_rest_frames(rest,new_rest)
        audit["rest_verification"]=verified
        if not verified["all_preserved"]:raise ValueError("Actual assembled rest pose or local bounds changed")
        # One seed evaluation only: no broad subsequent LLM repair of this candidate.
        repaired,repaired_graph=plan_behavior(name,plan,candidate_graph,context,reference,source_process=contract,motion_seed=seed,evaluate_seed_only=True)
        if repaired_graph.model_dump(mode="json")!=candidate_graph.model_dump(mode="json"):raise ValueError("Scoped transferred graph changed during evaluation")
        # The archived causal scans, including counterfactual probes, are the
        # same isolated runtime used to evaluate the original candidate.
        def measured_frames(variant):
            stage=report["candidate_selection"][variant]["selected_stage"]
            return json.loads((OUT/(stage+"-causal-samples.json")).read_text())["frames"]
        old_coverage=json.loads((OUT/baseline/"source-process-coverage.json").read_text())
        new_coverage=json.loads((folder/"source-process-coverage.json").read_text())
        new_causal=json.loads((folder/"causal-propagation.json").read_text())
        gain=downstream_motion_gain(scope,measured_frames(baseline),measured_frames(name),baseline_causal,new_causal,{t.anchor_id:t.to_component_id for t in patch.transfers})
        decision=select_chain_candidate(selected_score(baseline),selected_score(name),old_coverage,new_coverage,transfer_audit["scope_preserved"],verified["all_preserved"],gain)
        old_interfaces=functional_interface_audit(plan,graph,rest)
        new_interfaces=functional_interface_audit(plan,repaired_graph,new_rest)
        interface_guard=choose_refinement(old_interfaces,new_interfaces)
        audit.update(selection=decision,interface_guard=interface_guard,baseline_score=selected_score(baseline),candidate_score=selected_score(name))
        if interface_guard["refinement_rejected"]:
            decision["reasons"].append("Functional interface regression");decision["selected"]=False
        report["assembly_yield"][name]=assembly_yield(plan,repaired_graph)
        lesson=assemble_payload(plan,repaired_graph,repaired)
        inspect(lesson,name,plan);audit["rendered"]=True
        if decision["selected"]:
            audit["selected"]=True
            return lesson,repaired_graph,repaired
        return None
    except Exception as error:
        audit["error"]=type(error).__name__
        if not isinstance(error,httpx.HTTPStatusError):audit["detail"]=str(error)[:1200]
        return None
    finally:
        dump(OUT/"kinematic-chain-repair-audit.json",audit);save()

def try_rigid_geometry(plan,graph,behavior,baseline,context,reference,contract):
    """One isolated source-reviewed connector-dimension candidate."""
    name="rigid-geometry";folder=OUT/name;folder.mkdir(exist_ok=True)
    audit={"attempted":False,"rendered":False,"selected":False,"baseline_variant":baseline,"scientific_certification":False}
    report["rigid_geometry_repair"]=audit
    try:
        contract_path=OUT/baseline/"source-process-with-equations.json"
        if contract_path.exists():contract=SourceProcess.model_validate_json(contract_path.read_text())
        old_coverage=json.loads((OUT/baseline/"source-process-coverage.json").read_text())
        if contract is None or not any(r["status"]=="supported_by_samples" for r in old_coverage.get("checks",[])):
            audit["reason"]="No measured source-backed baseline to preserve";return None
        endpoint=json.loads((OUT/baseline/"endpoint-consistency.json").read_text())
        rest=assembled_rest_frames(plan,graph,name+"-baseline")
        raw=behavior.model_dump(mode="json");parents={p.id:p.parent_id for p in graph.parts}
        inference=behavior_diagnostics(behavior,list(parents),parents)["dependency_inference"]
        guidance=rigid_joint_repair_guidance(raw,endpoint,inference)
        scope=geometry_repair_scope(graph,behavior,endpoint,rest,guidance)
        audit["scope"]=scope
        if not scope["eligible"]:
            audit["reason"]="No eligible measured rigid connector dimension/endpoint mismatch";return None
        audit["attempted"]=True;save()
        patch=ask(name+"-patch","Read the original PDF pages and the measured rigid-connector evidence. Repair only the listed connector dimensions and bridge-local endpoints, with an explicit page/location and source-grounded justification. The locked length is a schematic simulation length, not a measured source dimension. Preserve the source process, clock, angular travel, guides, other actor motion, anchor owners, all external anchors, hierarchy, component IDs, shape count/order/kinds, rotations, colors and opacity. Change only dimensions and shape offsets of existing connector primitives, plus the two listed bridge-local endpoints. Their transformed span must equal the locked required length, with the same ordered axis, and both endpoints must lie on the intended physical joint geometry. Move a named connector anchor only if the scope explicitly identifies it as coincident with a bridge endpoint; update it to that endpoint. Do not shorten a guide/link length, change a driver, alter constraints other than local endpoints, stretch the link dynamically, modify code, add unrelated shapes or invent exact dimensions from an illustration. Inspect the supplied local/rest world geometry and determine whether an extended schematic connector is physically justified. If the existing shape cannot be corrected within this scope, return no edits with limitations. AABB containment is necessary, not proof of surface contact. Return RigidGeometryPatch.\nSource:\n"+context+"\nBlueprint:\n"+plan.model_dump_json()+"\nLocked source contract:\n"+contract.model_dump_json()+"\nScoped measured evidence:\n"+json.dumps(scope,ensure_ascii=False),RigidGeometryPatch,reference)
        dump(folder/"scoped-patch.json",patch.model_dump(mode="json"))
        candidate_graph,seed,patch_audit=apply_geometry_patch(graph,behavior,patch,scope,PAGES)
        audit["patch_audit"]=patch_audit
        dump(folder/"scoped-dimension-audit.json",patch_audit)
        new_rest=assembled_rest_frames(plan,candidate_graph,name+"-dimension-verification")
        measured_endpoint=endpoint_audit(seed.model_dump(mode="json"),new_rest)
        rest_check=geometry_rest_verification(rest,new_rest,measured_endpoint,scope,patch_audit["edited_component_ids"])
        audit["rest_verification"]=rest_check
        if not rest_check["passed"]:raise ValueError("Reassembled geometry does not preserve rest poses or match the locked dimension")
        repaired,repaired_graph=plan_behavior(name,plan,candidate_graph,context,reference,source_process=contract,motion_seed=seed,evaluate_seed_only=True)
        if repaired_graph.model_dump(mode="json")!=candidate_graph.model_dump(mode="json") or repaired.model_dump(mode="json")!=seed.model_dump(mode="json"):raise ValueError("Frozen candidate changed during evaluation")
        def samples(variant):
            stage=report["candidate_selection"][variant]["selected_stage"]
            return json.loads((OUT/(stage+"-causal-samples.json")).read_text())["frames"]
        before,after=samples(baseline),samples(name)
        motion_check=unchanged_motion(before,after,patch_audit["edited_component_ids"])
        residuals=compare_residuals(raw,repaired.model_dump(mode="json"),before,after)
        coverage=json.loads((folder/"source-process-coverage.json").read_text())
        old_interfaces=functional_interface_audit(plan,graph,rest)
        new_interfaces=functional_interface_audit(plan,repaired_graph,new_rest)
        decision=select_geometry_candidate(selected_score(baseline),selected_score(name),old_coverage,coverage,old_interfaces,new_interfaces,rest_check,motion_check,residuals)
        audit.update(selection=decision,baseline_score=selected_score(baseline),candidate_score=selected_score(name))
        dump(folder/"geometry-selection.json",decision)
        report["assembly_yield"][name]=assembly_yield(plan,repaired_graph)
        lesson=assemble_payload(plan,repaired_graph,repaired)
        inspect(lesson,name,plan);audit["rendered"]=True
        if decision["selected"]:
            audit["selected"]=True;return lesson,repaired_graph,repaired
        return None
    except Exception as error:
        audit["error"]=type(error).__name__
        if not isinstance(error,httpx.HTTPStatusError):audit["detail"]=str(error)[:1200]
        return None
    finally:
        dump(OUT/"rigid-geometry-repair-audit.json",audit);save()

def physics_evidence(name):
    folder=OUT/name
    def load(filename):
        path=folder/filename
        return json.loads(path.read_text()) if path.exists() else None
    return {"planner":load("../"+name+"-physics-final.json"),"summary":load("behavior-summary.json"),"runtime_error":load("runtime-error.json"),"static_diagnostics":report.get("physics_planning",{}).get(name),"anchor_reconciliation":load("anchor-reconciliation.json"),"causal_propagation":load("causal-propagation.json"),"endpoint_consistency":load("endpoint-consistency.json"),"source_process_coverage":load("source-process-coverage.json"),"behavioral_review":load("behavioral-review.json")}

def extract_source_process(plan,context,reference):
    prompt="""Review the original source pages independently BEFORE geometry or behavior generation.
Identify the source-defined physical process: staged, continuous, static, or uncertain.
List every distinct required stage in source order, its page and figure/text location.
For a clearly ordered staged process with N distinct sequential stages, use equal illustrative normalized chapter windows [i/N,(i+1)/N] unless the source supports another mapping; state explicitly in mapping_basis that these are pedagogical windows, not real durations. Do not apply equal windows to concurrent, overlapping, or uncertain stages. If order or mapping is uncertain leave the window null and explain why.
For each stage include observable requirements using component IDs from the functional blueprint. Use position excursion for actual translation, material/deformation/visibility only when intended; an opening solid part is NOT a visibility toggle. When a source specifies signed movement, state expected_direction positive/negative and provide a justified direction_axis, optionally relative to an identified reference component. Use canonical positive axes +X/+Y/+Z, or a non-axis-aligned vector whose dominant absolute component is positive (ties X,Y,Z). The movement sign belongs exclusively in expected_direction; never encode it twice. A world or local coordinate axis is not established merely by an arrow on a source diagram; if the mapping is not justified leave the axis unspecified and explain uncertainty. Use event_observation at_least_once for brief pulses or transitions, throughout only for sustained conditions.
For event requirements state the intended effect explicitly if known. When a rotating component has a source-supported total travel, derive each distinct sequential stage travel in radians with its own source location and explicit/inferred basis where possible. Sum nonoverlapping stages and compare the global requirement. Do not infer rotation from stage count alone. Add full-process rotation travel in radians only when supported by the source or justified inference from the source figure; distinguish inferred from explicit and explain the basis. Do not invent numerical scene lengths or arbitrary thresholds. Distinguish actual physical operation from idealized thermodynamics.
Use event_observation and event_effect only for event_active/event_inactive metrics; omit them for non-event checks. A physical opening or closing needs measured rotation, displacement or deformation, not disappearance. For each requirement record physical_expected as the underlying physical action (not the drawing convention) and illustration_convention separately as the source diagram color, arrow, visibility or symbolic encoding, if present. A caption saying motion is represented by color or an arrow describes illustration, not a substitute for the physical action requested by the user. For deformation use deformation_change (including scale change), for articulation use position_excursion, rotation_travel_rad or deformation_change, for transport use position_excursion with an actual directed path. Do not invent numerical amplitude or require motion during a sustained posture. For each requirement set action_family to the actual source mechanism: deformation, articulation, transport, appearance, translation, rotation or static_condition; distinguish a visual illustration from its underlying physical action. Do not use appearance as a substitute for physical mechanisms requested in the question. Explicitly enumerate source-supported transport mechanisms and their path/marker component IDs; if absent from the blueprint, document that missing mechanism in limitations and use the nearest justified component ID without inventing an ID. Account for every physical blueprint component in actor_dispositions with active/static/uncertain, source page/location, reason and action_families. For active components include compatible physical requirements for each mechanism; independent counterparts need distinct IDs and requirements even if synchronized. Do not invent motion for a static support or enclosure. Enumerate source-required mechanisms absent from the blueprint in unmodeled_mechanisms (source page/location and underlying action). Add observable requirements for each distinct source stage, including sustained states where appropriate. Use unique stage and requirement IDs. A global requirement spans the complete process. Mark ambiguous or non-observable aspects in limitations rather than pretending complete coverage.
Return only SourceProcess."""
    try:
        raw=ask("source-process",prompt+"\n"+context+"\nFunctional blueprint:\n"+plan.model_dump_json(),SourceProcess,reference,raw_patch=True)
        original,items=parse_source_items(raw,physical_contract=True)
        history=[{"initial":items}]
        raw,original,normalized=repair_redundant_actor_static_conditions(raw,physical_contract=True)
        if normalized["accepted"]:
            history.append({"deterministic_actor_normalization":normalized})
            items=normalized["after"]
            dump(OUT/"source-process-normalized.json",raw)
        dump(OUT/"source-process-item-audit.json",history)
        for i in range(2):
            if items["complete"]:break
            try:
                patch=ask("source-process-item-repair-"+str(i+1),"Repair ONLY the listed malformed source items. Return repair_key and the complete corrected item for each requested slot: requirement_edits, stage_edits, actor_edits, mechanism_edits or limitation_edits. For actor action_families use only permitted physical action enums; static posture belongs in status and reason, not an invented action enum. Preserve valid action families. Preserve original stable IDs, source locations and target identities. Valid siblings are locked. For stage header edits the original nested requirements are retained; do not change them. Use exact schema errors. Separate physical_expected from illustration_convention. Use a physical metric compatible with the underlying action family. Mechanical opening is motion/deformation, not visibility; event fields are only for event checks. Do not invent numeric travel.\nSource:\n"+context+"\nBlueprint:\n"+plan.model_dump_json()+"\nMalformed slots:\n"+json.dumps(items["pending"],ensure_ascii=False),SourceProcessPatch,reference,raw_patch=True)
                raw,original,merged=apply_source_item_patch(raw,patch,physical_contract=True)
                items=merged["after"];history.append(merged)
                dump(OUT/("source-process-merged-"+str(i+1)+".json"),raw)
            except Exception as error:
                history.append({"repair_error":type(error).__name__})
            dump(OUT/"source-process-item-audit.json",history)
        report["source_item_repair"]={"complete":items["complete"],"initial_invalid":len(history[0]["initial"]["pending"]),"remaining_invalid":len(items["pending"]),"valid_stage_count":items["valid_stage_count"],"valid_requirement_count":items["valid_requirement_count"]}
        dump(OUT/"source-process.json",original.model_dump(mode="json"))
    except Exception as error:
        report["source_process_error"]=type(error).__name__
        report["source_process_error_detail"]=error.errors(include_url=False,include_context=False,include_input=False) if isinstance(error,ValidationError) else str(error)[:500]
        save();return None
    before=audit_source_contract(original,PAGES)
    if not items["complete"]:
        # Keep partial evidence for planning, but never present it as a complete
        # independent source contract or allow a review to hide missing slots.
        decision={"status":"source_review_unresolved","item_repair_incomplete":True,"remaining_invalid":items["pending"],"initial_audit":before}
        report["source_contract_review"]=decision
        dump(OUT/"source-contract-reconciliation.json",decision)
        dump(OUT/"source-process-selected.json",original.model_dump(mode="json"))
        save();return original
    dump(OUT/"source-contract-initial-audit.json",before)
    if original.kind not in ("staged","continuous"):return original
    def parse_review(stage,raw_review,review_model):
        review,audit=parse_source_review_items(raw_review)
        history=[{"initial":audit}]
        pending=audit["contract_items"]["pending"]
        if pending:
            try:
                patch=ask(stage+"-item-repair","Repair ONLY the listed malformed stage, requirement, actor, unmodeled mechanism or limitation slots using the original source. Preserve IDs, source location and target identities. Return repair_key plus corrected stage, requirement, actor, mechanism or limitation in the corresponding edit collection. Valid siblings are locked. A numeric rotation minimum cannot be assigned to a nonrotation metric. Never invent travel.\nSource:\n"+context+"\nMalformed slots:\n"+json.dumps(pending,ensure_ascii=False),SourceProcessPatch,reference,raw_patch=True,model=review_model)
                merged,_,merge_audit=apply_source_item_patch(raw_review["revised_contract"],patch)
                raw_review={**raw_review,"revised_contract":merged}
                review,audit=parse_source_review_items(raw_review)
                history.append({"merge":merge_audit,"after":audit})
                dump(OUT/(stage+"-merged.json"),raw_review)
            except Exception as error:
                history.append({"repair_error":type(error).__name__,"detail":str(error)[:1000]})
        dump(OUT/(stage+"-item-audit.json"),history)
        return review,audit
    try:
        verified=ask("source-contract-review","Re-read the original source pages and reconstruct each motion stage BEFORE judging the initial contract. Independently derive any numerical travel from the figure/text, with page and source location and explicit/inferred basis. For each rotating component, add justified numeric stage rotation requirements, compare their nonoverlapping sum to global minimum, and explain any change. A lower bound is not exact travel. Do not invent a fixed angle per stage, assume all stages are equal, or infer from stage count alone. Preserve the existing stage IDs and requirement coverage; add missing requirements. Review event pulse versus sustained conditions and coordinate basis for signed motion. Record unresolved questions instead of guessing. Return revised_contract, review_notes and unresolved_questions. Preserve actor_dispositions and unmodeled_mechanisms, and review missing actor coverage independently. This is a source audit, not a geometry or animation review.\n"+context+"\nInitial contract:\n"+original.model_dump_json()+"\nDeterministic audit:\n"+json.dumps(before,ensure_ascii=False),SourceContractReview,reference,raw_patch=True)
        verified,review_items=parse_review("source-contract-review",verified,MODEL)
        selected,decision=reconcile_source_review_items(original,verified,review_items,PAGES)
    except Exception as error:
        selected=original;decision={"status":"source_review_unresolved","initial_audit":before,"error":type(error).__name__,"revision_selected":False}
    decision["review_model"]=MODEL;decision["review_provider"]="gemini"
    dump(OUT/"source-contract-same-model-reconciliation.json",decision)
    if decision["status"]=="source_review_unresolved":
        route={"primary_model":MODEL,"provider":"gemini","requested_model":os.getenv("DECLIC_SOURCE_REVIEW_MODEL",""),"status":"unavailable"}
        try:
            models=[];page_token=None
            with httpx.Client(timeout=httpx.Timeout(20,connect=10),trust_env=False) as client:
                for _ in range(4):
                    params={"pageSize":1000}
                    if page_token:params["pageToken"]=page_token
                    response=client.get("https://generativelanguage.googleapis.com/v1beta/models",headers={"x-goog-api-key":KEY},params=params)
                    route["catalog_http_status"]=response.status_code;response.raise_for_status()
                    catalog=response.json();models.extend(catalog.get("models",[]));page_token=catalog.get("nextPageToken")
                    if not page_token:break
            candidates=select_source_review_models(MODEL,models,route["requested_model"])
            route["candidate_models"]=candidates
            request_prompt="Independently reconstruct the source figure and text before comparing the disputed contract. Derive the motion travel of each sequential stage using source-supported geometry/relationships. Provide numerical stage travel only where supported, cite page and location, sum nonoverlapping minima and reconcile global travel. Do not assume any stage count implies a specific angle. Keep stage IDs and required component/metric coverage. Check every signed movement against canonical positive basis axes (+X,+Y,+Z; oblique dominant coordinate positive) and put the sign in expected_direction. If reference mapping is uncertain, say so rather than guessing. Review brief versus sustained events. Return the complete revised contract with reasoning and unresolved questions.\n"+context+"\nCurrent disputed contract:\n"+selected.model_dump_json()+"\nPrior audit:\n"+json.dumps(decision,ensure_ascii=False)
            attempt_number=0
            def review_request(model):
                nonlocal attempt_number
                attempt_number+=1
                stage="source-contract-cross-model-"+str(attempt_number)
                raw_review=ask(stage,request_prompt,SourceContractReview,reference,model=model,raw_patch=True)
                return parse_review(stage,raw_review,model)
            cross,result=try_source_review_models(candidates,review_request)
            route.update(result)
            if cross is not None:
                alternate=route["selected_model"]
                cross_review,cross_items=cross
                candidate,cross_decision=reconcile_source_review_items(selected,cross_review,cross_items,PAGES)
                cross_decision.update(review_model=alternate,review_provider="gemini",prior_review_model=MODEL)
                dump(OUT/"source-contract-cross-model-reconciliation.json",cross_decision)
                selected,decision=candidate,cross_decision
        except Exception as error:
            route["status"]="request_failed";route["error"]=type(error).__name__
        decision["cross_model_route"]=route
        dump(OUT/"source-review-routing.json",route)
    dump(OUT/"source-contract-reconciliation.json",decision)
    if original.governing_equations is not None:
        selected=selected.model_copy(update={"governing_equations":original.governing_equations})
    dump(OUT/"source-process-selected.json",selected.model_dump(mode="json"))
    report["source_contract_review"]=decision;save()
    return selected

def review_behavior(name,context,reference,render_evidence,source_process,structural="unverified"):
    data=physics_evidence(name)
    coverage=data.get("source_process_coverage") or {"behavioral_status":"unverifiable","checks":[]}
    critic=None
    try:
        critic=ask(name+"-behavioral-critique","Act as an independent behavioral reviewer, not a structural reviewer. Read the source first. Distinguish component presence from actual physical behavior. Review each source-defined process stage, phase windows, direction, meaningful displacement, actual cumulative rotation, actual activation and visible/physical effects. Cite exact requirement IDs, source locations, measured phases, and constraints. Do not claim behavioral matched on zero residual, narration, or a nonzero but negligible displacement. If the source contract is incomplete or a stage cannot be verified, say unverifiable. Check physical effects independently of events and the idealized versus actual process. Structural geometry is reviewed separately. Return BehavioralCritique.\n"+context+"\nIndependent source requirements:\n"+(source_process.model_dump_json() if source_process else "unavailable")+"\nMeasured behavioral evidence:\n"+json.dumps(data,ensure_ascii=False),BehavioralCritique,reference+render_evidence)
    except Exception as error:
        report.setdefault("behavioral_review_errors",{})[name]=type(error).__name__
    combined=combine_review(structural,coverage,critic)
    dump(OUT/name/"behavioral-review.json",combined)
    report.setdefault("behavioral_reviews",{})[name]=combined
    save();return combined

PATCH_BUILD="""Return only missing_parts and auxiliary_pivots using the response schema. Existing graph entries and IDs, their offsets, anchors, module code, labels, motion_code, and narration are READ ONLY. Never repeat an existing ID in the response. Supply a Part for each requested missing ID, preserving that exact ID and setting helper:false. New auxiliary_pivots are optional empty transform groups with new IDs, helper:true, no shapes, module_code, labels or expose. Use the existing scale, coordinate frames, anchor names and physical relationships to attach missing components. Do not create duplicate geometry. Existing motion_code is not changed by this repair. Later visual refinement may correct motion if needed."""
def reconcile_discoveries(name,plan,graph,context,reference):
    audit={"before":assembly_yield(plan,graph),"promoted":[],"passes":[]}
    report.setdefault("discovery_reconciliation",{})[name]=audit
    try:
        graph,classification=classify_spatial_assembly_groups(plan,graph)
        audit["spatial_assembly_classification"]=classification
        dump(OUT/(name+"-assembly-classification.json"),classification)
        dump(OUT/(name+"-classified-graph.json"),graph.model_dump(mode="json"))
        reconciled,entry=reconcile_discovery_items(plan,graph,[d.model_dump(mode="json") for d in graph.discovered_components])
        audit["passes"].append({"method":"constructor_metadata",**entry})
        save()
        for attempt in range(2):
            remaining=entry["remaining_undeclared_ids"]
            if not remaining:break
            extras=[p.model_dump(mode="json") for p in graph.parts if p.id in remaining]
            stage=name+"-discovery-reconciliation-"+str(attempt+1)
            try:
                raw=ask(stage,"Return ONLY discovery metadata for the exact unresolved constructed IDs in the allowlist. Do not propose new or already declared IDs. No geometry changes. Every record needs its exact existing ID, existing system_id, at least one interface to a locked declared component, source_basis and a concrete source-grounded justification. If unsupported, omit it and report incomplete reconciliation; never invent metadata. A functional interface may refer to another requested ID only if that ID can also be promoted.\nAllowed unresolved IDs:\n"+json.dumps(remaining)+"\nConstructed geometry for these IDs only:\n"+json.dumps(extras,ensure_ascii=False)+"\nLocked blueprint (reference only):\n"+reconciled.model_dump_json()+"\nPrior rejected items for the remaining IDs:\n"+json.dumps(entry["rejected_discovery_proposals"],ensure_ascii=False)+"\nSource:\n"+context,DiscoveryPatch,reference,raw_patch=True)
                reconciled,entry=reconcile_discovery_items(reconciled,graph,raw)
                audit["passes"].append({"method":"targeted_metadata_reconciliation","attempt":attempt+1,**entry})
                dump(OUT/(stage+"-merge-audit.json"),entry)
            except Exception as error:
                audit["passes"].append({"method":"targeted_metadata_reconciliation","attempt":attempt+1,"requested_ids":remaining,"error":type(error).__name__})
            dump(OUT/(name+"-discovery-incremental-audit.json"),audit)
            save()
        existing={c.id for c in plan.components}
        audit["promoted"]=[c.model_dump(mode="json") for c in reconciled.components if c.id not in existing]
        audit["after"]=assembly_yield(reconciled,graph)
        audit["remaining_undeclared_ids"]=audit["after"]["undeclared_ids"]
        audit["unmatched_discovery_proposals"]=[r for p in audit["passes"] for r in p.get("unmatched_discovery_proposals",[])]
        dump(OUT/(name+"-reconciled-blueprint.json"),reconciled.model_dump(mode="json"))
        if audit["remaining_undeclared_ids"]:raise ValueError("Unresolved constructed physical IDs after bounded discovery repair: "+", ".join(audit["remaining_undeclared_ids"]))
        return reconciled,graph
    except Exception as error:
        audit["error"]=type(error).__name__
        if not isinstance(error,httpx.HTTPStatusError):audit["detail"]=str(error)[:1200]
        raise
    finally:
        dump(OUT/(name+"-discovery-incremental-audit.json"),audit)
        save()


def repair_coverage(name,plan,graph,context,reference,delta=False):
    audit=report.setdefault("coverage_repairs",{}).setdefault(name,{"before":assembly_yield(plan,graph),"attempts":[]})
    phase="post_reconciliation" if delta else "initial"
    audit.setdefault("passes",[]).append({"phase":phase,"before":assembly_yield(plan,graph)})
    save()
    def request(missing,locked,number):
        stage=name+f"-missing-delta-{number}" if delta else name+"-missing-repair"
        return ask(stage,PATCH_BUILD+"\nRequested missing definitions:\n"+json.dumps([c.model_dump(mode="json") for c in missing],ensure_ascii=False)+"\nLocked existing IDs and complete read-only spatial graph:\n"+locked.model_dump_json()+"\nOriginal reference:\n"+context,MissingPartsPatch,reference,raw_patch=True)
    def archive_attempt(row,current):
        row["phase"]=phase
        audit["attempts"].append(row)
        dump(OUT/(name+f"-{phase}-repair-attempt-{row['attempt']}-audit.json"),row)
        dump(OUT/(name+f"-{phase}-repaired-graph-{row['attempt']}.json"),current.model_dump(mode="json"))
        save()
    graph,_=repair_missing_parts_delta(plan,graph,request,max_attempts=2 if delta else 1,on_attempt=archive_attempt)
    # Existing IDs with no geometry need a geometry-only fill, never a
    # replacement Part. Two bounded attempts; preserve every accepted sibling.
    for i in range(2):
        empty=empty_physical_components(plan,graph)
        if not empty:break
        attempt={"kind":"empty_geometry_fill","requested_ids":[c.id for c in empty]}
        audit["attempts"].append(attempt);save()
        try:
            fill=ask(name+f"-{phase}-empty-geometry-repair-{i+1}","Return geometry_fills only for the listed empty declared physical entries. Each fill contains component_id, shapes and/or arbitrary custom module_code, and a source-grounded justification. Existing transforms, attachments, anchors, labels, narration and all other geometry are locked. Use original source and existing dimensions. For voids, fluid regions or volumes, represent the intended region faithfully (e.g. translucent boundaries or schematic volume when justified), not an opaque solid masquerading as material. Do not add unrelated physical parts or duplicate geometry. If unsupported, omit that fill.\nRequested definitions:\n"+json.dumps([c.model_dump(mode="json") for c in empty],ensure_ascii=False)+"\nLocked graph:\n"+graph.model_dump_json()+"\nOriginal reference:\n"+context,EmptyGeometryPatch,reference)
            graph,merge_audit=merge_empty_geometry(plan,graph,fill)
            attempt["merge_audit"]=merge_audit
            dump(OUT/(name+f"-{phase}-empty-geometry-repair-{i+1}-audit.json"),merge_audit)
            dump(OUT/(name+f"-{phase}-geometry-filled-graph-{i+1}.json"),graph.model_dump(mode="json"))
        except Exception as error:
            attempt["error"]=type(error).__name__
            if not isinstance(error,httpx.HTTPStatusError):attempt["detail"]=str(error)[:1200]
        save()
    audit["after"]=assembly_yield(plan,graph)
    audit["remaining_empty_ids"]=audit["after"]["empty_physical_component_ids"]
    audit["remaining_missing_ids"]=[c.id for c in missing_components(plan,graph)]
    audit["passes"][-1]["after"]=audit["after"]
    dump(OUT/(name+"-coverage-repair-audit.json"),audit)
    save()
    return graph

try:
    context,reference=source_context()
    plan=ask("blueprint","Decompose the requested subject BEFORE geometry or coordinates. Identify recursively organized functional systems, then the necessary physical components and optional grouping assemblies, with stable unique ids, system_id, source_basis and connects_to (IDs of other declared components with functional interfaces). Do not assign spatial parent_id, pivots, coordinates or transforms during planning. Functional connections can form closed loops and do not imply transform inheritance. The list must include every component identified in your omission critique. Ask what makes the object nonfunctional or incomplete if left out; record that critique explicitly and merge missing items into components. Use exact source figures and text first, distinguish standard background knowledge from source claims, and avoid adding irrelevant parts. Give each sub-part requiring its own motion, opening/closing, deformation, contraction, switching, independent functional interface or distinct flow path its own stable component ID, even when counterpart parts act synchronously. Collective assemblies may organize distinct components but must not replace their individual geometry or behavior. For a source-required transport process, include distinct visible transported marker/body components and their route interfaces, not just static containers. Distinguish markers as schematic representations of physical transport. For each physical component give a concise source-derived silhouette_profile describing its outer contour, cross section, significant openings, and spatial interface features when visible. Set geometry_intent to simple_primitive only when the source actually supports that simplification, multi_part for composite contours, curved_profile for nontrivial curved or tapered forms; if unclear use unspecified and explain. Do not write geometry, coordinates or code. All initial component origins must be blueprint; justification may be empty.\n"+context,Blueprint,reference)
    # Provenance is assigned by code, not trusted from the model.
    for c in plan.components:c.origin="blueprint";c.justification=""
    source_process=extract_source_process(plan,context,reference) if PHYSICAL else None
    graph=ask_geometry_graph("construction",BUILD+"\nReference and exact blueprint:\n"+context+"\n"+plan.model_dump_json(),reference,context)
    graph=repair_coverage("original",plan,graph,context,reference)
    plan,graph=reconcile_discoveries("original",plan,graph,context,reference)
    graph=repair_coverage("original",plan,graph,context,reference,delta=True)
    report.setdefault("assembly_yield",{})["original"]=assembly_yield(plan,graph)
    save()
    if UNIFIED:
        from app.unified_semantics import reconcile_references
        plan,graph,receipt=reconcile_references(plan,graph)
        dump(OUT/"reference-reconciliation.json",receipt)
        dump(OUT/"original-reconciled-blueprint.json",plan.model_dump(mode="json"))
    require_component_coverage(plan,graph)
    if PHYSICAL:
        source_process=repair_actor_coverage("original",plan,source_process,context,reference)
        source_process=repair_quantitative_coverage("original",plan,source_process,context,reference)
    original_behavior,graph=plan_behavior("original",plan,graph,context,reference,source_process=source_process) if PHYSICAL else (None,graph)
    if PHYSICAL and (OUT/"original/source-process-with-equations.json").exists():
        source_process=SourceProcess.model_validate_json((OUT/"original/source-process-with-equations.json").read_text())
    original=assemble_payload(plan,graph,original_behavior)
    if COMPILE_ONLY:
        # The selected planner candidate has already run the actual isolated
        # worker with inspectionOnly=True. Preserve that candidate and the
        # exact measured 81-phase data without a separate visual pass.
        selection=report["candidate_selection"]["original"]
        stage=selection["selected_stage"]
        score=next(x["score"] for x in selection["candidates"] if x["stage"]==stage)
        samples=json.loads((OUT/(stage+"-causal-samples.json")).read_text())
        phases=samples["frames"]
        complete=len(phases)==81 and all(abs(x["progress"]-i/80)<1e-6 for i,x in enumerate(phases))
        folder=OUT/"original";dump(folder/"lesson.json",original);dump(folder/"behavior-frames.json",phases)
        dump(OUT/"selected-lesson.json",original)
        status="compiled_and_sampled" if complete and not samples.get("errors") and not score["measurement_errors"] else "incomplete_runtime_evidence"
        report["compile_only"]={"status":status,"selected_stage":stage,"phase_count":len(phases),"score":score,"preview_only":selection["preview_only"],"scientific_certification":False,"rendered":False,"video_recorded":False,"elapsed_seconds":round(time.monotonic()-AUDIT_STARTED,3)}
        dump(OUT/"compile-only-result.json",report["compile_only"]);save()
        if status!="compiled_and_sampled":raise RuntimeError("Incomplete 81-phase compile-only runtime evidence")
        raise SystemExit(0)
    try:
        contact,diag=inspect(original,"original",plan);report["original_rendered"]=True
        dump(OUT/"selected-lesson.json",original)
        report["variant_selection"]={"selected_variant":"original","reason":"Initial rendered candidate; pending refinement review"}
        evidence=[contact]+[OUT/'original'/f'{view}-0.50.png' for view in ('front','side','top','isometric')]
    except Exception as error:
        report["original_rendered"]=False;report["original_render_error"]=str(error)[:1000];diag=[]
        error_image=OUT/"original/runtime-error.png";evidence=[error_image] if error_image.exists() else []
    save()
    physics_context="\nActual declarative behavior, state samples, event firing and residuals:\n"+json.dumps(physics_evidence("original"),ensure_ascii=False) if PHYSICAL else ""
    interface_evidence=report.get("functional_interface_audit",{}).get("original",{})
    physics_context+="\nSource silhouette and geometry complexity audit (do not improve scores by adding decorative meshes; preserve justified simplicity):\n"+json.dumps(report.get("silhouette_geometry_audit",{}).get("original",{}),ensure_ascii=False)
    physics_context+="\nAdvisory functional-interface measurements (review source intent before changing gaps; AABB overlap is not proof of contact):\n"+json.dumps(interface_evidence,ensure_ascii=False)
    if PHYSICAL:
        evidence.extend(sorted((OUT/"original").glob("cutaway-*.png")))
    behavioral_review=review_behavior("original",context,reference,evidence,source_process) if PHYSICAL else None
    fallback_lesson=original
    fallback_variant="original"
    fallback_graph=graph
    fallback_behavior=original_behavior
    if PHYSICAL and report.get("original_rendered"):
        motion_audit={"attempted":False,"selected":False,"scientific_certification":False}
        report["motion_only_repair"]=motion_audit
        try:
            # Re-measure the actual selected graph, including any earlier
            # reconciled anchors, before deciding whether geometry is frozen.
            rest=assembled_rest_frames(plan,graph,"motion-only-eligibility")
            locked_interfaces=functional_interface_audit(plan,graph,rest)
            frozen_yield=assembly_yield(plan,graph)
            motion_audit.update(eligibility_interfaces=locked_interfaces,eligibility_coverage=frozen_yield)
            coverage=json.loads((OUT/"original/source-process-coverage.json").read_text())
            baseline_selection=report["candidate_selection"]["original"]
            baseline_score=next(x["score"] for x in baseline_selection["candidates"] if x["stage"]==baseline_selection["selected_stage"])
            eligibility=motion_repair_eligibility(frozen_yield,locked_interfaces,baseline_selection,coverage)
            eligible=eligibility["eligible"]
            motion_audit.update(eligible=eligible,eligibility_decision=eligibility)
            if eligible:
                motion_audit["attempted"]=True;save()
                locked_graph=graph.model_copy(deep=True)
                frozen_contract=SourceProcess.model_validate_json((OUT/"original/source-process-with-equations.json").read_text()) if (OUT/"original/source-process-with-equations.json").exists() else source_process
                motion_behavior,motion_graph=plan_behavior("motion-only",plan,locked_graph,context,reference,feedback={"original":physics_evidence("original"),"source_review":report.get("source_contract_review"),"independent_behavioral_review":behavioral_review},source_process=frozen_contract,motion_seed=original_behavior)
                unchanged=graph.model_dump(mode="json")==motion_graph.model_dump(mode="json")
                motion_selection=report["candidate_selection"]["motion-only"]
                motion_score=next(x["score"] for x in motion_selection["candidates"] if x["stage"]==motion_selection["selected_stage"])
                motion_coverage=json.loads((OUT/"motion-only/source-process-coverage.json").read_text())
                decision=motion_only_selection(baseline_score,motion_score,coverage,motion_coverage,unchanged)
                motion_audit.update(selection=decision,original_score=baseline_score,motion_score=motion_score)
                if not unchanged:raise ValueError("Frozen graph changed")
                report["assembly_yield"]["motion-only"]=assembly_yield(plan,motion_graph)
                motion_lesson=assemble_payload(plan,motion_graph,motion_behavior)
                inspect(motion_lesson,"motion-only",plan)
                motion_audit["rendered"]=True
                if decision["selected"]:
                    fallback_variant="motion-only";fallback_lesson=motion_lesson
                    fallback_graph=motion_graph;fallback_behavior=motion_behavior
                    motion_audit["selected"]=True
                    dump(OUT/"selected-lesson.json",fallback_lesson)
                    report["variant_selection"]={"selected_variant":fallback_variant,"reason":"Improved measured motion with identical geometry; pending separate geometry refinement","scientific_certification":False}
            else:motion_audit["reason"]="; ".join(eligibility["reasons"])
        except Exception as error:
            motion_audit["error"]=type(error).__name__
            if not isinstance(error,httpx.HTTPStatusError):motion_audit["detail"]=str(error)[:1200]
        finally:
            dump(OUT/"motion-only-repair-audit.json",motion_audit);save()
        physics_context+="\nFrozen-geometry motion repair evidence:\n"+json.dumps(motion_audit,ensure_ascii=False)
        chain=try_kinematic_chain(plan,fallback_graph,fallback_behavior,fallback_variant,context,reference,source_process)
        if chain is not None:
            fallback_lesson,fallback_graph,fallback_behavior=chain
            fallback_variant="kinematic-chain"
            dump(OUT/"selected-lesson.json",fallback_lesson)
            report["variant_selection"]={"selected_variant":fallback_variant,"reason":"Scoped ownership correction with measured downstream causal gain and source/connection non-regression","scientific_certification":False}
            save()
        physics_context+="\nScoped kinematic-chain repair evidence:\n"+json.dumps(report.get("kinematic_chain_repair",{}),ensure_ascii=False)
        dimensional=try_rigid_geometry(plan,fallback_graph,fallback_behavior,fallback_variant,context,reference,source_process)
        if dimensional is not None:
            fallback_lesson,fallback_graph,fallback_behavior=dimensional
            fallback_variant="rigid-geometry"
            dump(OUT/"selected-lesson.json",fallback_lesson)
            report["variant_selection"]={"selected_variant":fallback_variant,"reason":"Measured scoped rigid-connector closure with preserved source requirements and unchanged unrelated trajectories","scientific_certification":False}
            dump(OUT/"variant-selection.json",report["variant_selection"]);save()
        physics_context+="\nScoped rigid-geometry repair evidence:\n"+json.dumps(report.get("rigid_geometry_repair",{}),ensure_ascii=False)
    critique=ask("visual-critique","Evaluate STRUCTURAL features separately from the independent behavioral review. A matched component is only a structural match, never proof of a matched process. Do not alter the behavioral verdict. Start with the ORIGINAL PDF page images (first images, page numbers in the source context), not the generator's plan or the renders. Independently enumerate the relevant physical features and motion stages visible in those source figures. Then reconcile each feature with the original declared blueprint component IDs and actual observed geometry in the labelled montage and four full-resolution midpoint views (front, side, top, isometric), or runtime error screenshot if rendering failed. For every relevant source feature, return a feature_mapping entry with source_page, source_location (figure, label or region), source_feature, exact original component_ids (empty if absent), status, render_evidence (named view and phase or specific reason not verifiable), and proposed_fix. Also account for each declared physical component, including constructor_discovered entries and their justification; explicitly distinguish source-supported components from inferred additions. Include extra parts not supported by the source; mark not_in_source or unverifiable rather than invent evidence. A name in the blueprint or a bounding box is NOT evidence that its geometry is correct. Do not mark occluded, absent or ambiguous parts matched. Check chapter motion against source sequence, not narration alone. If you cannot establish a claim from the available views, mark it unverifiable. Identify missing components, incorrect relative positions, occlusion, invalid connections, wrong motion and relevant scientific errors. Describe specific observed evidence and actionable fixes; be candid if images or motion samples do not establish correctness. AABB overlap and volume are advisory and can be intentional. Do not fill voids merely because they are empty. Revise the functional blueprint, preserving stable IDs of valid original components and adding missing necessary components. Judge the functional interfaces against actual geometry and motion. Do not equate a spatial parent change with a broken functional connection. Return feature_mapping, findings, revised_blueprint, limitations. No gate or claim of independent scientific approval. Audit behavior_reconciled anchors and transfers against the source; a preserved rest world coordinate is not proof of a correct physical interface. If physical behavior telemetry is supplied, inspect equations, sampled joint residuals, event activation, static warnings and cutaway evidence against the source; do not confuse a zero residual with scientific correctness, a condition firing with visible effect, or a static component with a missing motion. Cite the actual phase and constraint ID.\n"+context+"\nOriginal blueprint:\n"+plan.model_dump_json()+"\nGraph:\n"+graph.model_dump_json()+"\nRuntime evidence:\n"+json.dumps({"diagnostics":diag,"error":report.get("original_render_error")},ensure_ascii=False)+physics_context,Critique,reference+evidence)
    dump(OUT/"visual-critique-proposed-blueprint.json",critique.revised_blueprint.model_dump(mode="json"))
    critique.revised_blueprint,guard=preserve_refinement_interfaces(plan,critique.revised_blueprint)
    dump(OUT/"refinement-interface-preservation.json",guard)
    report["refinement_interface_preservation"]=guard
    critique.revised_blueprint=preserve_provenance(plan,critique.revised_blueprint)
    dump(OUT/"visual-critique-reconciled-provenance.json",critique.model_dump(mode="json"))
    report["findings"]=len(critique.findings)
    report["structural_review"]={"original":{"features":[{"source_feature":x.source_feature,"structural_status":x.status,"component_ids":x.component_ids} for x in critique.feature_mapping],"note":"Structural feature claims only; behavioral status is separate."}}
    if behavioral_review is not None:
        behavioral_review["structural_status"]="partial" if any(x.status not in ("matched","not_in_source") for x in critique.feature_mapping) else "matched_by_structural_critic"
        dump(OUT/"original/behavioral-review.json",behavioral_review)
        physics_context+="\nIndependent behavioral review:\n"+json.dumps(behavioral_review,ensure_ascii=False)
    report["mapping_diagnostics"]=mapping_diagnostics(plan,critique,PAGES)
    unresolved=report["mapping_diagnostics"]["unresolved_features"]
    optional_refinement=True
    if critique.findings or unresolved or interface_evidence.get("diagnostics") or not report["original_rendered"] or (behavioral_review is not None and behavioral_review["behavioral_status"] not in ("matched","not_applicable")):
        refined=ask_geometry_graph("refinement",BUILD+"\nPreserve all locked component IDs and declared functional interface identities in the guarded revised blueprint. An interface-gap warning must be investigated with the source, not removed from the blueprint to improve a score.\nRevise the existing graph, preserving correct geometry and motion. Address missing_silhouette_profile and single_primitive_assembly diagnostics. Preserve complex silhouette intent across refinement. Match source-visible contours, cross-sections, cavities, articulating surfaces and connections; do not substitute a bare sphere/box/cylinder for a complex source-visible object. When justified, compose several meshes in one component-local group, use native THREE.LatheGeometry with a bounded Vector2 profile, THREE.TubeGeometry with a bounded CatmullRomCurve3 route, or ExtrudeGeometry with a source-supported profile. Keep segment/vertex counts bounded; avoid nested duplicate geometry and keep actual named joint/path anchors aligned with the corresponding surfaces. Preserve simple primitives where genuinely appropriate. Separate independently moving parts with distinct stable IDs. Address the specific evidence, not just labels or narration. Return the complete revised graph matching the revised blueprint exactly.\n"+context+"\nOriginal graph:\n"+graph.model_dump_json()+"\nCritique:\n"+critique.model_dump_json()+physics_context,reference+evidence,context)
        refined=repair_coverage("refined",critique.revised_blueprint,refined,context,reference)
        critique.revised_blueprint,refined=reconcile_discoveries("refined",critique.revised_blueprint,refined,context,reference)
        refined=repair_coverage("refined",critique.revised_blueprint,refined,context,reference,delta=True)
        report["assembly_yield"]["refined"]=assembly_yield(critique.revised_blueprint,refined)
        save()
        require_component_coverage(critique.revised_blueprint,refined)
        if PHYSICAL:
            source_process=repair_actor_coverage("refined",critique.revised_blueprint,source_process,context,reference)
        refined_behavior,refined=plan_behavior("refined",critique.revised_blueprint,refined,context,reference,{"original":physics_evidence("original"),"critique":critique.model_dump(mode="json")},source_process=source_process) if PHYSICAL else (None,refined)
        updated=assemble_payload(critique.revised_blueprint,refined,refined_behavior)
        refined_contact,_=inspect(updated,"refined",critique.revised_blueprint);report["refined_rendered"]=True
        if PHYSICAL:
            # Compare the actual selected graphs and the SAME source check identities.
            original_interfaces=functional_interface_audit(plan,fallback_graph,assembled_rest_frames(plan,fallback_graph,"combined-baseline-rest"))
            refined_interfaces=functional_interface_audit(critique.revised_blueprint,refined,assembled_rest_frames(critique.revised_blueprint,refined,"combined-refined-rest"))
            dump(OUT/"combined-original-interface-audit.json",original_interfaces)
            dump(OUT/"combined-refined-interface-audit.json",refined_interfaces)
            def measured_variant(variant):
                selected=report["candidate_selection"][variant]
                score=next(x["score"] for x in selected["candidates"] if x["stage"]==selected["selected_stage"])
                coverage=json.loads((OUT/variant/"source-process-coverage.json").read_text())
                return score,coverage
            baseline_score,baseline_coverage=measured_variant(fallback_variant)
            refined_score,refined_coverage=measured_variant("refined")
            decision=choose_combined_variant(original_interfaces,refined_interfaces,baseline_score,refined_score,baseline_coverage,refined_coverage,baseline_variant=fallback_variant)
            if not report.get("original_rendered"):decision.update(selected_variant="refined",reason="Original failed to render; refined preview only, not scientific certification")
            report["variant_selection"]=decision;dump(OUT/"variant-selection.json",decision)
            dump(OUT/"selected-lesson.json",fallback_lesson if decision["selected_variant"]==fallback_variant else updated)
            save()
        if PHYSICAL:
            review_behavior("refined",context,reference,[refined_contact]+sorted((OUT/"refined").glob("cutaway-*.png")),source_process,structural="not_independently_reviewed")
        if PHYSICAL and (OUT/"original/behavior-frames.json").exists():
            comparison=compare_frames(json.loads((OUT/"original/behavior-frames.json").read_text()),json.loads((OUT/"refined/behavior-frames.json").read_text()))
            comparison["rigid_residual_guard"]=compare_residuals(original_behavior.model_dump(mode="json"),refined_behavior.model_dump(mode="json"),json.loads((OUT/"original/behavior-frames.json").read_text()),json.loads((OUT/"refined/behavior-frames.json").read_text()))
            dump(OUT/"physics-comparison.json",comparison)
            report["physics_comparison"]=comparison;save()
    else:report["refinement_skipped"]="No findings reported; not proof of completeness"
except Exception as e:
    report["error"]=type(e).__name__
    if not isinstance(e,httpx.HTTPStatusError):report["detail"]=str(e)[:1200]
    if globals().get("optional_refinement",False) and report.get("original_rendered"):
        report["refinement_fallback_to_original"]={"error":report.pop("error"),"detail":report.pop("detail",None),"scientific_certification":False}
        decision={"selected_variant":globals().get("fallback_variant","original"),"reason":"Optional refinement failed; prior rendered candidate preserved","scientific_certification":False}
        report["variant_selection"]=decision
        dump(OUT/"variant-selection.json",decision)
        dump(OUT/"selected-lesson.json",globals().get("fallback_lesson",original))
    else:
        raise
finally:save()
