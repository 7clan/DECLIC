"""Actual Vosk recognition of two utterances on ONE browser microphone socket."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from browser_wait import wait_for
from demo_capture import start_capture,stop_capture,hold,board_visible
OUT=Path("duplex-proof");checks={};errors=[];messages=[];connections=[]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=False,ignore_default_args=["--mute-audio"],args=["--kiosk","--window-size=1920,1080","--window-position=0,0","--autoplay-policy=no-user-gesture-required","--use-fake-device-for-media-stream","--use-fake-ui-for-media-stream","--use-file-for-fake-audio-capture="+str((OUT/"mic.wav").resolve())])
    ctx=browser.new_context(no_viewport=True,permissions=["microphone"])
    page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
    def socket(ws):
        if not ws.url.endswith("/api/studio/listen"):return
        connections.append(ws.url)
        def frame(data):
            if not isinstance(data,str):return
            try:messages.append(json.loads(data))
            except ValueError:pass
        ws.on("framereceived",frame)
    page.on("websocket",socket)
    page.goto("http://127.0.0.1:8000");rec=start_capture(OUT/"duplex.mp4")
    try:
        page.locator("#demo-login").click();expect(page.locator("#auth-overlay")).to_be_hidden()
        if page.evaluate("state.language")=="fr":page.locator("#language").click()
        wait_for(page,"state.user && state.speech?.en",timeout=45000)
        page.locator('[data-view="studio"]').click()
        page.locator("#studio-consent").check();page.locator("#studio-generative").check();page.locator("#studio-voice").check();page.locator("#studio-voice-engine").select_option("local")
        # Start a genuine model-generated lesson before enabling the persistent microphone.
        page.locator("#studio-question").fill("Explain gravity and falling objects with several animated steps.")
        with page.expect_response(lambda r:r.url.endswith("/api/studio") and r.request.method=="POST",timeout=150000) as event:page.locator("#studio-send").click()
        lesson=event.value.json();assert lesson.get("mode")=="live_ai",lesson.get("mode")
        expect(page.locator("#studio-svg")).to_have_attribute("data-audio","playing",timeout=45000)
        page.locator("#studio-duplex").click()
        expect(page.locator("#studio-duplex")).to_have_attribute("aria-pressed","true")
        hold(page,"#studio-svg",3500)
        for _ in range(200):
            page.wait_for_timeout(250)
            finals=[m.get("text","") for m in messages if m.get("type")=="final" and m.get("text","").strip()]
            if len(finals)>=2:break
        assert len(finals)>=2,finals
        assert len(connections)==1,connections
        checks["two_real_utterances_one_socket"]=True
        assert page.locator("#studio-duplex").get_attribute("aria-pressed")=="true"
        checks["mic_still_open"]=True
        assert page.locator("#studio-svg").get_attribute("data-spoken-interrupt")=="true"
        checks["recognized_barge_in"]=True
        page.locator("#studio-duplex").click();expect(page.locator("#studio-duplex")).to_have_attribute("aria-pressed","false")
        checks["explicit_stop"]=True
        assert not errors,errors
    finally:
        (OUT/"results.json").write_text(json.dumps({"checks":checks,"messages":messages,"connection_count":len(connections),"browser_errors":errors,"source":"synthetic Piper speech through Chromium virtual microphone"},indent=2))
        stop_capture(rec,OUT/"duplex.mp4");ctx.close();browser.close()
assert len(checks)==4,checks
print("PASS",checks,flush=True)
