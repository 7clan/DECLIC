"""Record selected public PDF lessons with real Arabic neural narration."""
import hashlib,json,os,re,subprocess,time
import fitz
from urllib.parse import urlsplit,unquote
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from browser_wait import wait_for
from demo_capture import start_capture,stop_capture,board_visible
from studio3d_pixels import geometry_pixels
from studio3d_motion import check_motion

OUT=Path(os.environ.get("DECLIC_PROOF_OUT","engine-pdf-3d-proof"));OUT.mkdir(parents=True,exist_ok=True)
pdf=Path(os.environ["DECLIC_TEST_PDF"])
digest=hashlib.sha256(pdf.read_bytes()).hexdigest()
assert digest==os.environ["DECLIC_TEST_PDF_SHA256"]
AR=re.compile(r"[\u0600-\u06ff]")
legacy_question="بالاعتماد على رسم دورة المحرك رباعي الأشواط في الصفحة الثانية من الملف المحدد، اشرح كيف يعمل محرك الاشتعال بالشرارة. أنشئ نموذجًا ثلاثي الأبعاد متحركًا واحدًا يوضح الأشواط الأربعة، حركة المكبس وذراع التوصيل وعمود المرفق والصمامات، ودخول الخليط وخروج الغازات. أظهر الأجزاء الداخلية بوضوح، وحافظ على ارتباط الحركة بالشرح. اشرح بالعربية، وميّز دورة المحرك الفعلية عن نموذج أوتو المثالي في الصفحة الثالثة."
DEFAULT_SOURCE_URL="https://engineering.purdue.edu/~wassgren/teaching/ME20000/NotesAndReading/Lec38_LectureNotes.pdf"
DEFAULT_AUDIT_QUESTION="Explain the actual four-stroke spark-ignition engine in the selected PDF. Show its essential functional components, connections, coordinated motion and internal flow across the four stages. Distinguish it from the ideal Otto cycle. Titles, narration and labels in Arabic."
source_url=os.environ.get("DECLIC_TEST_PDF_URL") or DEFAULT_SOURCE_URL
legacy=source_url==DEFAULT_SOURCE_URL
requested_question=os.environ.get("DECLIC_TEST_QUESTION")
# Preserve the historical Arabic recorder question when the default audit
# question is selected. A custom question is used verbatim in both scripts.
question=requested_question or "Using the actual four-stroke spark-ignition engine on pages 2–3, create one animated 3D model showing all four strokes, piston, connecting rod, crankshaft, valves and gas flow. Use computed tracks for quantitative motion when available; label schematic assumptions, explain in English, distinguish actual engine from ideal Otto cycle."
assert question,"A custom PDF requires a question"
with fitz.open(pdf) as source_doc:
    page_count=source_doc.page_count
selected_pages=[int(x) for x in (os.environ.get("DECLIC_STRUCTURAL_PAGES") or ("2,3" if legacy else ",".join(str(i+1) for i in range(page_count)))).split(",")]
assert selected_pages and all(1<=n<=page_count for n in selected_pages)
file_name="Purdue-ME200-Otto-Diesel-Dual-Cycles.pdf" if legacy else (Path(unquote(urlsplit(source_url).path)).name or "selected-source.pdf")
if not file_name.lower().endswith(".pdf"):file_name+=".pdf"
video_stem="four-stroke-engine" if legacy else "structural-lesson"
report={"recording_replay":bool(os.getenv("DECLIC_STRUCTURAL_REPLAY")),"source_url":source_url,"source_pages":selected_pages,"helper_variant":os.getenv("DECLIC_HELPER_VARIANT","normal"),"source_sha256":digest,"question":question,"checks":{},"browser_errors":[],"educational_review":"pending"}
replay_response=os.getenv("DECLIC_LIBRARY_REPLAY_RESPONSE")
report["library_response_replay"]=bool(replay_response)
if replay_response:report["library_replay_sha256"]=hashlib.sha256(Path(replay_response).read_bytes()).hexdigest()
report["zero_ai_archive_replay"]=os.getenv("DECLIC_ZERO_AI_REPLAY")=="1"
if report["zero_ai_archive_replay"]:
    report["archived_lesson_sha256"]=hashlib.sha256(Path(os.environ["DECLIC_STRUCTURAL_REPLAY"]).read_bytes()).hexdigest()
