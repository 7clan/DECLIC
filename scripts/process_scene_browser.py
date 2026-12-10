"""Render actual process scenes with the existing DÉCLIC viewer; verify actor state."""
import hashlib,json,math,subprocess,sys,threading
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright
from PIL import Image,ImageChops

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main(out):
    root=Path.cwd().resolve();out=out.resolve()
    report=json.loads((out/"motion-report.json").read_text())
    track=json.loads((out/"track.json").read_text())
    if report.get("required_motion"):
        assert report["decision"]=="scene" and len(track["phases"])==81,"Required animation cannot pass as static"
    original=json.loads((out/"original-track.json").read_text())
    assert digest(out/"model.glb")==report["source_model_sha256"]==report["output_model_sha256"]
    assert track["meshes"]==original["meshes"]
    assert track["phases"][0]["world_transforms"]==original["phases"][0]["world_transforms"]
    assert track["phases"][-1]["world_transforms"]==original["phases"][0]["world_transforms"]
    relative=out.relative_to(root).as_posix()
    (out/"proof.html").write_text("""<!doctype html><meta charset="utf-8">
<title>DÉCLIC illustrative motion proof</title>
<style>body{margin:0;background:#fff;font:16px system-ui} header{padding:14px 20px} #model{width:100vw;height:calc(100vh - 80px)} </style>
<header><b>DÉCLIC — process scene experiment</b><div id="scope"></div></header><div id="model"></div>
<script type="importmap">{"imports":{"three":"/frontend3d/node_modules/three/build/three.module.js","three/addons/":"/frontend3d/node_modules/three/examples/jsm/"}}</script>
<script type="module">
import {createReference} from '/app/static/studio3d-reference.mjs';
const track=await fetch('./track.json').then(r=>r.json());
const model=await fetch('./model.glb').then(r=>r.arrayBuffer());
document.querySelector('#scope').textContent=track.process_scene?'Schematic process scene — constructed objects and illustrative paths':track.illustrative_motion?'Illustrative transformation — no physiological solver':'Static reference — no supported motion';
window.ref=await createReference(document.querySelector('#model'),model,track,{id:'archive',external_static:true},0,()=>true);
window.ready=!!window.ref;
</script>""",encoding="utf-8")
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(root)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    errors=[];maximum=0;vertex_peak=0.;signal_ids=set();canvas_base=None;changed_canvas=0;last_effect=None; actor_states={}; actor_error=0.; active_stages=set(); actor_changed=set(); seen_visible=set(); actor_pixel_checks=[]; conduit_peak=0.; reference_toggle_verified=False; reference_pixel_checks=[]
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader"])
            page=browser.new_page(viewport={"width":1200,"height":820},device_scale_factor=1)
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto("http://127.0.0.1:"+str(server.server_port)+"/"+relative+"/proof.html")
            page.wait_for_function("window.ready === true",timeout=60000)
            for i,phase in enumerate(track["phases"]):
                state=page.evaluate("(x)=>{window.ref.update(x);return window.ref.snapshot();}",phase["progress"])
                assert state["drawTriangles"]>0 and state["phase"]==i
                for gid,m in phase["world_transforms"].items():
                    got=state["sourceTransforms"][gid]
                    maximum=max(maximum,max(abs(got[r][c]-m[r][c]) for r in range(4) for c in range(4)))
                scene=state.get("processScene")
                if track.get("process_scene"):
                    assert scene and scene["stage"]==phase["process_stage"]
                    active_stages.add(scene["stage"])
                    if track["process_scene"].get("representation") in ("schematic","hybrid"):
                        assert scene["representation"]==track["process_scene"]["representation"] and scene["layerVisible"]
                        if track["process_scene"].get("reference_layout"):assert state["referenceVisible"],"Source anatomy must remain visible during animation"
                        assert scene["conduitCount"]==report["conduit_count"]
                        conduit_peak=max(conduit_peak,scene["pulsePeak"])
                    expected={x["id"]:x for x in phase["process_instances"]}
                    assert set(expected)=={x["id"] for x in scene["actors"]}
                    for a in scene["actors"]:
                        e=expected[a["id"]]
                        assert a["visible"]==e["visible"],"Actor visibility differs from authored track"
                        actor_error=max(actor_error,max(abs(x-y) for x,y in zip(a["position"],e["position"])))
                        if a["visible"]:
                            seen_visible.add(a["id"])
                            current=a["position"]+a["scale"]
                            if a["id"] in actor_states and max(abs(x-y) for x,y in zip(actor_states[a["id"]],current))>1e-5:actor_changed.add(a["id"])
                            actor_states.setdefault(a["id"],current)
                effects=state.get("biologicalEffects") or {}
                vertex_peak=max(vertex_peak,effects.get("maxVertexDisplacement",0))
                if effects.get("visibleSignals",0):
                    signal_ids.update(s["component"] for s in effects["activeSignals"])
                if i in (0,len(track["phases"])-1):
                    assert effects.get("maxVertexDisplacement",0)==0 and effects.get("visibleSignals",0)==0
                if len(track["phases"])>1 or i==0:
                    page.screenshot(path=str(out/f"frame-{i:03}.png"))
                    # Exclude UI text, timeline scrubber and labels from pixel evidence.
                    import io
                    pixels=Image.open(io.BytesIO(page.locator("#model canvas").screenshot())).convert("RGB")
                    if track.get("process_scene") and report.get("actor_count",0) and i%10==0:
                        page.evaluate("window.ref.setProcessActorVisibility(false)")
                        without=Image.open(io.BytesIO(page.locator("#model canvas").screenshot())).convert("RGB")
                        page.evaluate("window.ref.setProcessActorVisibility(true)")
                        d=ImageChops.difference(pixels,without).convert("L")
                        actor_pixel_checks.append({"phase":i,"changed_pixels":sum(d.histogram()[8:])})
                    if track.get("process_scene",{}).get("reference_layout") and i in (0,40,80):
                        page.evaluate("window.ref.setProcessReferenceVisibility(false)")
                        without_reference=Image.open(io.BytesIO(page.locator("#model canvas").screenshot())).convert("RGB")
                        page.evaluate("window.ref.setProcessReferenceVisibility(true)")
                        d=ImageChops.difference(pixels,without_reference).convert("L")
                        reference_pixel_checks.append({"phase":i,"changed_pixels":sum(d.histogram()[8:])})
                    if canvas_base is None:canvas_base=pixels
                    elif 0<i<len(track["phases"])-1:
                        delta=ImageChops.difference(canvas_base,pixels).convert("L")
                        if sum(delta.histogram()[8:])>200:changed_canvas+=1
                    last_effect=effects
            if track.get("process_scene",{}).get("representation") in ("schematic","hybrid"):
                page.get_by_role("button",name="Show original reference").click()
                assert not page.evaluate("window.ref.snapshot().processScene.layerVisible")
                page.screenshot(path=str(out/"original-reference-view.png"))
                page.get_by_role("button",name="Show functional schematic").click()
                assert page.evaluate("window.ref.snapshot().processScene.layerVisible")
                reference_toggle_verified=True
            browser.close()
    finally:server.shutdown()
    assert not errors,errors
    assert maximum<1e-9,maximum
    changed=0
    if report["decision"] in ("animate","scene"):
        base=Image.open(out/"frame-000.png").convert("RGB")
        for i in range(1,80):
            diff=ImageChops.difference(base,Image.open(out/f"frame-{i:03}.png").convert("RGB"))
            if diff.getbbox():changed+=1
        assert changed_canvas>0,"Model canvas did not change independently of UI"
        if report.get("actor_count",0):
            assert actor_changed and seen_visible,"No visible actor motion"
            assert any(x["changed_pixels"]>50 for x in actor_pixel_checks),"Authored actors are not visibly rendered"
        assert actor_error<1e-9
        if report["decision"]=="scene":assert len(active_stages)==report["stage_count"],"A stage was skipped by the sampled timeline"
        if track.get("process_scene",{}).get("reference_layout"):
            assert len(reference_pixel_checks)==3 and all(x["changed_pixels"]>200 for x in reference_pixel_checks),"Retrieved source geometry not visibly preserved"
        if report.get("conduit_pulse_count",0):assert conduit_peak>1e-3,"Conduit narrowing did not render"
        if report.get("wave_count",0):assert vertex_peak>1e-5,"Authored wave did not deform rendered vertices"
        if report.get("signal_count",0):assert len(signal_ids)>=2,"Authored activity did not visit distinct visible components"
        subprocess.run(["ffmpeg","-y","-loglevel","error","-framerate",str(80/report["duration_illustrative_seconds"]),"-i",str(out/"frame-%03d.png"),"-c:v","libx264","-pix_fmt","yuv420p","-movflags","+faststart",str(out/"illustrative-motion.mp4")],check=True)
    proof={"browser_phase_count":len(track["phases"]),"max_matrix_error":maximum,"changed_frame_count":changed,"changed_model_canvas_frames":changed_canvas,"max_rendered_vertex_displacement":vertex_peak,"visible_signal_component_ids":sorted(signal_ids),"browser_errors":errors,"source_model_unchanged":True,"conduit_peak_narrowing":conduit_peak,"reference_toggle_verified":reference_toggle_verified,"reference_pixel_checks":reference_pixel_checks,"actor_pixel_checks":actor_pixel_checks,"visible_actor_instances":len(seen_visible),"moving_visible_actor_instances":len(actor_changed),"max_actor_position_error":actor_error,"rendered_stages":len(active_stages),"scope":"Standalone process-scene renderer proof; not a full narrated lesson, verified internal route or solver."}
    (out/"browser-proof.json").write_text(json.dumps(proof,indent=2))
    print(json.dumps(proof),flush=True)
if __name__=="__main__":main(Path(sys.argv[1]))
