"""Live Studio test using a fresh synthetic, fully specified physical example.
This is a controlled application integration test, not an unseen academic PDF
or anatomical validation. No mocked API, authored scene or hand-set parameters.
"""
import hashlib, json, time, re, subprocess, sys, zipfile
from pathlib import Path
import fitz
import numpy as np
from PIL import Image,ImageChops,ImageDraw
from playwright.sync_api import sync_playwright,expect
from scripts.browser_wait import wait_for
from scripts.demo_capture import start_capture,stop_capture,board_visible

OUT=Path("ai-field-lesson-proof");OUT.mkdir(exist_ok=True)
pdf=OUT/"controlled-tube-source.pdf"
document=fitz.open();page=document.new_page()
text="""Controlled numerical exercise: deforming slender tube
A Newtonian fluid of density 1000 kg/m^3 and dynamic viscosity
0.10 Pa s flows through a straight slender circular tube.
Tube length: 8 cm. Nominal radius: 1.5 mm.
The prescribed radius is R * (1 - a*cos(2*pi*x/L - 2*pi*t/T)).
Relative wall amplitude a = 0.25. Period T = 3 seconds.
There is one spatial wavelength along the tube.
Left pressure minus right pressure is +1.2 Pa.
The observation duration is 3 seconds (one cycle).
Use a low-inertia lubrication approximation and conservative
passive tracer transport. The tracer starts with a localized
concentration peak on a background of 0.1, as in the solver.
Show the wall deformation, tracer transport and signed axial flow.
This is a reduced-order example, not CFD or tissue mechanics.
"""
page.insert_textbox(fitz.Rect(45,45,550,800),text,fontsize=12);document.save(pdf);document.close()
expected=dict(length=.08,radius=.0015,density=1000,viscosity=.1,amplitude=.25,period=3,waves=1,pressure_drop=1.2,cycles=1)
report={"source_sha256":hashlib.sha256(pdf.read_bytes()).hexdigest(),"scope":"Synthetic PDF; live AI parameter extraction, numerical solve, original authored lesson and actual browser rendering","browser_errors":[]}
def save(): (OUT/"results.json").write_text(json.dumps(report,indent=2,allow_nan=False))
save()
def pixel_fraction(a,b,threshold=15):
    a=np.asarray(a.convert("RGB"),dtype=np.int16);b=np.asarray(b.convert("RGB"),dtype=np.int16)
    return float(np.mean(np.max(np.abs(a-b),axis=2)>=threshold))

