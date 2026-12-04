"""Browser isolation tests with deterministic code. Not live-AI evidence."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from PIL import Image,ImageChops
from io import BytesIO
from browser_wait import wait_for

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
    def ready():
        wait_for(page,"sandboxEvents.some(e=>e.kind==='rendered'||e.kind==='error')",timeout=15000)
        events=page.evaluate("sandboxEvents")
        assert not any(e["kind"]=="error" for e in events),events
        assert any(e["kind"]=="rendered" for e in events),events
    start(code)
    ready()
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
    wait_for(page,"sandboxEvents.filter(e=>e.kind==='rendered').length>=2")
    c=Image.open(BytesIO(host.screenshot())).convert("RGB")
    assert ImageChops.difference(a,c).getbbox(),"Custom animation did not change actual pixels"
    host.screenshot(path=str(OUT/"custom-procedural-fixture.png"))
    report["procedural_pixels_and_motion"]=True
    # Different AI calling conventions, not a subject-specific rewrite.
    for prefix in ["const {THREE,scene,api}=arguments[0];", "const THREE=arguments[0].THREE;const scene=arguments[1];const api=arguments[2];"]:
        start(prefix+code)
        ready()
        before=Image.open(BytesIO(host.screenshot())).convert("RGB")
        page.evaluate("""()=>document.querySelector('#studio-3d iframe').contentWindow.postMessage({channel:'declic-custom3d',kind:'progress',progress:.37},'*')""")
        wait_for(page,"sandboxEvents.filter(e=>e.kind==='rendered').length>=2")
        after=Image.open(BytesIO(host.screenshot())).convert("RGB")
        assert ImageChops.difference(before,after).getbbox(),"Alternate calling convention failed to animate"
    report["alternate_calling_conventions"]=True
    # Complete function builders are common across models and subjects.
    wrappers=[
        "function(p){const {THREE,scene,api}=arguments[0];"+code+"}",
        "function build(THREE,scene,api){"+code+"};",
        "({THREE,scene,api})=>{"+code+"}"
    ]
    for wrapped in wrappers:
        start(wrapped)
        ready()
        before=Image.open(BytesIO(host.screenshot())).convert("RGB")
        page.evaluate("""()=>document.querySelector('#studio-3d iframe').contentWindow.postMessage({channel:'declic-custom3d',kind:'progress',progress:.37},'*')""")
        wait_for(page,"sandboxEvents.filter(e=>e.kind==='rendered').length>=2")
        after=Image.open(BytesIO(host.screenshot())).convert("RGB")
        assert ImageChops.difference(before,after).getbbox(),"Wrapped builder failed to animate"
    report["function_builder_conventions"]=True
    # Geometry helper test in an unfamiliar abstract arrangement, no AI fixture.
    spatial="""const m=new THREE.MeshStandardMaterial({color:0x427caf});const s=api.segment([-2,-1,0],[2,1,1]);s.spin.add(new THREE.Mesh(new THREE.BoxGeometry(.7,s.length,.7),m));scene.add(s.mount);scene.add(api.hollowCylinder([0,-2,-1],[0,2,-1],.6,.4,m));scene.add(api.cylinder([-2,0,2],[2,0,2],.2,m));return p=>{s.spin.rotation.y=p*2;};"""
    start(spatial)
    ready()
    before=Image.open(BytesIO(host.screenshot())).convert("RGB")
    page.evaluate("""()=>document.querySelector('#studio-3d iframe').contentWindow.postMessage({channel:'declic-custom3d',kind:'progress',progress:.37},'*')""")
    wait_for(page,"sandboxEvents.filter(e=>e.kind==='rendered').length>=2")
    after=Image.open(BytesIO(host.screenshot())).convert("RGB")
    assert ImageChops.difference(before,after).getbbox(),"Spatial utility model did not animate"
    report["optional_spatial_tools_render_and_animate"]=True
    # Unparented helper-created geometry and zero-length starting state.
    # Independent abstract fixture, not a copy of the failed lesson.
    start("""const m=new THREE.MeshBasicMaterial({color:0xee1111});const a=[0,-1,0],b=[2,2,0];const obj=api.cylinder(a,a,.4,m);const tube=api.hollowCylinder([-2,-1,0],[-2,2,0],.5,.3,m);api.bounds([0,0,0],3);return p=>{const end=api.pointOn(a,b,p);api.alignY(obj,a,end);obj.scale.y=end.distanceTo(new THREE.Vector3(...a));};""")
    ready()
    page.wait_for_timeout(200)
    before=Image.open(BytesIO(host.screenshot())).convert("RGB")
    assert sum(r>160 and g<80 and b<80 for r,g,b in before.getdata())>100,"Unparented tube is not visible"
    page.evaluate("""()=>document.querySelector('#studio-3d iframe').contentWindow.postMessage({channel:'declic-custom3d',kind:'progress',progress:.8},'*')""")
    wait_for(page,"sandboxEvents.filter(e=>e.kind==='rendered').length>=2")
    page.wait_for_timeout(200)
    after=Image.open(BytesIO(host.screenshot())).convert("RGB")
    assert ImageChops.difference(before,after).getbbox(),"Collapsed geometry did not expand"
    report["collapsed_geometry_and_automatic_attachment"]=True
    # Test visibility of genuine internal geometry through two different shells.
    def red_pixels(name):
        # Worker acknowledgement precedes the browser compositor's next frame.
        page.wait_for_timeout(200)
        im=Image.open(BytesIO(host.screenshot())).convert("RGB")
        im.save(OUT/(name+".png"))
        return sum(r>160 and g<80 and b<80 for r,g,b in im.getdata())
    for case,geometry in (("box","new THREE.BoxGeometry(4,4,4)"),("sphere","new THREE.SphereGeometry(2,48,32)")):
        fixture="const outer=new THREE.Mesh("+geometry+",new THREE.MeshBasicMaterial({color:0x778899}));const inner=new THREE.Mesh(new THREE.SphereGeometry(.85),new THREE.MeshBasicMaterial({color:0xee1111}));scene.add(outer,inner);api.bounds([0,0,0],2.8);"
        start(fixture);ready()
        normal=red_pixels(case+'-normal')
        button=page.frame_locator("#studio-3d iframe").get_by_role("button",name="Section view")
        button.click()
        wait_for(page,"sandboxEvents.some(e=>e.kind==='rendered'&&e.section===true)")
        revealed=red_pixels(case+'-section')
        assert revealed>normal+100,(geometry,normal,revealed)
        button.click()
        wait_for(page,"sandboxEvents.filter(e=>e.kind==='rendered'&&e.section===false).length>=2")
        assert red_pixels(case+"-restored")<=normal+30,"Section toggle did not restore full geometry"
        start(fixture+"api.cutaway(outer,[-1,-1,-1],[0,0,0]);")
        ready()
        assert red_pixels(case+"-local-cutaway")>normal+100,"AI-controlled cutaway did not expose interior"
    report["reversible_section_and_local_cutaway"]=True
    # A different enclosure and moving component, with a tracked internal
    # event. Camera-facing clipping should remain selective when orbiting.
    start("""const shell=new THREE.Mesh(new THREE.CylinderGeometry(2,2,5,48),new THREE.MeshBasicMaterial({color:0x778899}));const core=new THREE.Mesh(new THREE.BoxGeometry(.8,.8,.8),new THREE.MeshBasicMaterial({color:0xee1111}));scene.add(shell,core);api.expose(shell,[0,0,0]);api.bounds([0,0,0],3.5);const motion=api.track(core,[{at:0,position:[0,-1.4,0]},{at:.25,position:[0,-1.4,0]},{at:.75,position:[0,1.4,0]},{at:1,position:[0,1.4,0]}]);return p=>motion(p);""")
    ready()
    assert red_pixels("camera-cutaway-start")>100,"Selective cutaway hid internal component"
    before=Image.open(BytesIO(host.screenshot())).convert("RGB")
    page.evaluate("""()=>document.querySelector('#studio-3d iframe').contentWindow.postMessage({channel:'declic-custom3d',kind:'progress',progress:.75},'*')""")
    wait_for(page,"sandboxEvents.some(e=>e.kind==='rendered'&&e.progress===.75)")
    assert red_pixels("camera-cutaway-end")>100
    after=Image.open(BytesIO(host.screenshot())).convert("RGB")
    assert ImageChops.difference(before,after).getbbox(),"Keyframe animation invisible"
    frame=page.locator("#studio-3d iframe");box=frame.bounding_box()
    page.mouse.move(box["x"]+box["width"]*.5,box["y"]+box["height"]*.5)
    page.mouse.down();page.mouse.move(box["x"]+box["width"]*.15,box["y"]+box["height"]*.5,steps=8);page.mouse.up()
    wait_for(page,"sandboxEvents.some(e=>e.kind==='rendered'&&Math.abs(e.camera[0]-.72)>.3)")
    assert red_pixels("camera-cutaway-orbit")>100,"Internal component disappeared after orbit"
    report["camera_facing_cutaway_and_keyframe_motion"]=True
    # Declarative graph inspection and actual HUD interaction.
    def graph_part(i,size,color,label,offset):
        return {"id":i,"parent_id":None,"local_offset":offset,"rotation":[0,0,0],"shapes":[{"kind":"box","size":size,"color":color,"opacity":1,"offset":[0,0,0],"rotation":[0,0,0]}],"module_code":"","physical":True,"attachment":None,"label":label,"expose":False}
    fixture={"parts":[graph_part("housing",[5,5,5],"#778899","Housing",[0,0,0]),graph_part("core",[1,1,1],"#ee1111","Moving core",[0,0,0])],"motion_code":"parts.core.position.y=p-.5;"}
    start("return api.assembleGraph("+json.dumps(fixture)+");")
    ready()
    wait_for(page,"sandboxEvents.some(e=>e.kind==='rendered'&&e.autoCutaway===false&&e.visual?.shells?.length===1)")
    first=page.evaluate("sandboxEvents.at(-1).visual")
    assert first["label_count"]==2 and first["visible_labels"]>0,first
    assert first["inspection_policy"]=="manual_opt_in" and first["temporary_faded_mesh_count"]==0,first
    assert first["local_clipped_mesh_count"]==0 and first["camera_facing_exposure_count"]==0,first
    opaque=red_pixels("inspection-default-solid")
    page.frame_locator("#studio-3d iframe").get_by_role("button",name="See inside").click()
    wait_for(page,"sandboxEvents.some(e=>e.kind==='rendered'&&e.autoCutaway===true&&e.visual?.temporary_faded_mesh_count>0)")
    exposed=red_pixels("inspection-transparent-labels")
    assert exposed>opaque+100,(opaque,exposed)
    page.frame_locator("#studio-3d iframe").get_by_role("button",name="Hide labels").click()
    wait_for(page,"sandboxEvents.some(e=>e.kind==='rendered'&&e.showLabels===false&&e.visual?.visible_labels===0)")
    red_pixels("inspection-labels-hidden")
    page.frame_locator("#studio-3d iframe").get_by_role("button",name="Restore shell").click()
    wait_for(page,"sandboxEvents.some(e=>e.kind==='rendered'&&e.autoCutaway===false)")
    restored=red_pixels("inspection-shell-restored")
    assert restored<=opaque+100,(opaque,restored)
    report["automatic_inspection_and_label_toggle"]=True
    report["manual_opt_in_inspection"]=True
    # Misclassified solid components must stay opaque by default, regardless
    # of an AI-supplied expose flag. A separate, explicit local clipping tool
    # retains its intentional behavior (covered by the earlier tests).
    solids=[graph_part("solid_a",[1,1,2],"#ee1111","Solid A",[-2,0,0]),graph_part("solid_b",[1,1,2],"#778899","Solid B",[2,0,0])]
    for component in solids:component["expose"]=True
    start("return api.assembleGraph("+json.dumps({"parts":solids,"motion_code":"parts.solid_b.rotation.z=p;"})+");")
    ready()
    wait_for(page,"sandboxEvents.some(e=>e.kind==='rendered'&&e.autoCutaway===false&&e.visual?.shells?.length===2)")
    first=page.evaluate("sandboxEvents.at(-1).visual")
    assert first["local_clipped_mesh_count"]==0 and first["camera_facing_exposure_count"]==0,first
    assert red_pixels("misclassified-solid-default")>100
    for fraction in (.25,.5,.75,1,0):
        page.evaluate("""p=>document.querySelector('#studio-3d iframe').contentWindow.postMessage({channel:'declic-custom3d',kind:'progress',progress:p},'*')""",fraction)
        wait_for(page,"p=>sandboxEvents.some(e=>e.kind==='rendered'&&Math.abs(e.progress-p)<1e-8&&e.autoCutaway===false&&e.visual?.temporary_faded_mesh_count===0&&e.visual?.local_clipped_mesh_count===0&&e.visual?.camera_facing_exposure_count===0)",fraction)
    report["incorrect_shell_hints_do_not_hide_solids"]=True
    # CSP must stop both fetch and script imports; opaque origin denies private DBs.
    probe="""if(typeof document!=='undefined'||typeof localStorage!=='undefined'||typeof Worker!=='undefined')throw Error('Unexpected private or nested worker capability');let blocked=false;try{importScripts('http://127.0.0.1:8000/sandbox-leak-probe.js')}catch(e){blocked=true}if(!blocked)throw Error('Script import allowed');fetch('http://127.0.0.1:8000/sandbox-leak-probe').then(()=>{throw Error('Fetch succeeded')}).catch(()=>{});let denied=false;try{indexedDB.open('declic-private')}catch(e){denied=e.name==='SecurityError'}if(!denied)throw Error('Private storage not synchronously denied');scene.add(new THREE.Mesh(new THREE.SphereGeometry(1),new THREE.MeshStandardMaterial({color:0x33aa55})));"""
    start(probe)
    ready()
    page.wait_for_timeout(1000)
    assert not attempted,attempted
    assert not page.evaluate("sandboxEvents.some(e=>e.kind==='error')")
    report["network_probe_no_requests"]=True
    start("while(true){}")
    wait_for(page,"sandboxEvents.some(e=>e.kind==='error'&&e.message.includes('time limit'))",timeout=15000)
    report["runaway_worker_terminated"]=True
    start("self.postMessage({kind:'done',camera:[0,0,1]});while(true){}")
    wait_for(page,"sandboxEvents.some(e=>e.kind==='error'&&e.message.includes('time limit'))",timeout=15000)
    assert not page.evaluate("sandboxEvents.some(e=>e.kind==='rendered')"),"Forged public worker acknowledgement accepted"
    report["forged_public_acknowledgement_ignored"]=True
    browser.close()
(OUT/"custom-sandbox-regression.json").write_text(json.dumps(report,indent=2))
