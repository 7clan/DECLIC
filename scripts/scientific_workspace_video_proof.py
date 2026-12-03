"""Unfamiliar public thermodynamics PDF; approach C with real English narration."""
import hashlib,json,os,re,subprocess,time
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
question="Using the actual four-stroke spark-ignition engine on pages 2–3, create one animated 3D model showing all four strokes, piston, connecting rod, crankshaft, valves and gas flow. Use computed tracks for quantitative motion when available; label schematic assumptions, explain in English, distinguish actual engine from ideal Otto cycle."
report={"source_url":"https://engineering.purdue.edu/~wassgren/teaching/ME20000/NotesAndReading/Lec38_LectureNotes.pdf","helper_variant":os.getenv("DECLIC_HELPER_VARIANT","normal"),"source_sha256":digest,"question":question,"checks":{},"browser_errors":[],"educational_review":"pending"}
def save():(OUT/"results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
with sync_playwright() as p:
    browser=p.chromium.launch(headless=False,ignore_default_args=["--mute-audio"],args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader","--window-size=1920,1080","--window-position=0,0","--kiosk","--autoplay-policy=no-user-gesture-required"])
    ctx=browser.new_context(no_viewport=True,reduced_motion="no-preference")
    page=ctx.new_page()
    page.on("pageerror",lambda e:report["browser_errors"].append(str(e)))
    audio=[]
    repairs=[]
    page.on("response",lambda r:repairs.append(r) if r.url.endswith("/api/studio/workspace-repair") else None)
    page.on("response",lambda r:audio.append({"status":r.status,"backend":r.headers.get("x-studio-voice")}) if r.url.endswith("/api/studio/audio") else None)
    capture=None;answer=None
    path=OUT/"four-stroke-engine.mp4"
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
        page.locator("#course-file").set_input_files({"name":"Purdue-ME200-Otto-Diesel-Dual-Cycles.pdf","mimeType":"application/pdf","buffer":pdf.read_bytes()})
        with page.expect_response(lambda r:r.url.endswith("/api/documents") and r.request.method=="POST",timeout=100000) as upload:
            page.locator("#upload-form button").click()
        doc=upload.value.json()
        assert upload.value.status==201 and doc["page_count"]==7,doc
        did=doc["id"];report["checks"]["original_pdf_uploaded"]=True
        wait_for(page,"id=>state.documents.some(d=>d.id===id)",did,timeout=45000)
        pages=[]
        for i in (1,2):
            result=page.evaluate("async ([id,i])=>await api('/api/documents/'+id+'/pages/'+i+'/text')",[did,i])
            body=result.get("content","")
            pages.append({"page":i+1,"method":result.get("method"),"characters":len(body),"english_letters":len(re.findall(r"[A-Za-z]",body))})
        report["extraction"]=pages
        assert all(x["english_letters"]>=80 for x in pages),pages
        report["checks"]["english_source_extraction"]=True
        page.locator('[data-view="studio"]').click()
        page.locator("#studio-document").select_option(did)
        page.locator("#studio-source-settings > summary").click()
        page.locator("#studio-source-page").select_option("1")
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
        capture=start_capture(path)
        with page.expect_response(lambda r:r.url.endswith("/api/studio") and r.request.method=="POST",timeout=210000) as event:
            page.locator("#studio-send").click()
        answer=event.value.json()
        report["generation"]={k:answer.get(k) for k in ("mode","visual_mode","provider","model","notice")}
        report["retrieval"]=answer.get("retrieval")
        report["scientific_workspace"]=answer.get("scientific_workspace")
        report["checkpoint_resume"]=answer.get("checkpoint_resume")
        report["visual_provenance"]=answer.get("visual_provenance")
        report["checkpoint_key"]=answer.get("checkpoint_key")
        save()
        assert report["scientific_workspace"] is not None,"Workspace path not invoked"
        report["source_context_sha256"]=hashlib.sha256(json.dumps([{k:v for k,v in s.items() if k!="document_id"} for s in answer.get("sources",[])],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        report["steps"]=[{k:s.get(k) for k in ("title","narration","formula","code3d","shared_world3d","phase3d","visual_plan3d")} for s in answer.get("steps",[])]
        save()
        assert answer.get("mode")=="live_ai" and answer.get("visual_mode")=="custom3d",report["generation"]
        assert answer.get("model")==os.environ["DECLIC_AUDIT_MODEL"],report["generation"]
        sources=answer.get("sources",[])
        assert sources and all(s["document_id"]==did for s in sources)
        assert 1 in {s["page"] for s in sources},[s["page"] for s in sources]
        assert all(re.search(r"[A-Za-z]{3,}",s["narration"]) for s in answer["steps"])
        report["checks"]["live_english_pdf_grounded_generation"]=True
        expect(page.locator("#studio-send")).to_be_enabled(timeout=20000)
        trace=[];deadline=time.monotonic()+480;scrolled=False;lesson_start=None;repair_seen=False
        while time.monotonic()<deadline:
            snap=page.evaluate("""()=>{const d=document.querySelector('#studio-3d'),s=document.querySelector('#studio-svg');return {step:document.querySelector('#studio-count').textContent,playing:!document.querySelector('#studio-play').textContent.includes('Play'),audio:s.dataset.audio,ready:d.dataset.ready,progress:d.dataset.renderedProgress,world:d.dataset.renderedWorldProgress,instance:d.dataset.worldInstance,error:d.dataset.customError,repair:d.dataset.repairStatus}}""")
            if lesson_start is None and (snap.get("ready")=="true" or snap["audio"]=="playing"):
                lesson_start=time.monotonic()-capture[1]
            if not trace or snap!=trace[-1]:trace.append(snap)
            if snap.get("repair")=="pending":
                if not repair_seen:
                    repair_seen=True
                    report["original_browser_error"]=snap.get("error")
                    report["original_steps"]=report["steps"]
                    page.screenshot(path=str(OUT/"pre-repair-failure.png"))
                    save()
                page.wait_for_timeout(200)
                continue
            if snap.get("repair")=="applied" and repairs and not report.get("workspace_repair"):
                repaired=repairs[-1].json()
                assert repaired["scientific_workspace"]==answer["scientific_workspace"],"Workspace changed during repair"
                report["workspace_repair"]=repaired["workspace_repair"]
                answer=repaired
                report["visual_provenance"]=answer.get("visual_provenance")
                report["steps"]=[{k:s.get(k) for k in ("title","narration","formula","code3d","shared_world3d","phase3d","visual_plan3d")} for s in answer["steps"]]
                trace=[];scrolled=False;lesson_start=None
                save()
            if snap.get("error"):raise AssertionError(snap["error"])
            if snap.get("ready")=="true" and not scrolled:
                board_visible(page,"#studio-3d");scrolled=True
            if not snap["playing"] and any(t["audio"]=="playing" for t in trace):break
            page.wait_for_timeout(150)
        else:raise AssertionError("English narration did not complete")
        report["trace"]=trace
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
            trimmed=OUT/"four-stroke-engine-trimmed.mp4"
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
            report["motion_checks"].append({"step":idx+1,"pixels":pixels,**check_motion(page,"custom3d")})
            host.screenshot(path=str(OUT/f"scene-{idx+1}.png"))
        if answer.get("steps",[{}])[0].get("hybrid_provenance"):
            page.locator("#studio-steps button").nth(0).click()
            wait_for(page,"document.querySelector(\"#studio-3d\").dataset.ready===\"true\"",timeout=20000)
            report["hybrid_phase_samples"]=[]
            for i in range(81):
                phase=i/80
                sample=page.evaluate("""p=>new Promise((resolve,reject)=>{const frame=document.querySelector(\'#studio-3d iframe\'),timer=setTimeout(()=>{window.removeEventListener(\'message\',listen);reject(Error(\'Graph inspection timeout\'));},8000);function listen(e){if(e.source!==frame.contentWindow||e.data?.channel!==\'declic-custom3d\'||!e.data.graph||Math.abs(e.data.progress-p)>1e-8)return;clearTimeout(timer);window.removeEventListener(\'message\',listen);resolve({progress:e.data.progress,graph:e.data.graph,visual:e.data.visual});}window.addEventListener(\'message\',listen);frame.contentWindow.postMessage({channel:\'declic-custom3d\',kind:\'inspect\',progress:p},\'*\');})""",phase)
                report["hybrid_phase_samples"].append(sample)
            report["checks"]["actual_81_phase_graph_telemetry"]=len(report["hybrid_phase_samples"])==81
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
        if answer and answer.get("checkpoint_key") and os.getenv("DECLIC_CHECKPOINT_DIR"):
            from app.scientific_workspace import Checkpoints,stable_digest
            cp=Checkpoints(os.environ["DECLIC_CHECKPOINT_DIR"],answer["checkpoint_key"])
            files={}
            for file in OUT.glob("*.mp4"):
                files[file.name]={"bytes":file.stat().st_size,"sha256":hashlib.sha256(file.read_bytes()).hexdigest()}
            cp.write("recording","complete" if report["checks"].get("visible_3d_motion") and not report.get("error") else "failed",{"report":report,"videos":files},parent=stable_digest(answer.get("scientific_workspace")))
        ctx.close();browser.close()
