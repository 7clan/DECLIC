"""Real browser acceptance, synthetic course fixture, no fabricated AI results.
Playwright video is UI-only, not a voice acceptance recording."""
import json,os
from pathlib import Path
from browser_wait import wait_for
from demo_capture import start_capture,stop_capture,hold
import fitz
from playwright.sync_api import sync_playwright,expect
OUT=Path(os.getenv("DECLIC_DEMO_OUT","demo-learning"));OUT.mkdir(exist_ok=True)
base="http://127.0.0.1:8000"
checks={}
pdf=fitz.open()
facts=[
"Photosynthesis converts light energy into chemical energy using chlorophyll in plants.",
"Cellular respiration releases usable energy from glucose through a series of biochemical reactions.",
"DNA replication creates a complementary copy of genetic information before cell division.",
"Ribosomes synthesize proteins by translating messenger RNA sequences into amino acid chains.",
"Osmosis moves water across a selectively permeable membrane toward higher solute concentration.",
"Enzymes accelerate biochemical reactions by reducing the activation energy required for the reaction.",
"Meiosis reduces chromosome number by half and generates genetically diverse reproductive cells.",
"Natural selection changes inherited trait frequencies when organisms differ in reproductive success.",
"Diffusion moves particles from higher concentration toward lower concentration without energy input.",
"Transcription produces an RNA molecule using DNA as a template for complementary base pairing.",
"Mitochondria generate adenosine triphosphate through oxidative phosphorylation during aerobic respiration.",
"Homeostasis maintains stable internal conditions despite changes in the external environment."]
for fact in facts:
    p=pdf.new_page();p.insert_textbox((40,50,550,300),fact+" "+fact,fontsize=14)
