"""Test only the supplied Arabic PDF through the real browser, with real inference."""
import hashlib,json,os,re,subprocess,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from browser_wait import wait_for
from demo_capture import start_capture,stop_capture,board_visible
from studio3d_pixels import geometry_pixels
from studio3d_motion import check_motion

OUT=Path(os.environ.get("DECLIC_PROOF_OUT","arabic-pdf-3d-proof"));OUT.mkdir(parents=True,exist_ok=True)
pdf=Path(os.environ["DECLIC_TEST_PDF"])
digest=hashlib.sha256(pdf.read_bytes()).hexdigest()
assert digest=="7bcd73b04ef235fd17bfbecae148e0522e7b4e019d5143c55337a99a2ecc1cb8"
AR=re.compile(r"[\u0600-\u06ff]")
question="بالاعتماد على الملف المحدد، اشرح مراحل تنفيذ الخازوق الخرساني المحفور من تجهيز الموقع والحفر إلى إنزال التسليح وصب الباطون وسحب الغلاف. أنشئ نموذجًا ثلاثي الأبعاد متحركًا يوضح المراحل وعمل المعدات وحركة المواد، مع الحفاظ على عناصر الموقع الأساسية وإظهار ما يحدث تحت سطح الأرض. اشرح بالعربية واستند إلى الصفحتين 1 و2، وبيّن لماذا تُنفذ كل مرحلة."
report={"helper_variant":os.getenv("DECLIC_HELPER_VARIANT","normal"),"source_sha256":digest,"question":question,"checks":{},"browser_errors":[],"educational_review":"pending"}
def save():(OUT/"results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
with sync_playwright() as p:
    browser=p.chromium.launch(headless=False,ignore_default_args=["--mute-audio"],args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader","--window-size=1920,1080","--window-position=0,0","--kiosk","--autoplay-policy=no-user-gesture-required"])
    ctx=browser.new_context(no_viewport=True,reduced_motion="no-preference")
    page=ctx.new_page()
    page.on("pageerror",lambda e:report["browser_errors"].append(str(e)))
    audio=[]
    page.on("response",lambda r:audio.append({"status":r.status,"backend":r.headers.get("x-studio-voice")}) if r.url.endswith("/api/studio/audio") else None)
    capture=None
    path=OUT/"new-arabic-pdf-3d.mp4"
    try:
        page.goto("http://127.0.0.1:8000")
        page.locator("#demo-login").click()
        expect(page.locator("#auth-overlay")).to_be_hidden()
        wait_for(page,"state.user && state.aiEnabled",timeout=45000)
        for _ in range(3):
            if page.evaluate("state.language")=="ar":break
            page.locator("#language").click()
        expect(page.locator("html")).to_have_attribute("lang","ar")
        expect(page.locator("html")).to_have_attribute("dir","rtl")
        page.locator('[data-view="library"]').click()
        page.locator("#course-file").set_input_files({"name":"bored-piles.pdf","mimeType":"application/pdf","buffer":pdf.read_bytes()})
        with page.expect_response(lambda r:r.url.endswith("/api/documents") and r.request.method=="POST",timeout=100000) as upload:
            page.locator("#upload-form button").click()
        doc=upload.value.json()
        assert upload.value.status==201 and doc["page_count"]==3,doc
        did=doc["id"];report["checks"]["original_pdf_uploaded"]=True
        wait_for(page,"id=>state.documents.some(d=>d.id===id)",did,timeout=45000)
        pages=[]
        for i in range(3):
            result=page.evaluate("async ([id,i])=>await api('/api/documents/'+id+'/pages/'+i+'/text')",[did,i])
            body=result.get("content","")
            initial=result.get("method")
            if len(AR.findall(body))<80 and initial in ("ocr_failed","ocr_deferred","empty"):
                result=page.evaluate("async ([id,i])=>await api('/api/documents/'+id+'/pages/'+i+'/ocr',{method:'POST'})",[did,i])
                body=result.get("content","")
            pages.append({"page":i+1,"initial_method":initial,"method":result.get("method"),"characters":len(body),"arabic_characters":len(AR.findall(body))})
        report["extraction"]=pages
        report["checks"]["full_pdf_arabic_extraction"]=all(x["arabic_characters"]>=80 for x in pages)
        # Only pages 1–2 are requested. An unreadable unrelated page is reported,
        # not a reason to suppress the actual lesson experiment.
        assert all(x["arabic_characters"]>=80 for x in pages[:2]),pages
        report["checks"]["arabic_source_extraction"]=True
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
        report["source_context_sha256"]=hashlib.sha256(json.dumps([{k:v for k,v in s.items() if k!="document_id"} for s in answer.get("sources",[])],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        report["steps"]=[{k:s.get(k) for k in ("title","narration","formula","code3d","shared_world3d","phase3d","visual_plan3d")} for s in answer.get("steps",[])]
        save()
        assert answer.get("mode")=="live_ai" and answer.get("visual_mode")=="custom3d",report["generation"]
        assert answer.get("model")==os.environ["DECLIC_AUDIT_MODEL"],report["generation"]
        sources=answer.get("sources",[])
        assert sources and all(s["document_id"]==did for s in sources)
        assert {0,1}<={s["page"] for s in sources},[s["page"] for s in sources]
        assert all(AR.search(s["narration"]) for s in answer["steps"])
        report["checks"]["live_arabic_pdf_grounded_generation"]=True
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
        else:raise AssertionError("Arabic narration did not complete")
        report["trace"]=trace
        assert len({t["step"] for t in trace if t["audio"]=="playing"})==len(answer["steps"])
        assert any(a["status"]==200 and a["backend"]=="piper-neural" for a in audio),audio
        report["checks"]["arabic_neural_narration"]=True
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
            trimmed=OUT/"new-arabic-pdf-3d-trimmed.mp4"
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
