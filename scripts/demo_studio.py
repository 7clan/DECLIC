"""Record the real Studio Live UI, its browser audio, and local/custom experiments."""
from browser_wait import wait_for
from demo_capture import start_capture,stop_capture,hold,board_visible,watch_lesson
import json
import os
import subprocess
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

BASE=os.getenv("DECLIC_URL","http://127.0.0.1:8000")
OUT=Path(os.getenv("DECLIC_DEMO_OUT","demo-studio"))
OUT.mkdir(exist_ok=True)
checks={}
errors=[]
audio=[]
requests=[]
live={}
def play_full(page,name,require_motion=True):
    board=page.locator("#experiment-board")
    play=page.locator("#experiment-sim-play")
    assert play.is_visible(),"Generated model has no playable clock"
    page.locator("#experiment-sim-restart").click()
    page.locator("#experiment-sim-speed").select_option("1")
    board_visible(page,"#experiment-board")
    phase=page.locator("#experiment-sim-state")
    start=board.locator("circle,rect,line").evaluate_all("(els)=>els.map(e=>Array.from(e.attributes).map(a=>[a.name,a.value]))")
    clock=page.locator("#experiment-sim-clock")
    print("PLAY",name,clock.inner_text(),flush=True)
    play.click()
    expect(phase).to_have_attribute("data-phase",__import__("re").compile("completed|window|limited|error"),timeout=135000)
    final=board.locator("circle,rect,line").evaluate_all("(els)=>els.map(e=>Array.from(e.attributes).map(a=>[a.name,a.value]))")
    state=phase.get_attribute("data-phase")
    assert state in ("completed","window"),state
    if require_motion:assert start!=final,"No visible change in moving objects"
    # Check actual label bounds rather than just screenshot viewport.
    clipped=board.evaluate("""s=>Array.from(s.querySelectorAll('text')).map(n=>({text:n.textContent,b:n.getBBox()})).filter(x=>x.b.x<-.5||x.b.x+x.b.width>600.5||x.b.y<-.5||x.b.y+x.b.height>330.5).map(x=>x.text)""")
    live[name]={"end":clock.inner_text(),"state":state,"motion_changed":start!=final,"clipped_labels":clipped}
    checks[name]=not clipped
    print("SIMULATION",name,live[name],flush=True)
    page.wait_for_timeout(6000)
    page.screenshot(path=str(OUT/(name+".png")),full_page=True)

def checkpoint(page,name):
    page.screenshot(path=str(OUT/(name+".png")),full_page=True)
    checks[name]=True
    print("PASS",name,flush=True)
    if page.locator("#experiment-board").is_visible():board_visible(page,"#experiment-board")
    elif page.locator("#studio-svg").is_visible():board_visible(page,"#studio-svg")
    page.wait_for_timeout(6500)