file=OUT/"synthetic-biology.pdf";pdf.save(file);pdf.close()
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=False,ignore_default_args=["--mute-audio"],args=["--kiosk","--window-size=1920,1080","--window-position=0,0"])
    ctx=browser.new_context(no_viewport=True)
    page=ctx.new_page()
    video=OUT/"learning.mp4";rec=start_capture(video)
    try:
        page.goto(base)
        page.locator("#demo-login").click()
        expect(page.locator("#auth-overlay")).to_be_hidden()
        page.locator('[data-view="lab"]').click()
        page.locator("#course-lab-mechanics").click()
        page.locator("#advanced-length").scroll_into_view_if_needed()
        page.get_by_role("button",name="Calculate / Calculer").click()
        expect(page.get_by_text("Support 0 m:",exact=False)).to_be_visible(timeout=20000)
        expect(page.get_by_text("Deflection (mm)",exact=False)).to_be_visible()
        page.get_by_role("button",name="Add load",exact=True).click()
        expect(page.get_by_role("button",name="Remove load 2",exact=True)).to_be_visible()
        page.get_by_role("button",name="Calculate / Calculer").click()
        expect(page.get_by_text("Support 0 m:",exact=False)).to_contain_text("8.500")
        page.get_by_role("button",name="Remove load 2",exact=True).click()
        page.get_by_role("button",name="Calculate / Calculer").click()
        expect(page.get_by_text("Support 0 m:",exact=False)).to_contain_text("6.000")
        checks["beam_ui"]=True
        hold(page,"#advanced-length",5000)
        hold(page,"#view-lab svg[aria-label='Beam model preview']",6500)
        page.get_by_role("button",name="Linear triangle",exact=True).click()
        hold(page,"#view-lab svg[aria-label='Truss geometry']",6000)
        page.get_by_role("button",name="Analyze truss",exact=True).click()
        expect(page.locator("#truss-results")).to_contain_text("Yielded members: 0")
        hold(page,"#truss-results",8500)
        page.get_by_role("button",name="Bilinear triangle",exact=True).click()
        page.get_by_role("button",name="Analyze truss",exact=True).click()
        expect(page.locator("#truss-results")).to_contain_text("Yielded members: 2")
        checks["bilinear_truss"]=True
        page.screenshot(path=str(OUT/"truss.png"),full_page=True)
        hold(page,"#truss-results",8500)
        page.screenshot(path=str(OUT/"beam.png"),full_page=True)
        hold(page,"#advanced-length",8500)
        page.locator('[data-view="library"]').click()
        page.locator("#course-file").set_input_files(str(file))
        with page.expect_response(lambda r:r.url.endswith("/api/documents") and r.request.method=="POST",timeout=60000) as event:
            page.locator('#upload-form button[type="submit"]').click()
        document=event.value.json();assert event.value.status==201,document
        checks["pdf_upload"]=True
        did=document["id"]
        # Real browser failure/recovery: abort only reading events, allow the reader itself.
        events="**/api/documents/"+did+"/events"
        page.route(events,lambda route:route.abort())
        page.locator('[data-open-doc="'+did+'"]').click()
        expect(page.locator("#reader")).to_be_visible()
        wait_for(page,"Object.keys(localStorage).some(k=>k.startsWith('declic-reading:'))")
        queued=page.evaluate("Object.keys(localStorage).filter(k=>k.startsWith('declic-reading:')).map(k=>JSON.parse(localStorage.getItem(k)))")
        queued_ids={e["payload"]["session_id"] for e in queued if e["document"]==did}
        assert queued_ids,queued
        token=page.evaluate("state.token")
        def analytics():
            r=page.request.get(base+"/api/documents/"+did+"/analytics",headers={"Authorization":"Bearer "+token})
            assert r.ok,r.status
            return r.json()
        baseline={s["session_id"] for s in analytics()["sessions"]}
        assert queued_ids-baseline,"No new session queued"
        page.screenshot(path=str(OUT/"reading-queued.png"),full_page=True)
        hold(page,"#reader",8500)
        page.unroute(events)
        # Reload proves recovery survives the browser document lifecycle.
        page.reload()
        expect(page.locator("#auth-overlay")).to_be_hidden()
        wait_for(page,"!Object.keys(localStorage).some(k=>k.startsWith('declic-reading:'))",timeout=45000)
        recovered={s["session_id"] for s in analytics()["sessions"]}
        assert queued_ids<=recovered,(queued_ids,recovered)
        page.locator('[data-view="library"]').click()
        page.locator('[data-open-doc="'+did+'"]').click()
        expect(page.locator("#reader-stats")).to_contain_text(str(len(recovered)+1)+" sessions",timeout=30000)
        checks["reading_recovery"]=True
        page.screenshot(path=str(OUT/"reading-recovered.png"),full_page=True)
        hold(page,"#reader-stats",8500)
        page.locator('[data-view="quiz"]').click()
        expect(page.locator("#quiz-document option").filter(has_text="synthetic-biology.pdf")).to_have_count(1)
        page.locator("#quiz-document").select_option(document["id"])
        page.locator("#quiz-kind").select_option("course_ai")
        page.locator("#quiz-count").select_option("12")
        mode=page.locator("#quiz-ai-mode")
        if mode.input_value()!="cloud":
            expect(mode).to_be_enabled()
            mode.select_option("cloud")
        expect(mode).to_have_value("cloud")
        page.locator("#quiz-consent").check()
        with page.expect_response(lambda r:r.url.endswith("/api/quizzes") and r.request.method=="POST",timeout=480000) as event:
            page.locator("#quiz-start").click()
        result=event.value.json()
        (OUT/"live-quiz.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
        assert event.value.status==201,result
        meta=result["metadata"]
        assert meta.get("provider") in ("gemini","openrouter","bazaarlink","groq","cloudflare","nvidia","ollama_cloud"),meta
        assert meta.get("successful_batches",0)>=2,meta
        assert meta.get("covered_pages",0)>=2,meta
        assert len(result["questions"])>6,meta
        checks["live_multibatch_quiz"]=True
        expect(page.locator("#quiz-form")).to_be_visible()
        page.screenshot(path=str(OUT/"quiz.png"),full_page=True)
        hold(page,"#quiz-questions",8500)
        for sel in page.locator("#quiz-questions select").all():
            sel.scroll_into_view_if_needed()
            sel.select_option(index=1)
            page.wait_for_timeout(1300)
        with page.expect_response(lambda r:"/submit" in r.url and r.request.method=="POST") as event:
            page.locator('#quiz-form button[type="submit"]').click()
        score=event.value.json();assert event.value.status==200,score
        checks["quiz_submission"]=True
        hold(page,"#quiz-results",10000)
        page.locator('[data-view="profile"]').click()
        expect(page.locator("#course-review-list")).to_contain_text("synthetic-biology.pdf")
        checks["course_review"]=True
        # Optional AI topic labels do not gate successful generation.
        labels=[q.get("concept") for q in result["questions"] if q.get("concept")]
        if labels:
            expect(page.locator("#course-review-list")).to_contain_text(labels[0])
        (OUT/"concept-labels.json").write_text(json.dumps({"labels":labels,"observed_in_profile":bool(labels)},ensure_ascii=False,indent=2))
        page.screenshot(path=str(OUT/"review.png"),full_page=True)
        hold(page,"#course-review-list",8500)
        page.locator('[data-view="quiz"]').click()
        page.locator("#quiz-document").select_option(did)
        page.locator("#quiz-consent").check()
        page.locator("#formative-page").fill("1")
        with page.expect_response(lambda r:r.url.endswith("/api/formative") and r.request.method=="POST",timeout=90000) as event:
            page.locator("#formative-start").click()
        task=event.value.json();assert event.value.status==201,task
        assert task["provider"] in ("gemini","openrouter","bazaarlink","groq","cloudflare","nvidia","ollama_cloud"),task
        expect(page.locator("#formative-form")).to_be_visible()
        # Printed-photo fixture exercises real OCR; it is not handwriting validation.
        from PIL import Image, ImageDraw, ImageFont
        photo=Image.new("RGB",(1800,300),"white")
        ImageDraw.Draw(photo).text((40,60),"Plants transform sunlight into stored chemical energy\\nusing chlorophyll.",fill="black",font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",42))
        image_path=OUT/"answer-photo.png";photo.save(image_path)
        page.locator("#formative-photo").set_input_files(str(image_path))
        page.locator("#formative-transcribe").click()
        expect(page.locator("#formative-answer")).to_have_value(__import__("re").compile(".*chlorophyll.*",__import__("re").DOTALL|__import__("re").IGNORECASE),timeout=20000)
        checks["photo_ocr"]=True
        page.screenshot(path=str(OUT/"photo-ocr.png"),full_page=True)
        hold(page,"#formative-answer",8500)
        page.locator("#formative-answer").fill("Plants transform sunlight into stored chemical energy using chlorophyll.")
        with page.expect_response(lambda r:"/api/formative/" in r.url and r.url.endswith("/respond"),timeout=90000) as event:
            page.locator('#formative-form button[type="submit"]').click()
        feedback=event.value.json();assert event.value.status==200,feedback
        assert len(feedback["criteria"])>=2 and feedback["provider"] in ("gemini","openrouter","bazaarlink","groq","cloudflare","nvidia","ollama_cloud"),feedback
        (OUT/"formative.json").write_text(json.dumps({"task":task,"feedback":feedback},ensure_ascii=False,indent=2))
        expect(page.locator("#formative-feedback")).to_contain_text(feedback["next_step"])
        checks["live_formative_feedback"]=True
        page.screenshot(path=str(OUT/"formative.png"),full_page=True)
        hold(page,"#formative-feedback",8500)
        page.locator('[data-view="profile"]').click()
        expect(page.locator("#course-review-list")).to_contain_text("AI feedback:")
        checks["topic_review"]=True
        page.screenshot(path=str(OUT/"topic-review.png"),full_page=True)
        hold(page,"#course-review-list",8500)
    finally:
        (OUT/"results.json").write_text(json.dumps(checks,indent=2))
        stop_capture(rec,video)
        ctx.close();browser.close()
assert len(checks)==10,checks
