"""Render the exact archive-derived motion with the existing DÉCLIC viewer."""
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
    original=json.loads((out/"original-track.json").read_text())
    assert digest(out/"model.glb")==report["source_model_sha256"]==report["output_model_sha256"]
    assert track["meshes"]==original["meshes"]
    assert track["phases"][0]["world_transforms"]==original["phases"][0]["world_transforms"]
    assert track["phases"][-1]["world_transforms"]==original["phases"][0]["world_transforms"]
    relative=out.relative_to(root).as_posix()
    (out/"proof.html").write_text("""<!doctype html><meta charset="utf-8">
<title>DÉCLIC illustrative motion proof</title>
<style>body{margin:0;background:#fff;font:16px system-ui} header{padding:14px 20px} #model{width:100vw;height:calc(100vh - 80px)} </style>
<header><b>DÉCLIC — archived model motion experiment</b><div id="scope"></div></header><div id="model"></div>
<script type="importmap">{"imports":{"three":"/frontend3d/node_modules/three/build/three.module.js","three/addons/":"/frontend3d/node_modules/three/examples/jsm/"}}</script>
<script type="module">
import {createReference} from '/app/static/studio3d-reference.mjs';
const track=await fetch('./track.json').then(r=>r.json());
const model=await fetch('./model.glb').then(r=>r.arrayBuffer());
document.querySelector('#scope').textContent=track.illustrative_motion?'Illustrative transformation — no physiological solver':'Static reference — no supported motion';
window.ref=await createReference(document.querySelector('#model'),model,track,{id:'archive',external_static:true},0,()=>true);
window.ready=!!window.ref;
</script>""",encoding="utf-8")
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(root)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    errors=[];maximum=0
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
                if len(track["phases"])>1 or i==0:
                    page.screenshot(path=str(out/f"frame-{i:03}.png"))
            browser.close()
    finally:server.shutdown()
    assert not errors,errors
    assert maximum<1e-9,maximum
    changed=0
    if report["decision"]=="animate":
        base=Image.open(out/"frame-000.png").convert("RGB")
        for i in range(1,80):
            diff=ImageChops.difference(base,Image.open(out/f"frame-{i:03}.png").convert("RGB"))
            if diff.getbbox():changed+=1
        assert changed>0,"Rendered pixels did not change"
        subprocess.run(["ffmpeg","-y","-loglevel","error","-framerate",str(80/report["duration_illustrative_seconds"]),"-i",str(out/"frame-%03d.png"),"-c:v","libx264","-pix_fmt","yuv420p","-movflags","+faststart",str(out/"illustrative-motion.mp4")],check=True)
    proof={"browser_phase_count":len(track["phases"]),"max_matrix_error":maximum,"changed_frame_count":changed,"browser_errors":errors,"source_model_unchanged":True,"scope":"Archived geometry with existing DÉCLIC renderer; standalone motion experiment, not a full narrated app lesson or solver."}
    (out/"browser-proof.json").write_text(json.dumps(proof,indent=2))
    print(json.dumps(proof),flush=True)
if __name__=="__main__":main(Path(sys.argv[1]))
