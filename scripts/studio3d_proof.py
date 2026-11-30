"""Real browser comparison; unmodified playback and genuine inference."""
import json,os,time,subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from demo_capture import start_capture,stop_capture,board_visible
from browser_wait import wait_for
from studio3d_pixels import geometry_pixels
from studio3d_motion import check_motion
import re

OUT=Path("studio3d-proof");OUT.mkdir(exist_ok=True)
model=os.environ["DECLIC_AUDIT_MODEL"]
provider=os.environ["DECLIC_AUDIT_PROVIDER"]
questions=[
 ("mechanism","Explain how two perpendicular bevel gears transmit rotation through ninety degrees. Show their axes, contact and motion."),
 ("biology","Explain how oxygen diffuses from an alveolus into a surrounding blood capillary. Show the air space, thin barrier, blood vessel and direction of diffusion."),
 ("arabic-orbit","اشرح دوران القمر حول الأرض باستخدام نموذج ثلاثي الأبعاد متحرك. أظهر حركة القمر على مداره، واتجاه دوران الأرض حول محورها، ووضح الفرق بين الحركتين باللغة العربية."),
 ("unseen-electromagnetism","Explain how a moving bar magnet induces current in a stationary coil. Show the magnet, the coil, changing magnetic flux and current direction as the magnet approaches and leaves.")
]
report={"revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"model":model,"provider":provider,"cases":[],"educational_review":"pending","browser_errors":[]}
def save(): (OUT/"results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
with sync_playwright() as p:
    browser=p.chromium.launch(headless=False,ignore_default_args=["--mute-audio"],args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader","--window-size=1920,1080","--window-position=0,0","--kiosk","--autoplay-policy=no-user-gesture-required"])
    ctx=browser.new_context(no_viewport=True,reduced_motion="no-preference")
    page=ctx.new_page()
    page.on("pageerror",lambda e:report["browser_errors"].append(str(e)))
    audio=[]
    page.on("response",lambda r:audio.append({"status":r.status,"backend":r.headers.get("x-studio-voice")}) if r.url.endswith("/api/studio/audio") else None)
    page.goto("http://127.0.0.1:8000")
    page.locator("#demo-login").click()
    expect(page.locator("#auth-overlay")).to_be_hidden()
    wait_for(page,"state.user && state.aiEnabled",timeout=45000)
    if page.evaluate("state.language")=="fr":page.locator("#language").click()
    page.locator('[data-view="studio"]').click()
    page.locator("#studio-advanced > summary").click()
    selector=page.locator("#studio-ai-mode")
    if selector.input_value()!="cloud":selector.select_option("cloud")
    page.locator("#studio-consent").check()
    page.locator("#studio-generative").check()
    page.locator("#studio-voice").check()
    page.locator("#studio-voice-engine").select_option("local")
    for name,question in questions:
        lang="ar" if name.startswith("arabic") else "en"
        for _ in range(3):
            if page.evaluate("state.language")==lang:break
            page.locator("#language").click()
        expect(page.locator("html")).to_have_attribute("lang",lang)
        if lang=="ar":expect(page.locator("html")).to_have_attribute("dir","rtl")
        for mode in (("custom3d",) if lang=="ar" or name.startswith("unseen") else ("2d","3d","custom3d")):
            record={"case":name,"presentation":mode,"question":question,"language":lang,"success":False}
            report["cases"].append(record);audio.clear()
            page.locator("#studio-clear").click()
            page.locator("#studio-presentation").select_option(mode)
            page.locator("#studio-question").fill(question)
            path=OUT/(name+"-"+mode+".mp4")
            rec=start_capture(path)
            start=time.monotonic()
            try:
                with page.expect_response(lambda r:r.url.endswith("/api/studio") and r.request.method=="POST",timeout=170000) as event:
                    page.locator("#studio-send").click()
                answer=event.value.json()
                record.update(status=event.value.status,seconds=round(time.monotonic()-start,2),actual_model=answer.get("model"),actual_provider=answer.get("provider"),visual_mode=answer.get("visual_mode"))
                (OUT/(name+"-"+mode+".json")).write_text(json.dumps(answer,ensure_ascii=False,indent=2))
                assert answer.get("mode")=="live_ai" and answer.get("model")==model and answer.get("provider")==provider,record
                assert answer.get("visual_mode")=={"2d":"generated","3d":"generated3d","custom3d":"custom3d"}[mode],record
                if lang=="ar":
                    assert all(re.search(r"[\u0600-\u06ff]",s["narration"]) for s in answer["steps"]),"Arabic narration missing"
                expect(page.locator("#studio-send")).to_be_enabled(timeout=15000)
                trace=[];live_progress={};deadline=time.monotonic()+240
                while time.monotonic()<deadline:
                    snap=page.evaluate("""()=>{let s=document.querySelector('#studio-svg'),d=document.querySelector('#studio-3d'),three=!d.hidden,active=three?d:s;return {step:document.querySelector('#studio-count').textContent,audio:s.dataset.audio,playing:!document.querySelector('#studio-play').textContent.includes('Play'),three,ready:d.dataset.ready,objects:d.dataset.objectCount,visibleObjects:d.dataset.visibleObjects,progress:d.dataset.progress,renderedProgress:d.dataset.renderedProgress,frameCount:d.dataset.frameCount,worldInstance:d.dataset.worldInstance,worldProgress:d.dataset.renderedWorldProgress,labelCount:d.dataset.labelCount,visibleLabels:d.dataset.visibleLabels,canvas:!!d.querySelector('canvas'),iframe:!!d.querySelector('iframe'),customError:d.dataset.customError,visible:!!active.getClientRects().length}}""")
                    if snap["audio"]=="playing" and snap["three"] and snap.get("ready")=="true":
                        value=snap.get("renderedProgress") if mode=="custom3d" else snap.get("progress")
                        if value is not None:
                            live_progress.setdefault(snap["step"],set()).add(round(float(value),2))
                    if not trace or any(snap[k]!=trace[-1][k] for k in ("step","audio","ready")):
                        trace.append(snap)
                        if snap["visible"]:board_visible(page,"#studio-3d" if snap["three"] else "#studio-svg")
                    if not snap["playing"] and any(t.get("audio")=="playing" for t in trace):break
                    page.wait_for_timeout(150)
                else:raise AssertionError("Narration did not complete")
                record["trace"]=trace
                record["live_progress"]={key:sorted(values) for key,values in live_progress.items()}
                if mode=="custom3d":assert any(len(v)>=4 and max(v)-min(v)>.2 for v in live_progress.values()),"No sustained rendered progress during narration"
                assert len({t["step"] for t in trace if t.get("audio")=="playing"})==len(answer["steps"])
                assert any(a["status"]==200 and a["backend"]=="piper-neural" for a in audio),audio
                if mode in ("3d","custom3d"):
                    field="objects3d" if mode=="3d" else "code3d"
                    medium="canvas" if mode=="3d" else "iframe"
                    assert any(t["three"] and t.get("ready")=="true" and t[medium] for t in trace),trace
                    canvas=page.locator("#studio-3d canvas") if mode=="3d" else page.frame_locator("#studio-3d iframe").locator("canvas")
                    if not canvas.is_visible():
                        idx=next(i for i,s in enumerate(answer["steps"]) if s.get(field))
                        page.locator("#studio-steps button").nth(idx).click()
                    expect(canvas).to_be_visible(timeout=15000)
                    wait_for(page,"document.querySelector('#studio-3d').dataset.ready==='true'",timeout=15000)
                    box=canvas.bounding_box()
                    before=page.locator("#studio-3d").get_attribute("data-camera")
                    page.mouse.move(box["x"]+box["width"]*.5,box["y"]+box["height"]*.5)
                    page.mouse.down();page.mouse.move(box["x"]+box["width"]*.65,box["y"]+box["height"]*.65,steps=15);page.mouse.up()
                    page.wait_for_timeout(1200)
                    after=page.locator("#studio-3d").get_attribute("data-camera")
                    record["orbit_changed"]=bool(before and after and before!=after)
                    assert record["orbit_changed"]
                page.wait_for_timeout(3000)
                page.screenshot(path=str(OUT/(name+"-"+mode+".png")))
                record["success"]=True
            except Exception as e:
                record["error"]=str(e)[:2000]
                page.screenshot(path=str(OUT/(name+"-"+mode+"-failure.png")))
                page.wait_for_timeout(1500)
            finally:
                record["audio"]=list(audio);save();stop_capture(rec,path)
            if record["success"]:
                audio_log=subprocess.run(["ffmpeg","-hide_banner","-i",str(path),"-vn","-af","volumedetect","-f","null","-"],capture_output=True,text=True).stderr
                match=re.search(r"max_volume: (-?[0-9.]+) dB",audio_log)
                record["max_audio_db"]=float(match.group(1)) if match else None
                if record["max_audio_db"] is None or record["max_audio_db"]<=-50:
                    record["success"]=False;record["error"]="Recorded narration is silent"
                save()
            # Inspect every final 3D scene after recording, so the visibility
            # probe does not interrupt or flash the normal-speed evidence.
            if record["success"] and mode in ("3d","custom3d"):
                try:
                    record["geometry_pixel_checks"]=[]
                    record["motion_checks"]=[]
                    record["shared_world_checks"]=[]
                    previous=None
                    for idx,step in enumerate(answer["steps"]):
                        if not step.get("objects3d" if mode=="3d" else "code3d"):continue
                        page.locator("#studio-steps button").nth(idx).click()
                        pixel_check=geometry_pixels(page)
                        host=page.locator("#studio-3d")
                        instance=host.get_attribute("data-world-instance")
                        if mode=="custom3d" and step.get("shared_world3d"):
                            if previous and previous["index"]==idx-1 and previous["code"]==step["code3d"]:
                                same=instance==previous["instance"]
                                record["shared_world_checks"].append({"steps":[idx,idx+1],"same_renderer":same})
                                assert same,"Shared model was rebuilt between adjacent chapters"
                            previous={"index":idx,"code":step["code3d"],"instance":instance}
                        else:previous=None
                        record["geometry_pixel_checks"].append({"step":idx+1,**pixel_check})
                        record["motion_checks"].append({"step":idx+1,**check_motion(page,mode)})
                        page.locator("#studio-3d").screenshot(path=str(OUT/f"{name}-{mode}-scene-{idx+1}.png"))
                    assert record["geometry_pixel_checks"],"No 3D scene verified"
                    if mode=="custom3d":assert any(c["moving"] for c in record["motion_checks"]),"No meaningful pixel movement at fixed camera"
                except Exception as e:
                    record["success"]=False
                    record["error"]=str(e)[:2000]
                    page.screenshot(path=str(OUT/(name+"-"+mode+"-pixel-failure.png")))
                finally:save()
    browser.close()
save()
assert all(r["success"] for r in report["cases"]) and not report["browser_errors"],"Comparison case failed; inspect evidence"
