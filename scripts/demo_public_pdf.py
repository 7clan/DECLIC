"""Public-source end-to-end recording. No generated PDF fixtures or mocked AI.
Run against the current checked-out application; preserve unsuccessful stages.
"""
import hashlib,json,math,os,re,subprocess,traceback
from pathlib import Path
import fitz
from playwright.sync_api import sync_playwright,expect
from browser_wait import wait_for
from demo_capture import start_capture,stop_capture,hold,board_visible,watch_lesson

OUT=Path("public-pdf-proof")
OUT.mkdir(exist_ok=True)
PDF=Path(os.environ["DECLIC_PUBLIC_PDF"])
URL="https://web.mit.edu/course/16/16.unified/www/SPRING/materials/Lectures/M4.3-Unified09.pdf"
BASE="http://127.0.0.1:8000"
report={"commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"source_url":URL,"pdf_sha256":hashlib.sha256(PDF.read_bytes()).hexdigest(),"checks":{},"evidence":{},"failures":{},"browser_errors":[]}
checks=report["checks"]
evidence=report["evidence"]
with fitz.open(PDF) as pdf:
    report["pdf_pages"]=len(pdf)
    source_text=pdf[23].get_text()
    assert "M4.3-19" in source_text and "mid-span" in source_text,source_text
    evidence["target_page"]=24
    evidence["source_text"]=source_text

with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=False,ignore_default_args=["--mute-audio"],args=["--kiosk","--window-size=1920,1080","--window-position=0,0","--autoplay-policy=no-user-gesture-required"])
    ctx=browser.new_context(no_viewport=True)
    page=ctx.new_page()
    page.on("pageerror",lambda e:report["browser_errors"].append(str(e)))
    page.on("dialog",lambda d:d.accept())
    audio=[]
    page.on("response",lambda r:audio.append({"status":r.status,"backend":r.headers.get("x-studio-voice")}) if r.url.endswith("/api/studio/audio") else None)
    video=OUT/"public-pdf.mp4"
    rec=start_capture(video)
    def stage(name,action):
        print("START",name,flush=True)
        try:
            action()
            checks[name]=True
            print("PASS",name,flush=True)
        except Exception as e:
            checks[name]=False
            report["failures"][name]={"error":str(e),"traceback":traceback.format_exc()}
            print("FAIL",name,str(e),flush=True)
            page.screenshot(path=str(OUT/(name+"-failure.png")),full_page=True)
            page.wait_for_timeout(6500)
        finally:
            (OUT/"results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    def screenshot(name,selector):
        hold(page,selector,6500)
        page.screenshot(path=str(OUT/(name+".png")),full_page=True)
    def ask(question):
        page.locator("#studio-question").fill(question)
        with page.expect_response(lambda r:r.url.endswith("/api/studio") and r.request.method=="POST",timeout=185000) as ev:
            page.locator("#studio-send").click()
        result=ev.value.json()
        expect(page.locator("#studio-send")).to_be_enabled(timeout=20000)
        assert ev.value.status==200,(ev.value.status,result)
        return result
    def current_values(plan,prefix):
        return {v["id"]:float(page.locator("#"+prefix+v["id"]).input_value()) for v in plan["variables"]}
    def change_one(plan,prefix,selector):
        before=page.locator(selector).inner_text()
        for v in plan["variables"]:
            if v["id"]==plan.get("clock") or v["min"]==v["max"]:continue
            slider=page.locator("#"+prefix+v["id"])
            slider.focus()
            for key in ("Home","End"):
                slider.press(key)
                page.wait_for_timeout(1200)
                after=page.locator(selector).inner_text()
                if after!=before and "undefined" not in after.lower():return {"variable":v["id"],"before":before,"after":after,"values":current_values(plan,prefix)}
                # Restore failed trial edits before selecting a different slider.
                slider.fill(str(v["value"]))
                page.wait_for_timeout(200)
        raise AssertionError("No meaningful variable changed the output")
    try:
        page.goto(BASE)
        page.locator("#demo-login").click()
        expect(page.locator("#auth-overlay")).to_be_hidden()
        wait_for(page,"state.user && state.aiEnabled && !state.labBusy",timeout=45000)
        if page.evaluate("state.language")=="fr":page.locator("#language").click()
        def upload():
            page.locator('[data-view="library"]').click()
            page.locator("#course-file").set_input_files(str(PDF))
            with page.expect_response(lambda r:r.url.endswith("/api/documents") and r.request.method=="POST",timeout=90000) as ev:
                page.locator('#upload-form button[type="submit"]').click()
            document=ev.value.json()
            evidence["document"]=document
            assert ev.value.status==201,document
            assert document["page_count"]==report["pdf_pages"] and document["indexed_pages"]>0
            did=document["id"]
            wait_for(page,"state.reader && state.reader.id === "+json.dumps(did)+" && !state.readerLoading",timeout=45000)
            # Navigate with the existing reader function, then actually inspect the source in the UI.
            page.evaluate("readerPage(23,true)")
            wait_for(page,"state.reader && state.reader.page===23 && !state.readerLoading",timeout=45000)
            expect(page.locator("#reader-page")).to_contain_text("24 /")
            screenshot("01-original-pdf-page24","#reader-image")
            page.locator("#text-page").click()
            expect(page.locator("#reader-text")).to_contain_text("M4.3-19",timeout=15000)
            evidence["indexed_page24"]=page.locator("#reader-text").inner_text()
            screenshot("02-indexed-original-text","#reader-text")
        stage("original_pdf_uploaded_and_indexed",upload)
        did=evidence.get("document",{}).get("id")
        if not did:raise RuntimeError("Upload unavailable; dependent tests cannot use source")
        def configure_studio():
            page.locator('[data-view="studio"]').click()
            expect(page.locator("#studio-advanced")).not_to_have_attribute("open","")
            page.locator("#studio-advanced > summary").click()
            page.locator("#studio-source-settings > summary").click()
            page.locator("#studio-consent").check()
            page.locator("#studio-generative").check()
            page.locator("#studio-voice").check()
            page.locator("#studio-voice-engine").select_option("local")
            mode=page.locator("#studio-ai-mode")
            if mode.input_value()!="cloud":mode.select_option("cloud")
            expect(page.locator("#studio-document option").filter(has_text="MIT-Unit-M4-3")).to_have_count(1,timeout=20000)
            page.locator("#studio-document").select_option(did)
            page.locator("#studio-deep-context").check()
            page.locator("#studio-page-images").check()
            page.locator("#studio-visual-mode").select_option("cloud")
            screenshot("02b-studio-selected-pdf","#studio-document-controls")
            page.locator("#studio-source-page").select_option("23")
            page.locator("#studio-question").fill("Explain the diagram on page 24")
        stage("studio_configuration",configure_studio)
        def inspect_mode(visual_mode):
                page.locator("#studio-visual-mode").select_option(visual_mode)
                with page.expect_response(lambda r:r.url.endswith("/api/studio/visual-inspect") and r.request.method=="POST",timeout=70000) as event:
                    page.locator("#studio-visual-inspect").click()
                v=event.value.json()
                evidence["visual_"+visual_mode]=v
                assert event.value.status==200,v
                expect(page.locator("#studio-visual-inspect")).to_be_enabled(timeout=10000)
                expect(page.locator("#studio-vision-preview")).to_be_visible(timeout=15000)
                screenshot("visual-"+visual_mode,"#studio-vision-overlay")
                screenshot("visual-summary-"+visual_mode,"#studio-visual-report")
                if visual_mode=="local":
                    assert v["visual"]["used"]==["local_cv"] and not v["visual"]["cloud"],v
                    assert v["visual"]["local"]["opencv_status"]=="ok" and v["visual"]["local"]["vector_paths"]>0,v
                elif visual_mode=="auto":
                    assert "local_cv" in v["visual"]["used"] and v["visual"]["cloud_reason"],v
                else:
                    assert "cloud_vision" in v["visual"]["used"],{"visual":v["visual"]}
                    checks["fresh_cloud_vision"]=not v["visual"]["cloud"].get("cached",False)

        for visual_mode in ("local","auto","cloud"):
            stage("visual_"+visual_mode,lambda v=visual_mode:inspect_mode(v))
        def studio():
            page.locator("#studio-source-page").select_option("")
            page.locator("#studio-visual-mode").select_option("auto")
            q="Using the selected MIT lecture Unit M4-3, Figure M4.3-19, page 24, free body diagram of simply-supported beam with mid-span load: explain the support reactions and equilibrium. Then use a new example: span 8 m, central downward load 12 kN, no distributed load. Draw the free-body diagram and calculate both reactions."
            result=ask(q)
            evidence["studio_lesson"]=result
            assert result.get("mode")=="live_ai",result
            assert result.get("sources") and result["sources"][0]["page"]==23 and all(s["document_id"]==did for s in result["sources"]),result.get("sources")
            retrieval=result["retrieval"]
            evidence["retrieval"]=retrieval
            assert retrieval["document_id"]==did and 24 in retrieval["requested_pages"]
            assert len(result["sources"])>3 or retrieval["context_characters"]>3000,retrieval
            expect(page.locator("#studio-sources")).to_contain_text("p. 24")
            checks["original_generated_animation"]=result.get("visual_mode")=="generated"
            watch_lesson(page,OUT/"lesson-visibility.json",timeout=240)
            assert any(a["status"]==200 and a["backend"] for a in audio),audio
            screenshot("03-source-linked-lesson","#studio-svg")
            screenshot("03b-retrieval-status","#studio-retrieval-status")
            checks["semantic_search_live"]=bool(retrieval.get("semantic_model"))
            checks["ai_context_planning_live"]=retrieval.get("additional_context") is not None
            checks["actual_page_image_sent_and_analyzed"]=bool(retrieval.get("page_images")) and retrieval["page_images"][0]["page"]==24
            # Record retrieval availability separately; do not skip the experiment
            # if a provider was temporarily unavailable during retrieval.
            assert checks["original_generated_animation"],result.get("visual_mode")
        stage("studio_live_pdf_grounded_visual_and_audio",studio)
        def experiment():
            assert evidence.get("studio_lesson",{}).get("mode")=="live_ai","No genuine lesson to create experiment from"
            page.locator("#experiment-open").click()
            with page.expect_response(lambda r:r.url.endswith("/api/studio/experiment") and r.request.method=="POST",timeout=220000) as ev:
                page.locator("#experiment-custom").click()
            data=ev.value.json()
            evidence["studio_experiment"]=data
            assert ev.value.status==200,data
            assert data["retrieval"]["document_id"]==did and data["sources"][0]["page"]==23 and all(s["document_id"]==did for s in data["sources"]),data["retrieval"]
            expect(page.locator("#experiment-custom")).to_be_enabled(timeout=20000)
            expect(page.locator("#experiment-title")).to_have_text(data["plan"]["title"])
            expect(page.locator("#experiment-status")).to_contain_text("AI illustrative model")
            screenshot("04-custom-experiment","#experiment-board")
            plan=data["plan"]
            evidence["experiment_baseline_values"]=current_values(plan,"experiment-var-")
            evidence["experiment_baseline_outputs"]=page.locator("#experiment-outputs").inner_text()
            evidence["experiment_edit"]=change_one(plan,"experiment-var-","#experiment-outputs")
            screenshot("05-custom-experiment-changed","#experiment-board")
            screenshot("06-custom-experiment-output","#experiment-outputs")
            page.locator("#experiment-ask").click()
            follow=page.locator("#studio-question").input_value()
            evidence["follow_up_question"]=follow
            assert follow.strip()
            result=ask(follow)
            evidence["follow_up"]=result
            assert result.get("mode")=="live_ai",result
            assert result["retrieval"]["document_id"]==did and result["sources"][0]["page"]==23,result["retrieval"]
            expect(page.locator("#studio-svg")).to_have_attribute("data-snapshot","experiment")
            watch_lesson(page,OUT/"follow-up-visibility.json",timeout=240)
            screenshot("07-follow-up-answer","#studio-svg")
        stage("studio_custom_experiment_and_live_follow_up",experiment)
        def course_lab():
            page.locator('[data-view="lab"]').click()
            page.locator("#course-lab-courses").click()
            sel=page.locator("#course-lab-document")
            if sel.input_value()!=did:sel.select_option(did)
            expect(page.locator("#course-lab-page")).to_be_visible(timeout=20000)
            page.locator("#course-lab-page").select_option("23")
            page.locator("#course-lab-topic").fill("Figure M4.3-19: simply-supported beam with mid-span point load. Investigate support reactions as load position and force change. Use a span of 8 m and a 12 kN central downward load as a new illustrative example, then vary position.")
            page.locator("#course-lab-consent").check()
            with page.expect_response(lambda r:r.url.endswith("/api/course-labs") and r.request.method=="POST",timeout=150000) as ev:
                page.locator("#course-lab-generate").click()
            data=ev.value.json()
            evidence["course_lab"]=data
            assert ev.value.status==201,data
            assert data["provider"]!="local_formula" and data["document_id"]==did
            assert data["sources"] and all(s["document_id"]==did and s["page"]==23 for s in data["sources"]),data["sources"]
            expect(page.locator("#course-lab-title")).to_have_text(data["plan"]["title"],timeout=20000)
            page.locator("#course-lab-workbench details summary").click()
            screenshot("08-course-lab-source","#course-lab-workbench details")
            screenshot("09-course-lab-model","#course-lab-board")
            page.locator("#course-lab-hypothesis").fill("Moving a point load toward one support increases that support's share of the reaction.")
            page.locator("#course-lab-observation").fill("Baseline trial.")
            page.locator("#course-lab-record").click()
            expect(page.locator("#course-lab-trials article")).to_have_count(1)
            evidence["course_lab_edit"]=change_one(data["plan"],"lab-var-","#course-lab-outputs")
            screenshot("10-course-lab-edited","#course-lab-board")
            page.locator("#course-lab-observation").fill("Changed one input; compare the computed outputs.")
            page.locator("#course-lab-record").click()
            expect(page.locator("#course-lab-trials article")).to_have_count(2)
            screenshot("11-course-lab-trials","#course-lab-trials")
            token=page.evaluate("state.token")
            saved=page.request.get(BASE+"/api/course-labs/"+data["id"],headers={"Authorization":"Bearer "+token}).json()
            evidence["course_lab_saved"]=saved
            assert len(saved["trials"])==2 and saved["trials"][0]["outputs"]!=saved["trials"][1]["outputs"],saved
        stage("statics_course_lab_exact_pdf_page_and_trials",course_lab)
        def mechanics():
            # These are new numerical examples, not numerical values in the PDF.
            # This mechanics tool is independent of PDF retrieval; manually apply its geometry.
            page.locator('[data-view="lab"]').click()
            page.locator("#course-lab-mechanics").click()
            page.get_by_label("Beam preset").select_option("Simply supported")
            def calculate(name,expected):
                with page.expect_response(lambda r:r.url.endswith("/api/lab/advanced-beam") and r.request.method=="POST",timeout=30000) as ev:
                    page.get_by_role("button",name="Calculate / Calculer").click()
                data=ev.value.json()
                evidence[name]={"input":ev.value.request.post_data_json,"output":data}
                assert ev.value.status==200,data
                actual=[r["vertical_kn"] for r in sorted(data["reactions"],key=lambda r:r["x"])]
                assert len(actual)==2 and all(math.isclose(a,b,rel_tol=1e-6,abs_tol=1e-6) for a,b in zip(actual,expected)),actual
                expect(page.get_by_text("Support 0 m:",exact=False)).to_contain_text(f"{expected[0]:.3f}")
                expect(page.get_by_text("Support 8 m:",exact=False)).to_contain_text(f"{expected[1]:.3f}")
                screenshot(name+"-diagram","#view-lab svg[aria-label='Beam model preview']")
                page.get_by_text("Support 0 m:",exact=False).scroll_into_view_if_needed()
                page.wait_for_timeout(6500)
                page.screenshot(path=str(OUT/(name+"-reactions.png")),full_page=True)
                screenshot(name+"-moment","#view-lab svg[aria-label='Moment (kN·m)']")
            calculate("12-midspan", [6,6])
            page.get_by_label("Position (m) 1",exact=True).fill("2")
            page.get_by_label("Position (m) 1",exact=True).press("Tab")
            calculate("13-off-center",[9,3])
        stage("deterministic_statics_manual_pdf_example",mechanics)
    finally:
        report["audio_responses"]=audio
        (OUT/"results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
        stop_capture(rec,video);ctx.close();browser.close()
        # Track presence is insufficient: check actual audio signal strength.
        probe=subprocess.run(["ffmpeg","-hide_banner","-i",str(video),"-vn","-af","volumedetect","-f","null","-"],capture_output=True,text=True)
        peak=re.search(r"max_volume: ([^ ]+) dB",probe.stderr)
        report["recording_peak_db"]=peak.group(1) if peak else None
        checks["audible_recording"]=bool(peak and float(peak.group(1))>-45)
        (OUT/"results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
print("PUBLIC_PDF_RESULTS",json.dumps({"checks":checks,"failures":{k:v["error"] for k,v in report["failures"].items()},"commit":report["commit"]},ensure_ascii=False),flush=True)
assert len(checks)==15 and all(checks.values()) and not report["browser_errors"],checks
