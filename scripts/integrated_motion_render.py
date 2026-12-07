"""Exercise actual existing sandbox and record fixed-phase rendered frames.
No cloud requests. Exact archived scenes and compiled replays.
The video is a sampled phase animation, not real-time FPS evidence.
"""
import json,time,subprocess,os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from PIL import Image,ImageChops
from scripts.browser_wait import wait_for
OUT=Path(os.getenv("DECLIC_LOCAL_PROOF_DIR","locked-replay-proof"))
report={}
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader"])
    page=browser.new_page(viewport={"width":1280,"height":900})
    external=[]
    def guard(route):
        if route.request.url.startswith(("http://127.0.0.1:8000/","blob:","data:")):route.continue_()
        else:external.append(route.request.url.split("?")[0]);route.abort()
    page.route("**/*",guard)
    page.goto("http://127.0.0.1:8000")
    page.locator("#demo-login").click()
    expect(page.locator("#auth-overlay")).to_be_hidden()
    page.locator('[data-view="studio"]').click()
    for name in json.loads((OUT/"expected-contracts.json").read_text()):
        path=OUT/(name+".json")
        if not path.exists():continue
        result=json.loads(path.read_text())
        folder=OUT/name;folder.mkdir(exist_ok=True)
        start=time.perf_counter()
        page.evaluate("""code=>{
          const host=document.getElementById('studio-3d');host.hidden=false;host.replaceChildren();document.getElementById('studio-svg').style.display='none';
          window.sandboxEvents=[];if(window.localProbe)removeEventListener('message',window.localProbe);
          const f=document.createElement('iframe');f.setAttribute('sandbox','allow-scripts');f.style.cssText='width:100%;height:100%;border:0';f.src='/studio3d-sandbox';
          window.localProbe=e=>{if(e.source!==f.contentWindow||e.origin!=='null'||e.data?.channel!=='declic-custom3d')return;window.sandboxEvents.push(e.data);if(e.data.kind==='loaded')f.contentWindow.postMessage({channel:'declic-custom3d',kind:'init',code,progress:0,lang:'en'},'*');};
          addEventListener('message',window.localProbe);host.append(f);
        }""",result["lesson"]["world_code"])
        wait_for(page,"sandboxEvents.some(e=>e.kind==='rendered'||e.kind==='error')",timeout=15000)
        events=page.evaluate("sandboxEvents")
        assert not any(e["kind"]=="error" for e in events),events
        init=time.perf_counter()-start
        initial_visual=next((e.get("visual",{}) for e in events if e["kind"]=="rendered"),{})
        (folder/"initial-camera.json").write_text(json.dumps(initial_visual,indent=2))
        host=page.locator("#studio-3d");host.scroll_into_view_if_needed()
        if result.get("inspection_view") is True:
            n=page.evaluate("sandboxEvents.length")
            page.frame_locator("#studio-3d iframe").get_by_role("button",name="See inside",exact=True).click(timeout=5000)
            wait_for(page,"n=>sandboxEvents.slice(n).some(e=>e.kind==='rendered'&&e.visual?.automatic_cutaway===true)",n,timeout=10000)
            inspection_visual=page.evaluate("()=>[...sandboxEvents].reverse().find(e=>e.kind===\'rendered\')?.visual||{}")
            (folder/"inspection-camera.json").write_text(json.dumps(inspection_visual,indent=2))
        if result.get("focus_view") is True:
            n=page.evaluate("sandboxEvents.length")
            page.frame_locator("#studio-3d iframe").get_by_role("button",name="Hide labels",exact=True).click(timeout=5000)
            wait_for(page,"n=>sandboxEvents.slice(n).some(e=>e.kind==='rendered'&&e.showLabels===false)",n,timeout=10000)
            (folder/"focus-camera.json").write_text(json.dumps(page.evaluate("()=>[...sandboxEvents].reverse().find(e=>e.kind==='rendered')?.visual||{}"),indent=2))
        render_diagnostics=[]
        first=None;changed=0;times=[];scene_samples=[];label_samples=[]
        for i in range(81):
            t=time.perf_counter()
            phase=i/80
            n=page.evaluate("sandboxEvents.length")
            page.evaluate("""p=>document.querySelector('#studio-3d iframe').contentWindow.postMessage({channel:'declic-custom3d',kind:'progress',progress:p},'*')""",phase)
            wait_for(page,"a=>sandboxEvents.slice(a.n).some(e=>e.kind==='error'||(e.kind==='rendered'&&Math.abs(e.progress-a.p)<1e-8))",{"n":n,"p":phase},timeout=10000)
            assert not any(e["kind"]=="error" for e in page.evaluate("sandboxEvents.slice("+str(n)+")"))
            # Render acknowledgement, then screenshot from actual compositor.
            page.wait_for_timeout(40)
            file=folder/("frame-%03d.png"%i);host.screenshot(path=str(file))
            image=Image.open(file).convert("RGB")
            if first is None:first=image.copy()
            elif ImageChops.difference(first,image).getbbox():changed+=1
            sample=page.evaluate("""p=>new Promise((resolve,reject)=>{const frame=document.querySelector('#studio-3d iframe'),timer=setTimeout(()=>{window.removeEventListener('message',listen);reject(Error('Scene inspection timeout'));},8000);function listen(e){if(e.source!==frame.contentWindow||e.origin!=='null'||e.data?.channel!=='declic-custom3d'||!e.data.graph||Math.abs(e.data.progress-p)>1e-8)return;clearTimeout(timer);window.removeEventListener('message',listen);resolve({progress:e.data.progress,graph:e.data.graph});}window.addEventListener('message',listen);frame.contentWindow.postMessage({channel:'declic-custom3d',kind:'inspect',progress:p},'*');})""",phase)
            scene_samples.append(sample)
            visual=page.evaluate("""()=>[...sandboxEvents].reverse().find(e=>e.kind==='rendered')?.visual||{}""")
            label_samples.append({"phase":phase,"labels":visual.get("label_screen_positions",[])})
            render_diagnostics.append({"phase":phase,"automatic_cutaway":visual.get("automatic_cutaway"),"local_clipped_mesh_count":visual.get("local_clipped_mesh_count"),"temporary_faded_mesh_count":visual.get("temporary_faded_mesh_count"),"camera_distance":visual.get("camera_distance"),"visible_labels":visual.get("visible_labels"),"physical_bounds":visual.get("physical_bounds")})
            times.append(time.perf_counter()-t)
        (folder/"presentation-samples.json").write_text(json.dumps(render_diagnostics,indent=2))
        (folder/"label-samples.json").write_text(json.dumps(label_samples,indent=2))
        (folder/"scene-samples.json").write_text(json.dumps(scene_samples,indent=2))
        subprocess.run(["ffmpeg","-y","-loglevel","error","-framerate","20","-i",str(folder/"frame-%03d.png"),"-vf","pad=ceil(iw/2)*2:ceil(ih/2)*2","-c:v","libx264","-pix_fmt","yuv420p",str(OUT/(name+"-sampled.mp4"))],check=True)
        report[name]={"phases":81,"telemetry_phases":len(scene_samples),"changed_frames":changed,"initial_camera":initial_visual.get("motion_framing"),"initial_render_seconds":init,"phase_capture_p95_seconds":sorted(times)[int(.95*len(times))-1],"video_type":"fixed-phase sampled frames at 20 fps, not realtime performance measurement"}
        if os.getenv("DECLIC_ARCHIVE_VISUAL_REPLAY")!="1":assert changed>0
    browser.close()
(OUT/"render-report.json").write_text(json.dumps({"cases":report,"blocked_external_requests":external,"scientific_certification":False},indent=2))
assert len(report)==len(json.loads((OUT/"expected-contracts.json").read_text())),report