def isolated_probe(browser,answer,fields,tag):
    """Same authored program, separate isolated worker, fixed phases and view.
    Counterfactual fields are deliberately nonphysical diagnostics, not lessons."""
    probe=browser.new_page(viewport={"width":1000,"height":560},device_scale_factor=1)
    folder=OUT/"field-causality";folder.mkdir(exist_ok=True)
    images=[];geometry=[];coverage=[]
    try:
        probe.route("**/*",lambda route:route.continue_() if route.request.url.startswith("http://127.0.0.1:8000/") else route.abort())
        probe.goto("http://127.0.0.1:8000/",wait_until="domcontentloaded")
        probe.evaluate("""payload=>{
          document.body.replaceChildren();document.body.style.cssText='margin:0;padding:0;overflow:hidden';
          window.probeEvents=[];
          const f=document.createElement('iframe');f.id='probe';f.setAttribute('sandbox','allow-scripts');f.style.cssText='display:block;width:100vw;height:100vh;border:0';
          addEventListener('message',e=>{if(e.source!==f.contentWindow||e.origin!=='null'||e.data?.channel!=='declic-custom3d')return;
           probeEvents.push(e.data);if(e.data.kind==='loaded')f.contentWindow.postMessage({channel:'declic-custom3d',kind:'init',code:payload.code,sampledFields:payload.fields,progress:0},'*');});
          f.src='/studio3d-sandbox';document.body.append(f);
        }""",{"code":answer["steps"][0]["code3d"],"fields":fields})
        wait_for(probe,"()=>probeEvents.some(e=>e.kind==='rendered'||e.kind==='error')",timeout=25000)
        initial=probe.evaluate("()=>probeEvents.find(e=>e.kind==='rendered'||e.kind==='error')")
        if initial["kind"]=="error":raise ValueError(initial.get("message","Probe initialization failed"))
        for j,phase in enumerate((.15,.45,.75)):
            offset=probe.evaluate("probeEvents.length")
            probe.evaluate("""p=>document.querySelector('#probe').contentWindow.postMessage({channel:'declic-custom3d',kind:'inspect',progress:p,showLabels:false,camera:[.45,.35,1]},'*')""",phase)
            wait_for(probe,"n=>probeEvents.slice(n).some(e=>e.kind==='error'||(e.kind==='rendered'&&e.graph))",arg=offset,timeout=15000)
            event=probe.evaluate("n=>probeEvents.slice(n).find(e=>e.kind==='error'||(e.kind==='rendered'&&e.graph))",offset)
            if event["kind"]=="error":raise ValueError(event.get("message","Probe render failed"))
            if event.get("showLabels") is not False or abs(event["progress"]-phase)>1e-8:raise ValueError("Probe labels or phase mismatch")
            coverage.append(event.get("visual",{}).get("sampled_field_coverage",{}))
            probe.wait_for_timeout(100)
            host=probe.locator("#probe")
            target=folder/f"{tag}-{j}.png";host.screenshot(path=str(target))
            im=Image.open(target).convert("RGB");images.append(im)
            if tag=="original":
                from io import BytesIO
                canvas=probe.frame_locator("#probe").locator("canvas")
                old=canvas.evaluate("e=>e.style.visibility")
                try:
                    canvas.evaluate("e=>e.style.visibility='hidden'")
                    blank=Image.open(BytesIO(host.screenshot())).convert("RGB")
                finally:canvas.evaluate("(e,v)=>e.style.visibility=v",old)
                geometry.append(pixel_fraction(im,blank))
        (folder/f"{tag}-coverage.json").write_text(json.dumps(coverage,indent=2))
        return images,geometry
    finally:probe.close()

def verify_field_causality(browser,answer):
    source=answer["sampled_fields3d"]
    original,geometry=isolated_probe(browser,answer,source,"original")
    repeat,_=isolated_probe(browser,answer,source,"repeat")
    repeat_noise=max(pixel_fraction(a,b) for a,b in zip(original,repeat))
    rows={}
    for field in source:
        # Keep all other fields identical. Remove this field's spatiotemporal
        # variation using its global mean, or zero for signed velocity.
        replacement=0. if field["id"]=="velocity" else float(np.mean(field["values"]))
        modified=[{**f,"values":[replacement]*len(f["values"])} if f["id"]==field["id"] else f for f in source]
        imgs,_=isolated_probe(browser,answer,modified,"constant-"+field["id"])
        diff=[pixel_fraction(a,b) for a,b in zip(original,imgs)]
        rows[field["id"]]={"pixel_difference":diff,"maximum":max(diff),"replacement":replacement}
    result={"scope":"Visual sensitivity diagnostic; perturbed fields are not valid alternative simulations or proof of scientific accuracy",
      "label_free_geometry_fraction":geometry,"repeat_noise":repeat_noise,"fields":rows}
    (OUT/"field-causality.json").write_text(json.dumps(result,indent=2))
    result["passed"]=min(geometry)>=.001 and repeat_noise<=.001 and all(v["maximum"]>=max(.001,5*repeat_noise) for v in rows.values())
    return result

