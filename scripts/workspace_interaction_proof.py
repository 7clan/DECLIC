"""Real-browser workspace interaction proof using an immutable archived model."""
import hashlib,json,math,os,sys
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
root=Path(os.environ["DECLIC_REFERENCE_LIBRARY_DIR"]);row=json.loads((root/"catalogue.json").read_text())[0]
track=root/row["id"]/"track.json";digest=hashlib.sha256(track.read_bytes()).hexdigest()
def distance(a,b):return math.dist(a,b)
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader"])
    page=browser.new_page(viewport={"width":1440,"height":1000},device_scale_factor=1)
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    page.route("**/*",lambda route:route.continue_() if route.request.url.startswith("http://127.0.0.1:8000/") else route.abort())
    page.goto("http://127.0.0.1:8000");page.locator("#demo-login").click();expect(page.locator("#auth-overlay")).to_be_hidden(timeout=30000)
    page.locator('[data-view="studio"]').click();expect(page.locator("#studio-reference-controls")).to_be_visible(timeout=20000)
    page.locator("#studio-reference-model").select_option(row["id"]);page.locator("#studio-reference-open").click()
    host=page.locator("#studio-3d");expect(host).to_have_attribute("data-ready","true",timeout=90000)
    def snap():return page.evaluate("window.Declic3D.referenceSnapshot()")
    def set_range(id,value):page.locator(id).evaluate("(el,v)=>{el.value=String(v);el.dispatchEvent(new Event('input',{bubbles:true}));}",value)
    def width():return host.bounding_box()["width"]
    def height():return host.bounding_box()["height"]
    expect(page.locator("#studio-camera-tools")).to_be_visible()
    baseline=snap();w0=width();h0=height();page.screenshot(path=str(out/"01-default.png"))
    set_range("#studio-board-width",45);wsmall=width()
    set_range("#studio-board-width",72);wlarge=width()
    assert wlarge>wsmall+15,(wsmall,wlarge)
    set_range("#studio-view-height",660);expect(page.locator("#studio-view-height-value")).to_have_text("660 px")
    page.wait_for_function("document.querySelector('#studio-3d').clientHeight>=650")
    h1=height();assert h1>h0+200,(h0,h1)
    page.locator("#studio-expand-view").click();expect(page.locator(".studio-chat")).to_be_hidden();wexpanded=width();assert wexpanded>wlarge
    page.screenshot(path=str(out/"02-expanded.png"))
    page.locator("#studio-camera-tools [data-studio-camera='fit']").click();a=snap()
    page.locator("#studio-camera-tools [data-studio-camera='in']").click();b=snap();assert b["cameraDistance"]<a["cameraDistance"]
    page.locator("#studio-camera-tools [data-studio-camera='out']").click();c=snap();assert c["cameraDistance"]>b["cameraDistance"]
    page.locator("#studio-camera-tools [data-studio-camera='left']").click();d=snap();assert distance(c["camera"],d["camera"])>1e-9
    box=host.bounding_box();x=box["x"]+box["width"]*.52;y=box["y"]+box["height"]*.45
    host.scroll_into_view_if_needed();box=host.bounding_box();x=box["x"]+box["width"]*.52;y=box["y"]+box["height"]*.45
    page.mouse.move(x,y);page.mouse.wheel(0,-180);page.wait_for_timeout(150);ee=snap();assert ee["cameraDistance"]<d["cameraDistance"]
    page.mouse.move(x,y);page.mouse.down(button="right");page.mouse.move(x+30,y+20,steps=6);page.mouse.up(button="right");f=snap();assert distance(ee["cameraTarget"],f["cameraTarget"])>1e-9
    page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+40,y+25,steps=6);page.mouse.up();g=snap();assert distance(f["camera"],g["camera"])>1e-9
    set_range("#studio-reference-phase",40);expect(host).to_have_attribute("data-reference-phase","40");phase=snap()
    assert distance(g["camera"],phase["camera"])<1e-8,"Manual camera reset during phase seek"
    expected=json.loads(track.read_text())["phases"][40]["world_transforms"];assert set(expected)==set(phase["sourceTransforms"])
    maxerror=max(abs(a-b) for k,m in expected.items() for ar,br in zip(m,phase["sourceTransforms"][k]) for a,b in zip(ar,br));assert maxerror<1e-7
    page.screenshot(path=str(out/"03-interacted-phase40.png"))
    page.locator("#studio-camera-tools [data-studio-camera='fit']").click();assert snap()["phase"]==40
    page.locator("#studio-expand-view").click();expect(page.locator(".studio-chat")).to_be_visible();page.screenshot(path=str(out/"04-restored.png"))
    page.set_viewport_size({"width":390,"height":844});page.wait_for_timeout(300);page.screenshot(path=str(out/"05-mobile-layout.png"),full_page=True)
    assert not errors,errors
    browser.close()
assert hashlib.sha256(track.read_bytes()).hexdigest()==digest
report={"original_track_sha256":digest,"phase40_transform_error":maxerror,"width_small":wsmall,"width_large":wlarge,"expanded_width":wexpanded,"height_original":h0,"height_resized":h1,"zoom_buttons":True,"rotation_buttons":True,"wheel_zoom":True,"mouse_pan":True,"mouse_orbit":True,"manual_camera_preserved_on_seek":True,"fit_preserves_phase":True,"browser_errors":errors,"scope":"Archived AI-authored model; interaction only. Mobile layout screenshot, not physical touch-device verification."}
(out/"workspace-report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report))
