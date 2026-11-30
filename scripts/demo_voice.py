"""Real Vosk audio-stream and browser capture smoke test. Synthetic microphone only."""
import json,os,time,subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from browser_wait import wait_for
from demo_capture import start_capture,stop_capture,hold,board_visible,watch_lesson
out=Path(os.getenv("DECLIC_DEMO_OUT","demo-voice"))
out.mkdir(exist_ok=True)
audio=str(Path(os.environ["DECLIC_MIC_WAV"]).resolve())
record=os.getenv("DECLIC_RECORD_SPEECH")=="1"
rec=None
if record:
    video=out/"voice.mp4";rec=start_capture(video)
try:
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=not record,ignore_default_args=["--mute-audio"] if record else None,args=["--use-fake-device-for-media-stream","--use-fake-ui-for-media-stream","--use-file-for-fake-audio-capture="+audio,"--window-size=1920,1080","--kiosk","--autoplay-policy=no-user-gesture-required"])
        ctx=browser.new_context(permissions=["microphone"],no_viewport=True)
        page=ctx.new_page();errors=[];messages=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        def observe(ws):
            if ws.url.endswith("/api/studio/listen"):ws.on("framereceived",lambda m:messages.append(m if isinstance(m,str) else "binary"))
        page.on("websocket",observe)
        page.goto("http://127.0.0.1:8000")
        page.locator("#demo-login").click()
        wait_for(page,"state.user && state.speech?.fr && state.currentView")
        page.locator('[data-view="studio"]').click()
        expect(page.locator("#studio-advanced")).not_to_have_attribute("open","")
        page.locator("#studio-advanced > summary").click()
        page.locator("#studio-speech-engine").select_option("vosk")
        page.locator("#studio-auto-send").uncheck()
        page.locator("#studio-mic").click()
        expect(page.locator("#studio-status")).to_contain_text("Vosk",timeout=20000)
        wait_for(page,"document.querySelector('#studio-question').value.trim().length>2",timeout=25000)
        page.screenshot(path=str(out/"partial-transcript.png"))
        # Finish naturally or manually after enough virtual microphone speech.
        page.wait_for_timeout(7000)
        if "Stop" in page.locator("#studio-mic").inner_text():page.locator("#studio-mic").click()
        expect(page.locator("#studio-mic")).to_contain_text("Micro",timeout=15000)
        final=page.locator("#studio-question").input_value()
        events=[]
        for m in messages:
            try:events.append(json.loads(m))
            except (ValueError,TypeError):pass
        assert any(e.get("type")=="ready" for e in events),events
        assert any(e.get("type")=="partial" and e.get("text") for e in events),events
        assert any(e.get("type")=="final" and e.get("text") for e in events),events
        assert "bonjour" in final.casefold(),final
        assert not errors,errors
        page.screenshot(path=str(out/"final-transcript.png"))
        hold(page,"#studio-question",7000)
        (out/"browser.json").write_text(json.dumps({"transcript":final,"events":events,"errors":errors,"microphone":"synthetic WAV through Chromium virtual device"},ensure_ascii=False,indent=2))
        print("PASS real Vosk browser PCM stream and final transcript",final,flush=True)
        if record:
            # Use the recognized text itself. This is a local guide + Piper acceptance, not a cloud AI test.
            page.locator("#studio-generative").uncheck()
            page.locator("#studio-voice").check()
            page.locator("#studio-voice-engine").select_option("local")
            with page.expect_response(lambda r:r.url.endswith("/api/studio") and r.request.method=="POST",timeout=90000) as event:
                page.locator("#studio-send").click()
                board_visible(page,"#studio-svg")
            lesson=event.value.json()
            assert event.value.status==200 and lesson.get("steps"),lesson
            wait_for(page,"document.querySelector('#studio-svg').dataset.audio==='playing'",timeout=60000)
            assert page.locator("#studio-svg").get_attribute("data-voice-backend")=="piper-neural"
            watch_lesson(page,out/"voice-lesson-visibility.json")
            # Rewind through the real controls before the interruption demonstrations.
            while page.locator("#studio-prev").is_enabled():page.locator("#studio-prev").click()
            page.locator("#studio-play").click()
            board_visible(page,"#studio-svg")
            wait_for(page,"document.querySelector('#studio-svg').dataset.audio==='playing'",timeout=60000)
            page.wait_for_timeout(1800)
            page.screenshot(path=str(out/"narration.png"))
            page.locator("#studio-interrupt").click()
            expect(page.locator("#studio-svg")).to_have_attribute("data-audio","stopped")
            page.screenshot(path=str(out/"interrupted.png"))
            (out/"voice.json").write_text(json.dumps({"backend":"piper-neural","lesson_mode":lesson.get("mode"),"recognized_question":final,"manual_interrupt":True,"physical_microphone":False},ensure_ascii=False,indent=2))
            print("PASS original app neural speech and manual interruption",flush=True)
            # Start another narration, then capture a virtual utterance while it plays.
            # This exercises actual overlapping input/output, not a mocked transcript.
            page.locator("#studio-play").click()
            wait_for(page,"document.querySelector('#studio-svg').dataset.audio==='playing'",timeout=60000)
            page.locator("#studio-overlap").click()
            board_visible(page,"#studio-svg")
            expect(page.locator("#studio-svg")).to_have_attribute("data-spoken-interrupt","true",timeout=25000)
            expect(page.locator("#studio-svg")).to_have_attribute("data-audio","stopped")
            wait_for(page,"document.querySelector('#studio-mic').textContent.includes('Micro')",timeout=20000)
            spoken=page.locator("#studio-question").input_value()
            assert "bonjour" in spoken.casefold(),spoken
            page.screenshot(path=str(out/"spoken-interruption.png"))
            (out/"overlap.json").write_text(json.dumps({"recognized_question":spoken,"automatic_spoken_interrupt":True,"virtual_microphone":True},ensure_ascii=False,indent=2))
            print("PASS overlapping Vosk speech and automatic narration interruption",spoken,flush=True)
            hold(page,"#studio-question",8500)
        ctx.close();browser.close()

finally:
    if rec:
        stop_capture(rec,video)