if len(sys.argv)==3 and sys.argv[1]=="--negative-replay":
    # Preserve and challenge the exact previously rejected AI-authored program.
    # No provider calls, replacement geometry or changes to archived code.
    OUT=OUT/"negative-control";OUT.mkdir(exist_ok=True)
    archive=Path(sys.argv[2])
    with zipfile.ZipFile(archive) as z:
        matches=[n for n in z.namelist() if n.endswith("/full-response.json") or n=="full-response.json"]
        if len(matches)!=1:raise ValueError("Missing exact archived lesson response")
        prior=json.loads(z.read(matches[0]))
    if prior.get("field_workspace",{}).get("status")!="computed":raise ValueError("Archived lesson lacks computed data")
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=["--enable-unsafe-swiftshader","--use-angle=swiftshader"])
        try:causality=verify_field_causality(browser,prior)
        finally:browser.close()
    coverage=json.loads((OUT/"field-causality"/"original-coverage.json").read_text())
    minima={k:{"bins":min(v.get(k,{}).get("spatial_bins",0) for v in coverage),"span":min(v.get(k,{}).get("normalized_span",0) for v in coverage)} for k in ("radius","tracer","velocity")}
    spatial_pass=all(v["bins"]>=8 and v["span"]>=.75 for v in minima.values())
    result={"archive_sha256":hashlib.sha256(archive.read_bytes()).hexdigest(),"world_code_sha256":hashlib.sha256(prior["steps"][0]["code3d"].encode()).hexdigest(),"new_ai_calls":0,"spatial_minimums":minima,"spatial_pass":spatial_pass,"field_causality":causality,"status":"rejected_as_expected" if not spatial_pass and not causality["passed"] else "unexpected"}
    (OUT/"negative-control-report.json").write_text(json.dumps(result,indent=2))
    print("Archived negative control:",json.dumps(result),flush=True)
    if result["status"]!="rejected_as_expected":raise SystemExit(1)
    raise SystemExit(0)