def save():(OUT/"results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
with sync_playwright() as p:
    browser=p.chromium.launch(headless=False,ignore_default_args=["--mute-audio"],args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader","--window-size=1920,1080","--window-position=0,0","--kiosk","--autoplay-policy=no-user-gesture-required"])
    ctx=browser.new_context(no_viewport=True,reduced_motion="no-preference")
    page=ctx.new_page()
    page.add_init_script("""window.motionFramingTrace=[];addEventListener('message',e=>{const f=document.querySelector('#studio-3d iframe');if(e.source===f?.contentWindow&&e.origin==='null'&&e.data?.channel==='declic-custom3d'&&e.data.kind==='rendered'&&e.data.visual?.motion_framing){const v=e.data.visual.motion_framing;const key=JSON.stringify(v);if(!window.motionFramingTrace.some(r=>JSON.stringify(r)===key)&&window.motionFramingTrace.length<32)window.motionFramingTrace.push(v);}});""")
    if report["zero_ai_archive_replay"]:
        # The browser may only connect to the local replay app.
        page.route("**/*",lambda route:route.continue_() if route.request.url.startswith("http://127.0.0.1:8000/") else route.abort())
        page.add_init_script("""window.archiveVisualTrace=[];addEventListener(\'message\',e=>{const f=document.querySelector(\'#studio-3d iframe\');if(e.source===f?.contentWindow&&e.origin===\'null\'&&e.data?.channel===\'declic-custom3d\'&&e.data.kind===\'rendered\'&&e.data.visual){const d=e.data;window.archiveVisualTrace.push({progress:d.progress,showLabels:d.showLabels,autoCutaway:d.autoCutaway,...d.visual});}});""")
    page.on("pageerror",lambda e:report["browser_errors"].append(str(e)))
    audio=[]
    page.on("response",lambda r:audio.append({"status":r.status,"backend":r.headers.get("x-studio-voice")}) if r.url.endswith("/api/studio/audio") else None)
    capture=None
    path=OUT/(video_stem+".mp4")
    try:
        page.goto("http://127.0.0.1:8000")
        page.locator("#demo-login").click()
        expect(page.locator("#auth-overlay")).to_be_hidden()
        wait_for(page,"state.user && state.aiEnabled",timeout=45000)
        for _ in range(3):
            if page.evaluate("state.language")=="en":break
            page.locator("#language").click()
        expect(page.locator("html")).to_have_attribute("lang","en")
        expect(page.locator("html")).to_have_attribute("dir","ltr")
        page.locator('[data-view="library"]').click()
        page.locator("#course-file").set_input_files({"name":file_name,"mimeType":"application/pdf","buffer":pdf.read_bytes()})
        with page.expect_response(lambda r:r.url.endswith("/api/documents") and r.request.method=="POST",timeout=100000) as upload:
            page.locator("#upload-form button").click()
        doc=upload.value.json()
        assert upload.value.status==201 and doc["page_count"]==page_count,doc
        if legacy:assert page_count==7,doc
        did=doc["id"];report["checks"]["original_pdf_uploaded"]=True
        wait_for(page,"id=>state.documents.some(d=>d.id===id)",did,timeout=45000)
        pages=[]
        for i in (n-1 for n in selected_pages):
            result=page.evaluate("async ([id,i])=>await api('/api/documents/'+id+'/pages/'+i+'/text')",[did,i])
            body=result.get("content","")
            pages.append({"page":i+1,"method":result.get("method"),"characters":len(body),"english_letters":len(re.findall(r"[A-Za-z]",body))})
        report["extraction"]=pages
        if legacy:
            assert all(x["english_letters"]>=80 for x in pages),pages
            report["checks"]["english_source_extraction"]=True
        else:
            report["checks"]["selected_source_pages_inspected"]=len(pages)==len(selected_pages)
            report["source_text_limitations"]=[x["page"] for x in pages if x["characters"]==0]
        page.locator('[data-view="studio"]').click()
        page.locator("#studio-document").select_option(did)
        page.locator("#studio-source-settings > summary").click()
        focus=os.getenv("DECLIC_PROOF_FOCUS_PAGE","auto")
        focus_value="1" if legacy else "" if focus=="auto" else str(int(focus)-1)
        page.locator("#studio-source-page").select_option(focus_value)
        report["requested_source_focus_page"]=int(focus) if focus!="auto" else None
        page.locator("#studio-visual-mode").select_option(os.environ.get("DECLIC_PROOF_VISION","auto"))
        page.locator("#studio-page-images").check()
        page.locator("#studio-advanced > summary").click()
        selector=page.locator("#studio-ai-mode")
        if selector.input_value()!="cloud":
            expect(selector).to_be_enabled()
            selector.select_option("cloud")
        assert selector.input_value()=="cloud"
        page.locator("#studio-consent").check()
        page.locator("#studio-generative").check()
        page.locator("#studio-voice").check()
        page.locator("#studio-voice-engine").select_option("local")
        page.locator("#studio-presentation").select_option("custom3d")
        page.locator("#studio-question").fill(question)
        if replay_response:
            # Exact compiled candidate; only rebind document ownership to the
            # newly uploaded byte-identical source in this recording session.
            recorded=json.loads(Path(replay_response).read_text())
            for source in recorded.get("sources",[]):source["document_id"]=did
            def replay_studio(route):
                if route.request.method=="POST":route.fulfill(status=200,content_type="application/json",body=json.dumps(recorded,ensure_ascii=False))
                else:route.continue_()
            page.route("**/api/studio",replay_studio)
        capture=start_capture(path)
        with page.expect_response(lambda r:r.url.endswith("/api/studio") and r.request.method=="POST",timeout=480000) as event:
            page.locator("#studio-send").click()
        answer=event.value.json()
        report["generation"]={k:answer.get(k) for k in ("mode","visual_mode","provider","model","notice")}
        report["retrieval"]=answer.get("retrieval")
        report["source_focus_delivery"]={"requested":report.get("requested_source_focus_page"),"actual_source_pages":[s["page"]+1 for s in answer.get("sources",[])],"actual_image_pages":[s["page"] for s in (answer.get("scientific_library") or {}).get("source_images",[])]}
        report["scientific_library"]=answer.get("scientific_library")
        report["numerical_checks"]=answer.get("numerical_checks")
        report["full_response"]=answer
        report["source_context_sha256"]=hashlib.sha256(json.dumps([{k:v for k,v in s.items() if k!="document_id"} for s in answer.get("sources",[])],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        report["steps"]=[{k:s.get(k) for k in ("title","narration","formula","code3d","shared_world3d","phase3d","visual_plan3d")} for s in answer.get("steps",[])]
        save()
        assert answer.get("mode")=="live_ai" and answer.get("visual_mode")=="custom3d",report["generation"]
        if os.getenv("DECLIC_GEMINI_STAGE_FAILOVER")=="1":
            from scripts.gemini_quota_fallback import MODELS
            stages=[s for s in (answer.get("scientific_library") or {}).get("stage_attempts",[]) if s.get("status")=="parsed"]
            assert stages and all(s["provider"]=="gemini" and s["model"] in MODELS for s in stages),stages
            assert answer.get("provider")=="gemini" and answer.get("model")==stages[-1]["model"],report["generation"]
            report["generation"]["stage_models"]=[{"stage":s["stage"],"model":s["model"]} for s in stages]
            report["generation"]["mixed_models"]=len({s["model"] for s in stages})>1
        else:assert answer.get("model")==os.environ["DECLIC_AUDIT_MODEL"],report["generation"]
        if report["zero_ai_archive_replay"]:assert answer.get("provider")=="archive-replay",report["generation"]
        sources=answer.get("sources",[])
        assert sources and all(s["document_id"]==did for s in sources)
        if legacy:assert 1 in {s["page"] for s in sources},[s["page"] for s in sources]
        else:assert {s["page"] for s in sources}&{n-1 for n in selected_pages},[s["page"] for s in sources]
        assert report["scientific_library"] is not None,"Library path was not invoked"
        if os.getenv('DECLIC_LIBRARY_STRUCTURAL')=='1':
            expected_pipeline='structural_library_ai_motion_v1' if os.getenv('DECLIC_LIBRARY_AI_MOTION')=='1' else 'structural_library_v1'
            assert report['scientific_library'].get('pipeline')==expected_pipeline,'Requested structural library pipeline did not complete'
        assert all(re.search(r"[A-Za-z]{3,}",s["narration"]) for s in answer["steps"])
        report["archived_blueprint_only"]=bool(os.getenv("DECLIC_ARCHIVED_BLUEPRINT"))
        report["checks"]["live_english_pdf_grounded_generation"]=not bool(replay_response) and not report["archived_blueprint_only"]
        if replay_response:report["checks"]["compiled_refinement_replayed"]=True
        expect(page.locator("#studio-send")).to_be_enabled(timeout=20000)
        trace=[];deadline=time.monotonic()+360;scrolled=False;lesson_start=None
        while time.monotonic()<deadline:
            snap=page.evaluate("""()=>{const d=document.querySelector('#studio-3d'),s=document.querySelector('#studio-svg');return {step:document.querySelector('#studio-count').textContent,playing:!document.querySelector('#studio-play').textContent.includes('Play'),audio:s.dataset.audio,ready:d.dataset.ready,progress:d.dataset.renderedProgress,world:d.dataset.renderedWorldProgress,instance:d.dataset.worldInstance,error:d.dataset.customError}}""")
            if lesson_start is None and (snap.get("ready")=="true" or snap["audio"]=="playing"):
                lesson_start=time.monotonic()-capture[1]
            if not trace or snap!=trace[-1]:trace.append(snap)
            if snap.get("error"):raise AssertionError(snap["error"])
            if snap.get("ready")=="true" and not scrolled:
                board_visible(page,"#studio-3d");scrolled=True
            if not snap["playing"] and any(t["audio"]=="playing" for t in trace):break
            page.wait_for_timeout(150)
        else:raise AssertionError("English narration did not complete")
        report["trace"]=trace
        report["camera_motion_framing"]=page.evaluate("window.motionFramingTrace")
        if report["zero_ai_archive_replay"]:
            report["visual_trace"]=page.evaluate("window.archiveVisualTrace")
            assert report["visual_trace"],"No trusted renderer visual trace"
            assert any(v.get("visible_labels",0)>0 for v in report["visual_trace"]),"No visible labels"
        assert len({t["step"] for t in trace if t["audio"]=="playing"})==len(answer["steps"])
        assert any(a["status"]==200 and a["backend"]=="piper-neural" for a in audio),audio
        report["checks"]["english_neural_narration"]=True
        assert any(t.get("progress") and .05<float(t["progress"])<.95 for t in trace if t["audio"]=="playing")
        report["checks"]["live_animation_progress"]=True
        page.wait_for_timeout(2000)
        stop_capture(capture,path);capture=None
        log=subprocess.run(["ffmpeg","-hide_banner","-i",str(path),"-vn","-af","volumedetect","-f","null","-"],capture_output=True,text=True).stderr
        m=re.search(r"max_volume: (-?[0-9.]+) dB",log)
        report["max_audio_db"]=float(m.group(1)) if m else None
        assert report["max_audio_db"] is not None and report["max_audio_db"]>-50
        if lesson_start is not None:
            # Keep raw evidence, cut only loading time with a conservative preroll.
            cut=max(0,lesson_start-2)
            trimmed=OUT/(video_stem+"-trimmed.mp4")
            subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-ss",str(cut),"-i",str(path),"-c:v","libx264","-preset","fast","-crf","20","-c:a","aac","-movflags","+faststart",str(trimmed)],check=True)
            report["trimmed_loading_seconds"]=round(cut,2)
        report["motion_checks"]=[]
        previous=None
        for idx,step in enumerate(answer["steps"]):
            if not step.get("code3d"):continue
            page.locator("#studio-steps button").nth(idx).click()
            pixels=geometry_pixels(page)
            host=page.locator("#studio-3d");instance=host.get_attribute("data-world-instance")
            if step.get("shared_world3d") and previous and previous[0]==idx-1 and previous[1]==step["code3d"]:
                assert instance==previous[2],"Shared model rebuilt"
            previous=(idx,step["code3d"],instance) if step.get("shared_world3d") else None
            normal=check_motion(page,"custom3d",OUT/f"default-step-{idx+1}")
            report["motion_checks"].append({"step":idx+1,"pixels":pixels,**normal})
            host.screenshot(path=str(OUT/f"scene-{idx+1}.png"))
            # A hidden moving body and an immobile body are different failures.
            # Only explicit opt-in inspection, never automatic shell removal.
            # Keep the default recording and original motion verdict unchanged.
            if not normal["moving"]:
                row={"step":idx+1,"default":normal,"scope":"advisory visibility comparison; not scientific validation"}
                report.setdefault("inspection_motion_checks",[]).append(row)
                frame=page.frame_locator("#studio-3d iframe")
                toggle=frame.get_by_role("button",name="See inside",exact=True)
                if toggle.count()==1 and toggle.is_visible() and toggle.is_enabled():
                    try:
                        toggle.click()
                        row["opt_in"]=check_motion(page,"custom3d",OUT/f"inspection-step-{idx+1}")
                    except Exception as e:
                        row["diagnostic_error"]=str(e)[:500]
                    finally:
                        # Restore the user-facing default before phase telemetry.
                        outside=frame.get_by_role("button",name="See outside",exact=True)
                        if outside.count()==1 and outside.is_visible():
                            outside.click()
                        else:
                            page.evaluate("""()=>{const f=document.querySelector('#studio-3d iframe');f.contentWindow.postMessage({channel:'declic-custom3d',kind:'view',autoCutaway:false},'*');}""")
                else:
                    row["status"]="no available opt-in inspection control"
        # Actual worker scene transforms, not a generated or declared motion plan.
        page.locator("#studio-steps button").nth(0).click()
        wait_for(page,"document.querySelector('#studio-3d').dataset.ready==='true'",timeout=20000)
        report["scene_phase_samples"]=[]
        for i in range(81):
            sample=page.evaluate("""p=>new Promise((resolve,reject)=>{const frame=document.querySelector('#studio-3d iframe'),timer=setTimeout(()=>{window.removeEventListener('message',listen);reject(Error('Scene inspection timeout'));},8000);function listen(e){if(e.source!==frame.contentWindow||e.data?.channel!=='declic-custom3d'||!e.data.graph||Math.abs(e.data.progress-p)>1e-8)return;clearTimeout(timer);window.removeEventListener('message',listen);resolve({progress:e.data.progress,graph:e.data.graph,visual:e.data.visual});}window.addEventListener('message',listen);frame.contentWindow.postMessage({channel:'declic-custom3d',kind:'inspect',progress:p},'*');})""",i/80)
            report["scene_phase_samples"].append(sample)
        report["checks"]["actual_81_phase_scene_telemetry"]=len(report["scene_phase_samples"])==81
        save()
        assert any(r["moving"] for r in report["motion_checks"]),"No actual visible motion at fixed camera"
        report["checks"]["visible_3d_motion"]=True
        assert not report["browser_errors"],report["browser_errors"]
    except Exception as e:
        report["error"]=str(e)[:1000]
        if capture is not None:page.screenshot(path=str(OUT/"failure.png"))
        raise
    finally:
        report["audio"]=audio;save()
        if capture is not None:stop_capture(capture,path)
        ctx.close();browser.close()
