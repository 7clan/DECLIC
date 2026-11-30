"""Browser isolation tests with deterministic code. Not live-AI evidence."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from PIL import Image,ImageChops
from io import BytesIO

OUT=Path("studio3d-proof");OUT.mkdir(exist_ok=True)
report={}
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader"])
    page=browser.new_page(viewport={"width":1440,"height":1000})
    page.goto("http://127.0.0.1:8000")
    page.locator("#demo-login").click()
    expect(page.locator("#auth-overlay")).to_be_hidden()
    page.locator('[data-view="studio"]').click()
    attempted=[]
    page.on("request",lambda r:attempted.append(r.url) if "sandbox-leak-probe" in r.url else None)
    def start(code):
        page.evaluate("""code=>{
          const host=document.getElementById('studio-3d');host.hidden=false;host.replaceChildren();document.getElementById('studio-svg').style.display='none';
          window.sandboxEvents=[];if(window.sandboxProbeListener)removeEventListener('message',window.sandboxProbeListener);
          const f=document.createElement('iframe');f.setAttribute('sandbox','allow-scripts');f.style.cssText='width:100%;height:100%;border:0';f.src='/studio3d-sandbox';
          window.sandboxProbeListener=e=>{if(e.source!==f.contentWindow||e.origin!=='null'||e.data?.channel!=='declic-custom3d')return;window.sandboxEvents.push(e.data);if(e.data.kind==='loaded')f.contentWindow.postMessage({channel:'declic-custom3d',kind:'init',code,progress:0},'*');};
          addEventListener('message',window.sandboxProbeListener);host.append(f);
        }""",code)
    # A procedural, genuinely three-dimensional shape with deterministic animation.
    code="""const g=new THREE.Group();scene.add(g);for(let i=0;i<18;i++){const m=new THREE.Mesh(new THREE.BoxGeometry(.45,.55,.8),new THREE.MeshStandardMaterial({color:0x3788d7}));const a=i*Math.PI/9;m.position.set(2*Math.cos(a),0,2*Math.sin(a));m.rotation.y=-a;g.add(m);}api.bounds([0,0,0],2.8);return p=>{g.rotation.y=p*Math.PI;};"""
    start(code)
    page.wait_for_function("sandboxEvents.some(e=>e.kind==='rendered')",timeout=15000)
    frame=page.locator("#studio-3d iframe")
    host=page.locator("#studio-3d")
    host.scroll_into_view_if_needed()
    a=Image.open(BytesIO(host.screenshot())).convert("RGB")
    frame.evaluate("e=>e.style.visibility='hidden'")
    b=Image.open(BytesIO(host.screenshot())).convert("RGB")
    frame.evaluate("e=>e.style.visibility='visible'")
    diff=ImageChops.difference(a,b)
    mask=ImageChops.lighter(ImageChops.lighter(diff.getchannel("R"),diff.getchannel("G")),diff.getchannel("B"))
    assert sum(mask.histogram()[18:])/(a.width*a.height)>.003,"Custom scene invisible"
    page.evaluate("""()=>document.querySelector('#studio-3d iframe').contentWindow.postMessage({channel:'declic-custom3d',kind:'progress',progress:.37},'*')""")
    page.wait_for_function("sandboxEvents.filter(e=>e.kind==='rendered').length>=2")
    c=Image.open(BytesIO(host.screenshot())).convert("RGB")
    assert ImageChops.difference(a,c).getbbox(),"Custom animation did not change actual pixels"
    host.screenshot(path=str(OUT/"custom-procedural-fixture.png"))
    report["procedural_pixels_and_motion"]=True
    # CSP must stop both fetch and script imports; opaque origin denies private DBs.
    probe="""if(typeof document!=='undefined'||typeof localStorage!=='undefined'||typeof Worker!=='undefined')throw Error('Unexpected private or nested worker capability');let blocked=false;try{importScripts('http://127.0.0.1:8000/sandbox-leak-probe.js')}catch(e){blocked=true}if(!blocked)throw Error('Script import allowed');fetch('http://127.0.0.1:8000/sandbox-leak-probe').then(()=>{throw Error('Fetch succeeded')}).catch(()=>{});try{const req=indexedDB.open('declic-private');req.onsuccess=()=>{throw Error('Opaque storage unexpectedly accessible')};}catch(e){}scene.add(new THREE.Mesh(new THREE.SphereGeometry(1),new THREE.MeshStandardMaterial({color:0x33aa55})));"""
    start(probe)
    page.wait_for_function("sandboxEvents.some(e=>e.kind==='rendered')",timeout=15000)
    page.wait_for_timeout(1000)
    assert not attempted,attempted
    assert not page.evaluate("sandboxEvents.some(e=>e.kind==='error')")
    report["network_probe_no_requests"]=True
    start("while(true){}")
    page.wait_for_function("sandboxEvents.some(e=>e.kind==='error'&&e.message.includes('time limit'))",timeout=15000)
    report["runaway_worker_terminated"]=True
    browser.close()
(OUT/"custom-sandbox-regression.json").write_text(json.dumps(report,indent=2))
