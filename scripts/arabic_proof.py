"""Arabic browser acceptance; real AI and original app audio; no mock model outputs."""
import json,re,os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from browser_wait import wait_for
from demo_capture import start_capture,stop_capture,hold,board_visible,watch_lesson
OUT=Path("arabic-proof");OUT.mkdir(exist_ok=True)
AR=re.compile(r"[\u0600-\u06ff]")
base="http://127.0.0.1:8000"
checks={};errors=[]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=False,ignore_default_args=["--mute-audio"],args=["--kiosk","--window-size=1920,1080","--window-position=0,0","--autoplay-policy=no-user-gesture-required","--use-fake-device-for-media-stream","--use-fake-ui-for-media-stream","--use-file-for-fake-audio-capture="+str((OUT/"mic.wav").resolve())])
    ctx=browser.new_context(no_viewport=True,permissions=["microphone"],reduced_motion="no-preference")
    page=ctx.new_page()
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(base);video=OUT/"arabic.mp4";capture=start_capture(video)
    try:
        page.locator("#demo-login").click()
        expect(page.locator("#auth-overlay")).to_be_hidden()
        for lang in ("en","ar"):
            page.locator("#language").click()
            expect(page.locator("html")).to_have_attribute("lang",lang)
        expect(page.locator("html")).to_have_attribute("dir","rtl")
        expect(page.locator('[data-view="dashboard"]')).to_contain_text("لوحة التحكم")
        checks["rtl"]=True
        hold(page,"#view-dashboard",6500)
        page.reload()
        expect(page.locator("html")).to_have_attribute("lang","ar")
        expect(page.locator("html")).to_have_attribute("dir","rtl")
        wait_for(page,"state.user && state.speech?.ar",timeout=45000)
        checks["persisted_locale"]=True
        page.locator('[data-view="studio"]').click()
        expect(page.locator("#studio-advanced")).not_to_have_attribute("open","")
        page.locator("#studio-advanced > summary").click()
        selector=page.locator("#studio-speech-engine")
        expect(selector.locator('option[value="vosk"]')).to_be_enabled()
        if selector.input_value()!="vosk":selector.select_option("vosk")
        expect(selector).to_have_value("vosk")
        checks["locale_speech_selector"]=True
        page.locator("#studio-auto-send").uncheck()
        page.locator("#studio-mic").click()
        wait_for(page,"document.querySelector('#studio-question').value.trim().length>2",timeout=40000)
        page.wait_for_timeout(6500)
        if "Stop" in page.locator("#studio-mic").inner_text():page.locator("#studio-mic").click()
        expect(page.locator("#studio-mic")).to_contain_text("Micro",timeout=15000)
        transcript=page.locator("#studio-question").input_value()
        assert AR.search(transcript),transcript
        (OUT/"transcript.json").write_text(json.dumps({"text":transcript,"input":"synthetic Arabic utterance through Chromium virtual microphone"},ensure_ascii=False,indent=2))
        checks["arabic_asr"]=True
        hold(page,"#studio-question",7500)
        page.locator("#studio-generative").check()
        page.locator("#studio-consent").check()
        page.locator("#studio-voice").check()
        page.locator("#studio-voice-engine").select_option("local")
        mode=page.locator("#studio-ai-mode")
        if mode.input_value()!="cloud":mode.select_option("cloud")
        lesson={}
        attempts=[]
        for question in ("اشرح كيف تؤثر قوة الجاذبية على سقوط الأجسام مع رسم متحرك","اشرح الفرق بين السرعة والتسارع باستخدام رسم متحرك بسيط","اشرح دورة الماء في الطبيعة مع رسم متحرك"):
            page.locator("#studio-question").fill(question)
            with page.expect_response(lambda r:r.url.endswith("/api/studio") and r.request.method=="POST",timeout=150000) as event:
                page.locator("#studio-send").click()
                board_visible(page,"#studio-svg")
            lesson=event.value.json()
            attempts.append({"status":event.value.status,"mode":lesson.get("mode"),"visual_mode":lesson.get("visual_mode"),"provider":lesson.get("provider")})
            expect(page.locator("#studio-send")).to_be_enabled(timeout=15000)
            if lesson.get("visual_mode")=="generated" and lesson.get("mode")=="live_ai" and all(AR.search(s["narration"]) for s in lesson["steps"]):break
            page.locator("#studio-clear").click()
        (OUT/"lesson.json").write_text(json.dumps({"attempts":attempts,"lesson":lesson},ensure_ascii=False,indent=2))
        assert lesson.get("visual_mode")=="generated" and lesson.get("mode")=="live_ai" and all(AR.search(s["narration"]) for s in lesson["steps"]),attempts
        watch_lesson(page,OUT/"whiteboard-visibility.json")
        assert page.locator("#studio-svg").get_attribute("data-voice-backend")=="piper-neural"
        checks["arabic_ai_animation"]=True;checks["arabic_neural_audio"]=True
        page.locator('[data-view="quiz"]').click()
        page.locator("#quiz-kind").select_option("conceptual")
        page.locator("#quiz-count").select_option("6")
        with page.expect_response(lambda r:r.url.endswith("/api/quizzes") and r.request.method=="POST",timeout=30000) as event:
            page.locator("#quiz-start").click()
        quiz=event.value.json()
        assert event.value.status==201 and all(AR.search(q["prompt"]) for q in quiz["questions"]),quiz
        checks["arabic_quiz"]=True
        hold(page,"#quiz-questions",7500)
        page.locator("#language").click()
        expect(page.locator("html")).to_have_attribute("lang","fr")
        expect(page.locator("html")).to_have_attribute("dir","ltr")
        page.locator("#language").click()
        expect(page.locator("html")).to_have_attribute("lang","en")
        checks["switch_back"]=True
        assert not errors,errors
    finally:
        (OUT/"results.json").write_text(json.dumps({"checks":checks,"errors":errors},ensure_ascii=False,indent=2))
        stop_capture(capture,video);ctx.close();browser.close()
assert len(checks)==8,checks