with sync_playwright() as p:
    browser=p.chromium.launch(headless=False,ignore_default_args=["--mute-audio"],args=["--no-sandbox","--window-size=1920,1080","--window-position=0,0","--kiosk","--autoplay-policy=no-user-gesture-required"])
    ctx=browser.new_context(no_viewport=True, reduced_motion="no-preference")
    page=ctx.new_page()
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("request",lambda r:requests.append(r.url) if r.method=="POST" else None)
    def on_response(r):
        if r.url.endswith("/api/studio/audio"):
            audio.append({"status":r.status,"backend":r.headers.get("x-studio-voice")})
    page.on("response",on_response)
    page.on("dialog",lambda d:d.accept())
    page.goto(BASE)
    video=OUT/"studio.mp4";rec=start_capture(video)
    try:
        page.locator("#demo-login").click()
        expect(page.locator("#auth-overlay")).to_be_hidden()
        wait_for(page,"state.challenge!==null && !state.labBusy")
        if page.evaluate("state.language")=="fr":page.locator("#language").click()
        page.locator('[data-view="studio"]').click()
        expect(page.locator("#studio-advanced")).not_to_have_attribute("open","")
        page.locator("#studio-advanced > summary").click()
        page.locator("#experiment-open").click()
        page.locator("#experiment-model").select_option("albedo")
        expect(page.locator("#experiment-outputs")).to_contain_text("510")
        checkpoint(page,"01-albedo-snow")
        before=sum(u.endswith(("/api/studio","/api/studio/experiment")) for u in requests)
        slider=page.locator("#experiment-var-albedo")
        slider.focus();slider.press("Home")
        for _ in range(10):slider.press("ArrowRight");page.wait_for_timeout(350)
        expect(page.locator("#experiment-outputs")).to_contain_text("60 W/m²")
        expect(page.locator("#experiment-outputs")).to_contain_text("540 W/m²")
        checkpoint(page,"02-albedo-dark-surface")
        expect(page.locator("#studio-explanation")).to_be_hidden()
        expect(page.locator("#experiment-open")).to_have_attribute("aria-pressed","true")
        page.locator("#studio-explain-mode").click()
        expect(page.locator("#studio-explanation")).to_be_visible()
        expect(page.locator("#experiment-panel")).to_be_hidden()
        page.locator("#experiment-open").click()
        expect(page.locator("#experiment-var-albedo")).to_have_value("10")
        expect(page.locator("#experiment-outputs")).to_contain_text("540 W/m²")
        checkpoint(page,"02b-mode-switch-preserves-values")
        page.locator("#experiment-model").select_option("race")
        expect(page.locator("#experiment-outputs")).to_contain_text("10 s")
        expect(page.locator("#experiment-outputs")).to_contain_text("20 s")
        play_full(page,"03a-race-baseline-completion")
        bike=page.locator("#experiment-var-bike");bike.focus();bike.press("Home")
        for _ in range(4):bike.press("ArrowRight");page.wait_for_timeout(350)
        runner=page.locator("#experiment-var-runner");runner.focus();runner.press("End")
        expect(page.locator("#experiment-outputs")).to_contain_text("8.333 s")
        play_full(page,"03b-race-edited-completion")
        expect(page.locator("#experiment-board circle").first).to_have_attribute("cx","535")
        checkpoint(page,"03-race-reversed")
        page.locator("#experiment-model").select_option("truss")
        brace=page.locator("#experiment-var-braces");brace.focus();brace.press("Home")
        expect(page.locator("#experiment-outputs")).to_contain_text("Unstable")
        checkpoint(page,"04-truss-unstable")
        brace.press("End")
        expect(page.locator("#experiment-outputs")).to_contain_text("Hyperstatic")
        checkpoint(page,"05-truss-redundancy")
        page.locator("#experiment-challenge").click()
        expect(page.locator("#experiment-outputs")).to_be_hidden()
        page.locator("#experiment-prediction").fill("6")
        page.locator("#experiment-check").click()
        expect(page.locator("#experiment-feedback")).to_contain_text("Correct")
        expect(page.locator("#experiment-outputs")).to_be_visible()
        checkpoint(page,"06-prediction")
        page.locator("#experiment-reset").click()
        expect(page.locator("#experiment-outputs")).to_be_hidden()
        expect(page.locator("#experiment-prediction")).to_have_value("")
        brace=page.locator("#experiment-var-braces");brace.focus();brace.press("End")
        page.locator("#experiment-challenge").click()
        expect(page.locator("#experiment-outputs")).to_be_visible()
        checkpoint(page,"06b-reset-prediction")
        page.locator("#experiment-ask").click()
        expect(page.locator("#studio-question")).to_have_value(__import__("re").compile(r".*Diagonal members=2.*Members=6.*",__import__("re").DOTALL))
        assert sum(u.endswith(("/api/studio","/api/studio/experiment")) for u in requests)==before
        checkpoint(page,"07-what-if-no-ai-requests")
        # No external consent means no external model invocation.
        token=page.evaluate("state.token")
        response=page.request.post(BASE+"/api/studio/experiment",headers={"Authorization":"Bearer "+token},data={"question":"Test consent","lang":"en","ai_mode":"cloud","consent_external":False})
        assert response.status==403,response.status
        checks["consent-guard"]=True
        page.locator("#studio-clear").click()
        mode=page.locator("#studio-ai-mode")
        if mode.input_value()!="cloud":
            mode.select_option("cloud")
        expect(mode).to_have_value("cloud")
        page.locator("#studio-consent").check()
        page.locator("#studio-generative").check()
        page.locator("#studio-voice").check()
        page.locator("#studio-voice-engine").select_option("local")
        # Bounded retries of real user requests, not replayed or fabricated responses.
        # Retain every attempt in the video and report every provider outcome.
        prompts=[
            "Explain how two runners of different speeds complete the same 100 metre race. Show both runners reaching the finish line, using 10 m/s and 5 m/s. Explain the time relationship.",
            "Draw and animate a race between two runners over the same 100 metre distance. Explain speed and elapsed time.",
            "Show two runners moving at different constant speeds on a track. Explain the relation between speed, distance and time."
        ]
        live["lesson_attempts"]=[]
        for i,question in enumerate(prompts,1):
            page.locator("#studio-question").fill(question)
            with page.expect_response(lambda r:r.url.endswith("/api/studio") and r.request.method=="POST",timeout=150000) as event:
                page.locator("#studio-send").click()
                board_visible(page,"#studio-svg")
            lesson=event.value.json()
            expect(page.locator("#studio-send")).to_be_enabled(timeout=15000)
            live["lesson"]={"status":event.value.status,"provider":lesson.get("provider"),"model":lesson.get("model"),"visual_mode":lesson.get("visual_mode")}
            live["lesson_attempts"].append({"attempt":i,**live["lesson"]})
            print("LIVE LESSON ATTEMPT",i,live["lesson"],flush=True)
            (OUT/f"lesson-attempt-{i}.json").write_text(json.dumps(lesson,ensure_ascii=False,indent=2))
            checks["live-ai-lesson"]=event.value.status==200 and lesson.get("visual_mode")=="generated" and lesson.get("mode")=="live_ai"
            if checks["live-ai-lesson"]:break
            board_visible(page,"#studio-svg")
            page.wait_for_timeout(3500)
            page.locator("#studio-clear").click()
            page.wait_for_timeout(1500)
        (OUT/"lesson.json").write_text(json.dumps(lesson,ensure_ascii=False,indent=2))
        if not checks["live-ai-lesson"]:raise AssertionError("Three genuine AI requests did not generate a lesson")
        if checks["live-ai-lesson"]:
            watch_lesson(page,OUT/"animation-visibility.json")
            checks["live-app-audio"]=any(x["status"]==200 and x["backend"] for x in audio)
            checkpoint(page,"08-live-lesson-recorded")
        page.locator("#experiment-open").click()
        expect(page.locator("#experiment-model")).to_have_value("race")
        live["experiment_attempts"]=[]
        for attempt in range(1,3):
            with page.expect_response(lambda r:r.url.endswith("/api/studio/experiment") and r.request.method=="POST",timeout=150000) as event:
                page.locator("#experiment-custom").click()
                board_visible(page,"#experiment-board")
            response=event.value
            live["experiment_attempts"].append(response.status)
            if response.status==200:break
            expect(page.locator("#experiment-custom")).to_be_enabled(timeout=15000)
            page.wait_for_timeout(4000)
        live["experiment"]={"status":response.status}
        if response.status==200:
            data=response.json()
            live["experiment"].update({"provider":data["provider"],"model":data["model"]})
            (OUT/"custom-plan.json").write_text(json.dumps(data,ensure_ascii=False,indent=2))
            expect(page.locator("#experiment-status")).to_contain_text("AI illustrative model")
            expect(page.locator("#experiment-outputs strong").first).to_be_visible()
            candidates=page.locator(".experiment-controls input[type=range]")
            if data["plan"].get("clock"):
                play_full(page,"09a-custom-baseline-completion")
            else:
                checks["09a-custom-baseline-completion"]=False
                live["custom_clock_missing"]=True
                checkpoint(page,"09a-custom-model-no-clock")
            previous=page.locator("#experiment-outputs").inner_text()
            changed=False
            for i in range(candidates.count()):
                control=candidates.nth(i)
                if control.get_attribute("id")=="experiment-var-"+str(data["plan"].get("clock")):continue
                control.focus();control.press("Home")
                if page.locator("#experiment-outputs").inner_text()!=previous:changed=True;break
                control.press("End")
                if page.locator("#experiment-outputs").inner_text()!=previous:changed=True;break
            checks["live-ai-experiment"]=changed
            if data["plan"].get("clock") and changed:play_full(page,"09b-custom-edited-completion")
            else:checks["09b-custom-edited-completion"]=False
            checkpoint(page,"09-live-custom-experiment")
            page.locator("#experiment-ask").click()
            expect(page.locator("#studio-question")).to_have_value(__import__("re").compile(r"In the experiment.*"))
            checkpoint(page,"10-custom-what-if-question")
            values_before=candidates.evaluate_all("(els)=>els.map(x=>x.value)")
            with page.expect_response(lambda r:r.url.endswith("/api/studio") and r.request.method=="POST",timeout=150000) as follow:
                page.locator("#studio-send").click()
            answer=follow.value.json()
            (OUT/"follow-up.json").write_text(json.dumps(answer,ensure_ascii=False,indent=2))
            live["follow_up"]={"status":follow.value.status,"mode":answer.get("mode"),"provider":answer.get("provider"),"model":answer.get("model")}
            checks["live-follow-up"]=follow.value.status==200 and answer.get("mode")=="live_ai"
            expect(page.locator("#studio-send")).to_be_enabled(timeout=15000)
            expect(page.locator("#studio-explanation")).to_be_visible()
            if checks["live-follow-up"]:watch_lesson(page,OUT/"follow-up-visibility.json")
            checkpoint(page,"10b-follow-up-answer")
            page.locator("#experiment-open").click()
            expect(page.locator("#experiment-status")).to_contain_text("AI illustrative model")
            assert candidates.evaluate_all("(els)=>els.map(x=>x.value)")==values_before
            checkpoint(page,"11-custom-mode-switch")
        else:
            checks["live-ai-experiment"]=False
            print("Custom AI experiment unavailable",response.status,flush=True)
        checks["no-browser-errors"]=not errors
    except Exception as exc:
        errors.append(str(exc))
        page.screenshot(path=str(OUT/"failure.png"),full_page=True)
        raise
    finally:
        (OUT/"results.json").write_text(json.dumps({"checks":checks,"browser_errors":errors,"live":live,"audio":audio,"external_voiceover":False},ensure_ascii=False,indent=2))
        print("EXPERIMENT RESULTS",json.dumps({"checks":checks,"browser_errors":errors,"live":live,"audio":audio}),flush=True)
        stop_capture(rec,video)
        ctx.close();browser.close()
assert all(checks.values()),checks
assert checks.get("live-ai-lesson") and checks.get("live-ai-experiment") and checks.get("live-app-audio") and checks.get("live-follow-up"),checks
print("PASS: real browser interactions, live model, custom model and app audio",flush=True)
