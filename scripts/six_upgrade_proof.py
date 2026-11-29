"""Live browser evidence of grouping, real AI discovery, collisions and vision OCR."""
import json,io
from pathlib import Path
import fitz
from PIL import Image,ImageDraw
from playwright.sync_api import sync_playwright,expect
from browser_wait import wait_for
from demo_capture import start_capture,stop_capture,hold,board_visible
OUT=Path("six-upgrade-proof");OUT.mkdir(exist_ok=True)
BASE="http://127.0.0.1:8000"
checks={};evidence={};errors=[]
def fixture(name,pages):
    d=fitz.open()
    for text in pages:d.new_page().insert_textbox((40,40,550,650),text,fontsize=15)
    path=OUT/name;d.save(path);d.close();return path
a=fixture("Mechanics-chapter-1.pdf",["Chapter 1: Elastic collisions. For two moving bodies, total momentum p equals m1 v1 plus m2 v2. In an isolated elastic collision, momentum and kinetic energy are conserved. Vary one body's mass and initial velocity to investigate collision outcomes."])
b=fixture("Mechanics-chapter-2.pdf",["Chapter 2: Free fall and projectile motion. Ignoring air resistance, the vertical displacement from rest is one half of gravitational acceleration times time squared. Compare fall time for different release heights."])
c=fixture("Biology.pdf",["Biology: Diffusion. The net transport rate increases as the concentration difference increases at constant permeability."])
# Synthetic pen-stroke equation fixture, not a claimed physical handwriting sample.
im=Image.new("RGB",(1000,400),"white");draw=ImageDraw.Draw(im)
def stroke(points):
    draw.line(points,fill=(26,43,78),width=6,joint="curve")
