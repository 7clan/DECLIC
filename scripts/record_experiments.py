"""Record the real Studio Live UI, its browser audio, and local/custom experiments."""
from browser_wait import wait_for
import json
import os
import subprocess
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

BASE=os.getenv("DECLIC_URL","http://127.0.0.1:8000")
OUT=Path("experiment-proof")
OUT.mkdir(exist_ok=True)
checks={}
errors=[]
audio=[]
requests=[]
live={}
def checkpoint(page,name):
    page.screenshot(path=str(OUT/(name+".png")),full_page=True)
    checks[name]=True
    print("PASS",name,flush=True)
    page.wait_for_timeout(2200)

with sync_playwright() as p:
    browser=p.chromium.launch(headless=False,ignore_default_args=["--mute-audio"],args=["--no-sandbox","--window-size=1440,900","--window-position=0,0","--start-maximized","--autoplay-policy=no-user-gesture-required"])
    ctx=browser.new_context(no_viewport=True)
    page=ctx.new_page()
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("request",lambda r:requests.append(r.url) if r.method=="POST" else None)
    def on_response(r):
        if r.url.endswith("/api/studio/audio"):
            audio.append({"status":r.status,"backend":r.headers.get("x-studio-voice")})
    page.on("response",on_response)
    page.on("dialog",lambda d:d.accept())
    page.goto(BASE)
    rec=subprocess.Popen(["ffmpeg","-hide_banner","-loglevel","error","-y","-thread_queue_size","512","-f","x11grab","-framerate","20","-video_size","1440x900","-i",os.environ["DISPLAY"],"-thread_queue_size","512","-f","pulse","-i","declic.monitor","-c:v","libx264","-preset","ultrafast","-crf","23","-pix_fmt","yuv420p","-c:a","aac","-movflags","+faststart",str(OUT/"DECLIC-interactive-studio.mp4")],stdin=subprocess.PIPE)
    try:
        page.locator("#demo-login").click()
        expect(page.locator("#auth-overlay")).to_be_hidden()
        wait_for(page,"state.challenge!==null && !state.labBusy")
        if page.evaluate("state.language")=="fr":page.locator("#language").click()
        page.locator('[data-view="studio"]').click()
        page.locator("#experiment-open").click()
        page.locator("#experiment-model").select_option("albedo")
        expect(page.locator("#experiment-outputs")).to_contain_text("510")
        checkpoint(page,"01-albedo-snow")
        before=sum(u.endswith(("/api/studio","/api/studio/experiment")) for u in requests)
        slider=page.locator("#experiment-var-albedo")
        slider.focus();slider.press("Home")
        for _ in range(10):slider.press("ArrowRight")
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
        bike=page.locator("#experiment-var-bike");bike.focus();bike.press("Home")
        for _ in range(4):bike.press("ArrowRight")
        runner=page.locator("#experiment-var-runner");runner.focus();runner.press("End")
        expect(page.locator("#experiment-outputs")).to_contain_text("8.333 s")
        expect(page.locator("#experiment-board circle").first).to_have_attribute("cx","300")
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
        page.locator("#studio-question").fill("Explain how a runner's speed changes the time needed to cover 100 metres. Draw and animate a simple comparison.")
        with page.expect_response(lambda r:r.url.endswith("/api/studio") and r.request.method=="POST",timeout=120000) as event:
            page.locator("#studio-send").click()
        lesson=event.value.json()
        live["lesson"]={"status":event.value.status,"provider":lesson.get("provider"),"model":lesson.get("model"),"visual_mode":lesson.get("visual_mode")}
        checks["live-ai-lesson"]=lesson.get("visual_mode")=="generated" and lesson.get("mode")=="live_ai"
        (OUT/"lesson.json").write_text(json.dumps(lesson,ensure_ascii=False,indent=2))
        if checks["live-ai-lesson"]:
            wait_for(page,"document.querySelector('#studio-svg').dataset.audio==='playing' || document.querySelector('#studio-svg').dataset.audio==='ended'",timeout=90000)
            wait_for(page,"document.querySelector('#studio-play').textContent.includes('Play')",timeout=180000)
            checks["live-app-audio"]=any(x["status"]==200 and x["backend"] for x in audio)
            checkpoint(page,"08-live-lesson-recorded")
        page.locator("#experiment-open").click()
        expect(page.locator("#experiment-model")).to_have_value("race")
        with page.expect_response(lambda r:r.url.endswith("/api/studio/experiment") and r.request.method=="POST",timeout=120000) as event:
            page.locator("#experiment-custom").click()
        response=event.value
        live["experiment"]={"status":response.status}
        if response.status==200:
            data=response.json()
            live["experiment"].update({"provider":data["provider"],"model":data["model"]})
            (OUT/"custom-plan.json").write_text(json.dumps(data,ensure_ascii=False,indent=2))
            expect(page.locator("#experiment-status")).to_contain_text("AI illustrative model")
            expect(page.locator("#experiment-outputs strong").first).to_be_visible()
            candidates=page.locator(".experiment-controls input[type=range]")
            previous=page.locator("#experiment-outputs").inner_text()
            changed=False
            for i in range(candidates.count()):
                control=candidates.nth(i);control.focus();control.press("Home")
                if page.locator("#experiment-outputs").inner_text()!=previous:changed=True;break
                control.press("End")
                if page.locator("#experiment-outputs").inner_text()!=previous:changed=True;break
            checks["live-ai-experiment"]=changed
            checkpoint(page,"09-live-custom-experiment")
            page.locator("#experiment-ask").click()
            expect(page.locator("#studio-question")).to_have_value(__import__("re").compile(r"In the experiment.*"))
            checkpoint(page,"10-custom-what-if-question")
            values_before=candidates.evaluate_all("(els)=>els.map(x=>x.value)")
            page.locator("#studio-explain-mode").click()
            expect(page.locator("#studio-explanation")).to_be_visible()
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
        rec.communicate(b"q",timeout=25)
        ctx.close();browser.close()
assert all(checks.values()),checks
assert checks.get("live-ai-lesson") and checks.get("live-ai-experiment") and checks.get("live-app-audio"),checks
print("PASS: real browser interactions, live model, custom model and app audio",flush=True)