with sync_playwright() as p:
    browser=p.chromium.launch(headless=False,ignore_default_args=["--mute-audio"],args=["--enable-unsafe-swiftshader","--use-angle=swiftshader","--window-size=1920,1080","--window-position=0,0","--kiosk","--autoplay-policy=no-user-gesture-required"])
    ctx=browser.new_context(no_viewport=True,reduced_motion="no-preference")
    page=ctx.new_page();page.on("pageerror",lambda e:report["browser_errors"].append(str(e)))
    audio=[]
    page.on("response",lambda r:audio.append({"status":r.status,"backend":r.headers.get("x-studio-voice")}) if r.url.endswith("/api/studio/audio") else None)
    capture=None;video=OUT/"lesson.mp4"
    try:
        page.goto("http://127.0.0.1:8000")
        page.locator("#demo-login").click()
        expect(page.locator("#auth-overlay")).to_be_hidden()
        wait_for(page,"state.user && state.aiEnabled",timeout=45000)
        for _ in range(3):
            if page.evaluate("state.language")=="en":break
            page.locator("#language").click()
        expect(page.locator("html")).to_have_attribute("lang","en")
        page.locator('[data-view="library"]').click()
        page.locator("#course-file").set_input_files(str(pdf.resolve()))
        with page.expect_response(lambda r:r.url.endswith("/api/documents") and r.request.method=="POST",timeout=100000) as uploaded:
            page.locator("#upload-form button").click()
        assert uploaded.value.status==201
        did=uploaded.value.json()["id"]
        wait_for(page,"id=>state.documents.some(d=>d.id===id)",did,timeout=45000)
        page.locator('[data-view="studio"]').click()
        page.locator("#studio-document").select_option(did)
        page.locator("#studio-source-settings > summary").click()
        page.locator("#studio-source-page").select_option("0")
        page.locator("#studio-visual-mode").select_option("local")
        page.locator("#studio-advanced > summary").click()
        selector=page.locator("#studio-ai-mode")
        # With cloud-only credentials the mode is already selected and locked.
        if selector.input_value()!="cloud":
            expect(selector).to_be_enabled()
            selector.select_option("cloud")
        assert selector.input_value()=="cloud"
        page.locator("#studio-consent").check()
        page.locator("#studio-generative").check()
        page.locator("#studio-voice").check()
        page.locator("#studio-voice-engine").select_option("local")
        page.locator("#studio-presentation").select_option("custom3d")
        page.locator("#studio-question").fill("Using the exact selected PDF, create a detailed interactive 3D explanation of the changing wall, transported tracer and signed flow. Extract physical inputs from the PDF, compute the supported numerical fields, show the real mechanism with recognizable 3D geometry and a cutaway. Use two concise narrated steps in English and disclose the reduced-order assumptions.")
        capture=start_capture(video)
        with page.expect_response(lambda r:r.url.endswith("/api/studio") and r.request.method=="POST",timeout=480000) as response:
            page.locator("#studio-send").click()
        answer=response.value.json()
        (OUT/"full-response.json").write_text(json.dumps(answer,ensure_ascii=False))
        report["api_status"]=response.value.status
        report["field_workspace"]=answer.get("field_workspace")
        report["generation"]={k:answer.get(k) for k in ("mode","visual_mode","provider","model","notice")}
        report["source_count"]=len(answer.get("sources",[]));save()
        assert response.value.status==200 and answer.get("mode")=="live_ai" and answer.get("visual_mode")=="custom3d"
        assert answer.get("sources") and all(s["document_id"]==did for s in answer["sources"])
        ws=answer["field_workspace"];assert ws["status"]=="computed",ws
        assert set(ws["parameters"])==set(expected)
        assert all(np.isclose(ws["parameters"][k],v,rtol=1e-7,atol=1e-12) for k,v in expected.items()),"AI-extracted inputs differ from the PDF"
        assert {f["id"] for f in answer["sampled_fields3d"]}=={"radius","tracer","velocity"}
        assert all(s.get("field3d") and s.get("shared_world3d") for s in answer["steps"])
        report["checks"]={"source_parameter_identity":True,"actual_api_computed_fields":True}
        trace=[];deadline=time.monotonic()+300;scrolled=False
        while time.monotonic()<deadline:
            snap=page.evaluate("""()=>{const d=document.querySelector('#studio-3d'),s=document.querySelector('#studio-svg');return {step:document.querySelector('#studio-count').textContent,playing:!document.querySelector('#studio-play').textContent.includes('Play'),audio:s.dataset.audio,ready:d.dataset.ready,progress:d.dataset.renderedProgress,world:d.dataset.renderedWorldProgress,instance:d.dataset.worldInstance,error:d.dataset.customError}}""")
            if not trace or snap!=trace[-1]:trace.append(snap)
            if snap.get("error"):raise ValueError(snap["error"])
            if snap.get("ready")=="true" and not scrolled:board_visible(page,"#studio-3d");scrolled=True
            if not snap["playing"] and any(t.get("audio")=="playing" for t in trace):break
            page.wait_for_timeout(150)
        else:raise ValueError("Narrated lesson did not complete")
        report["trace"]=trace;report["audio"]=audio;save()
        assert len({t["step"] for t in trace if t.get("audio")=="playing"})==len(answer["steps"])
        assert any(a["status"]==200 and a["backend"]=="piper-neural" for a in audio)
        page.wait_for_timeout(1000)
        stop_capture(capture,video);capture=None
        volume=subprocess.run(["ffmpeg","-hide_banner","-i",str(video),"-vn","-af","volumedetect","-f","null","-"],capture_output=True,text=True).stderr
        match=re.search(r"max_volume: (-?[0-9.]+) dB",volume)
        report["max_audio_db"]=float(match.group(1)) if match else None
        assert report["max_audio_db"] is not None and report["max_audio_db"]>-50
        report["checks"]["actual_neural_audio"]=True
        page.locator("#studio-steps button").nth(0).click()
        wait_for(page,"document.querySelector('#studio-3d').dataset.ready==='true'",timeout=20000)
        host=page.locator("#studio-3d");host.scroll_into_view_if_needed()
        samples=[];changed=0;previous=None;frames=OUT/"frames";frames.mkdir(exist_ok=True)
        previous_reads={}
        for i in range(81):
            sample=page.evaluate("""p=>new Promise((resolve,reject)=>{const f=document.querySelector('#studio-3d iframe'),timer=setTimeout(()=>{window.removeEventListener('message',listen);reject(Error('Scene inspection timeout'));},12000);function listen(e){if(e.source!==f.contentWindow||e.origin!=='null'||e.data?.channel!=='declic-custom3d')return;if(e.data.kind==='error'){clearTimeout(timer);window.removeEventListener('message',listen);reject(Error(e.data.message));return;}if(!e.data.graph||Math.abs(e.data.progress-p)>1e-8)return;clearTimeout(timer);window.removeEventListener('message',listen);resolve(e.data);}window.addEventListener('message',listen);f.contentWindow.postMessage({channel:'declic-custom3d',kind:'inspect',progress:p},'*');})""",i/80)
            reads=sample.get("visual",{}).get("sampled_field_reads",{})
            if any(reads.get(k,0)<=previous_reads.get(k,0) for k in ("radius","tracer","velocity")):raise ValueError("Not all computed fields consumed at phase "+str(i))
            previous_reads=reads
            page.wait_for_timeout(70);target=frames/f"frame-{i:03d}.png";host.screenshot(path=str(target))
            im=Image.open(target).convert("RGB")
            if previous is not None and ImageChops.difference(im,previous).getbbox():changed+=1
            previous=im;samples.append(sample)
            if i%10==0:(OUT/"phase-samples.json").write_text(json.dumps(samples))
        (OUT/"phase-samples.json").write_text(json.dumps(samples))
        sheet=Image.new("RGB",(1500,1050),"white")
        for j,i in enumerate(range(0,81,10)):
            im=Image.open(frames/f"frame-{i:03d}.png").convert("RGB");im.thumbnail((500,330))
            x=j%3*500;y=j//3*350;ImageDraw.Draw(sheet).text((x+6,y+3),f"Phase {i:02d}",fill="black");sheet.paste(im,(x,y+20))
        sheet.save(OUT/"contact-sheet.png")
        report.update(phases=len(samples),changed_frames=changed,field_reads=previous_reads)
        # Each distributed field must sample the full domain, not repeatedly
        # query one point. Keep all failed frames and receipts before rejecting.
        coverage=[sample.get("visual",{}).get("sampled_field_coverage",{}) for sample in samples]
        minimums={k:{"bins":min(r.get(k,{}).get("spatial_bins",0) for r in coverage),"span":min(r.get(k,{}).get("normalized_span",0) for r in coverage)} for k in ("radius","tracer","velocity")}
        report["minimum_spatial_coverage"]=minimums
        temporal=[sample.get("visual",{}).get("sampled_field_temporal_coverage",{}) for sample in samples]
        report["maximum_field_phase_error"]={k:max(r.get(k,{}).get("max_phase_error",1.) for r in temporal) for k in ("radius","tracer","velocity")}
        save()
        report["field_causality"]=verify_field_causality(browser,answer);save()
        assert changed>=5 and not report["browser_errors"]
        assert all(v["bins"]>=8 and v["span"]>=.75 for v in minimums.values()),"Spatial field collapsed to inadequate coordinate coverage"
        assert all(v<=1e-9 for v in report["maximum_field_phase_error"].values()),"Field sampled a different physical time than the rendered phase"
        assert report["field_causality"]["passed"],"Label-free geometry or independent field visual sensitivity failed"
        report["status"]="technical_pass_visual_review_required"
    except Exception as e:
        report.update(status="failed",error=type(e).__name__+": "+str(e)[:800]);page.screenshot(path=str(OUT/"failure.png"));raise
    finally:
        if capture is not None:stop_capture(capture,video)
        report["audio"]=audio;save();ctx.close();browser.close()