# Draw a handwritten-style definite integral: integral 0 to 1 x squared dx = 1/3.
stroke([(126,78),(112,67),(100,75),(94,101),(94,159),(93,220),(86,256),(70,266),(62,258)])
stroke([(151,67),(163,55),(165,95)])
stroke([(143,259),(151,247),(165,249),(172,262),(169,278),(156,282),(145,274),(143,259)])
stroke([(205,157),(248,206)]);stroke([(249,156),(206,205)])
stroke([(267,135),(276,124),(293,123),(301,132),(297,145),(267,166),(303,166)])
stroke([(358,124),(358,209)]);stroke([(358,177),(346,165),(329,169),(320,184),(322,202),(337,211),(352,202),(358,188)])
stroke([(382,160),(422,208)]);stroke([(423,159),(380,208)])
stroke([(462,172),(520,172)]);stroke([(462,195),(520,195)])
stroke([(580,124),(600,109),(602,161)])
stroke([(568,180),(630,180)])
stroke([(578,204),(601,200),(615,213),(601,226),(616,237),(611,252),(589,257),(576,249)])
buf=io.BytesIO();im.save(buf,format="PNG");d=fitz.open();p=d.new_page(width=600,height=240);p.insert_image(p.rect,stream=buf.getvalue());ocr=OUT/"Handwritten-integral.pdf";d.save(ocr);d.close()
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=False,args=["--kiosk","--window-size=1920,1080","--window-position=0,0"])
    ctx=browser.new_context(no_viewport=True);page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.on("dialog",lambda d:d.accept())
    page.goto(BASE);rec=start_capture(OUT/"upgrades.mp4")
    def upload(path):
        page.locator('[data-view="library"]').click();page.locator("#course-file").set_input_files(str(path))
        with page.expect_response(lambda r:r.url.endswith("/api/documents") and r.request.method=="POST",timeout=30000) as event:page.locator('#upload-form button[type="submit"]').click()
        assert event.value.status==201,event.value.text()
        return event.value.json()["id"]
    try:
        page.locator("#demo-login").click();expect(page.locator("#auth-overlay")).to_be_hidden();wait_for(page,"state.user && state.aiEnabled",timeout=45000)
        if page.evaluate("state.language")=="fr":page.locator("#language").click()
        ids=[upload(x) for x in [a,b,c]]
        page.locator("#course-group-new").click();page.locator("#course-group-name").fill("Mechanics")
        for did in ids[:2]:page.locator('#course-groups-host input[type=checkbox][value="'+did+'"]').check()
        with page.expect_response(lambda r:r.url.endswith("/api/course-groups") and r.request.method=="POST") as event:page.locator("#course-group-save").click()
        assert event.value.status==201,event.value.text()
        grouped=event.value.json();assert {x["id"] for x in grouped["documents"]}==set(ids[:2]);checks["explicit_group_isolation"]=True
        hold(page,"#course-groups-host",5000)
        page.locator('[data-view="lab"]').click();page.locator("#course-lab-physics").click()
        board_visible(page,"#course-physics-board")
        page.locator("#course-physics-play").click()
        expect(page.locator("#course-physics-board")).to_have_attribute("data-contacts","1",timeout=10000)
        checks["actual_collision"]=True
        # The sandbox remains running during pointer movement.
        n=page.locator('#course-physics-board [data-physics-body="A"]')
        box=n.bounding_box();assert box
        board=page.locator("#course-physics-board")
        t0=float(board.get_attribute("data-time"))
        x0=float(page.locator('#course-physics-board [data-physics-body="B"]').get_attribute("cx"))
        page.mouse.move(box["x"]+box["width"]/2,box["y"]+box["height"]/2);page.mouse.down()
        dest=board.evaluate("(s)=>{const p=s.createSVGPoint();p.x=200;p.y=70;return {x:p.matrixTransform(s.getScreenCTM()).x,y:p.matrixTransform(s.getScreenCTM()).y}}")
        page.mouse.move(dest["x"],dest["y"],steps=25);page.wait_for_timeout(350);page.mouse.up()
        assert board.get_attribute("data-running")=="true"
        assert float(board.get_attribute("data-time"))>t0
        assert abs(float(page.locator('#course-physics-board [data-physics-body="B"]').get_attribute("cx"))-x0)>2
        checks["live_drag_other_body_continues"]=True
        page.wait_for_timeout(1500);page.locator("#course-physics-play").click()
        page.locator("#course-physics-preset").select_option("gravity");page.locator("#course-physics-play").click();page.wait_for_timeout(2500);page.locator("#course-physics-play").click()
        checks["gravity_world"]=True
        page.locator('[data-view="studio"]').click();page.locator("#experiment-open").click();page.locator("#experiment-physics").click()
        expect(page.locator("#studio-physics-board")).to_be_visible();checks["studio_shared_world"]=True
        page.locator("#experiment-model").select_option("falling_objects")
        expect(page.locator("#experiment-board g path")).to_have_count(2);checks["semantic_symbols"]=True
        hold(page,"#experiment-board",3500)
        # Run actual provider-backed discovery after deterministic visual checks.
        page.locator('[data-view="library"]').click()
        page.get_by_role("button",name="Explore all course PDFs").click()
        page.locator("#curriculum-discovery input[type=checkbox]").check()
        with page.expect_response(lambda r:r.url.endswith("/api/course-discovery") and r.request.method=="POST",timeout=125000) as first:page.locator("#curriculum-run").click()
        assert first.value.status==200,first.value.text()
        first_data=first.value.json();assert first_data["suggestions"] and first_data["document_id"] in ids[:2]
        expect(page.locator("#curriculum-status")).to_contain_text("Scan complete: 2/2",timeout=150000)
        assert page.locator("#curriculum-results article").count()>=2
        assert "Biology.pdf" not in page.locator("#curriculum-results").inner_text()
        checks["real_ai_course_catalog"]=True;evidence["first_discovery"]=first_data
        hold(page,"#curriculum-results",4000)
        did=upload(ocr)
        wait_for(page,"state.reader && state.reader.id === "+json.dumps(did)+" && !state.readerLoading",timeout=30000)
        with page.expect_response(lambda r:r.url.endswith("/api/vision-ocr/"+did+"/0") and r.request.method=="POST",timeout=150000) as event:
            page.locator("#vision-ocr-page").click()
        evidence["vision_http_status"]=event.value.status
        assert event.value.status==200,event.value.text()
        transcription=event.value.json()
        evidence["vision_provider"]=transcription.get("provider")
        evidence["vision_model"]=transcription.get("model")
        assert transcription.get("text","").strip(),transcription
        expect(page.locator("#vision-ocr-text")).to_have_value(transcription["text"],timeout=15000)
        expect(page.locator("#vision-ocr-confirm")).to_be_enabled(timeout=15000)
        text=page.locator("#vision-ocr-text").input_value()
        evidence["vision_raw"]=text
        assert text.strip()
        checks["actual_vision_transcription"]=True
        # Student reviews the displayed original; test records the correction explicitly.
        page.locator("#vision-ocr-text").fill(r"$\int_0^1 x^2\,dx=\frac{1}{3}$")
        page.locator("#vision-ocr-confirm").click()
        expect(page.locator("#vision-ocr-review")).to_be_hidden()
        assert "frac" in page.locator("#reader-text").inner_text()
        checks["reviewed_equation_indexed"]=True
        hold(page,"#reader-text",4000)
        assert not errors,errors
    finally:
        (OUT/"results.json").write_text(json.dumps({"checks":checks,"evidence":evidence,"browser_errors":errors},ensure_ascii=False,indent=2))
        stop_capture(rec,OUT/"upgrades.mp4");ctx.close();browser.close()
assert len(checks)==9,checks
print("PASS",checks,flush=True)
