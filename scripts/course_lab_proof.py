"""Real two-course browser acceptance, synthetic source PDFs and real model responses."""
import json
from pathlib import Path
import fitz
from playwright.sync_api import sync_playwright,expect
from browser_wait import wait_for
from demo_capture import start_capture,stop_capture,hold,board_visible
OUT=Path("course-lab-proof");OUT.mkdir(exist_ok=True)
BASE="http://127.0.0.1:8000"
checks={};evidence={};errors=[]
def fixture(name,pages):
    d=fitz.open()
    for text in pages:
        p=d.new_page();p.insert_textbox((40,40,550,600),text,fontsize=14)
    path=OUT/name;d.save(path);d.close();return path
bio=fixture("Biology.pdf",[
    "BIOLOGY: Diffusion. In a simplified model of molecular transport, the diffusion rate J is proportional to the concentration difference C1 minus C2. With constant permeability k, J = k times (C1 - C2). Vary the concentration difference to investigate net transport.",
    "BIOLOGY: Cell transport. For an idealized dilute solution, the number of particles N equals concentration C multiplied by volume V. Changing volume at fixed concentration changes total particles. Use a simple container illustration."
])
physics=fixture("Physics.pdf",[
    "PHYSICS: Pendulum. For a simple pendulum at a small angle, the period T equals 2 pi times the square root of length L divided by gravitational acceleration g. At constant g = 9.81 m/s2, investigate how period changes with length. Lengths from 0.2 to 2 metres are suitable.",
    "PHYSICS: Uniform motion. A body moving with constant speed v travels a distance s = v times t. Compare the distance at different speeds and elapsed times."
])
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=False,args=["--kiosk","--window-size=1920,1080","--window-position=0,0"])
    ctx=browser.new_context(no_viewport=True)
    page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("dialog",lambda d:d.accept())
    video=OUT/"course-lab.mp4";rec=start_capture(video)
    def upload(path):
        page.locator('[data-view="library"]').click()
        page.locator("#course-file").set_input_files(str(path))
        with page.expect_response(lambda r:r.url.endswith("/api/documents") and r.request.method=="POST",timeout=30000) as evt:
            page.locator('#upload-form button[type="submit"]').click()
        assert evt.value.status==201,evt.value.text()
        doc=evt.value.json()
        expect(page.locator("#reader-title")).to_have_text(doc["title"])
        hold(page,"#reader-title",5500)
        return doc["id"]
    def select(did):
        sel=page.locator("#course-lab-document")
        if sel.input_value()!=did:sel.select_option(did)
        expect(page.locator("#course-lab-page")).to_be_visible(timeout=15000)
        expect(sel).to_have_value(did)
    def generate(did,topic,pagenum):
        select(did)
        page.locator("#course-lab-page").select_option(str(pagenum))
        page.locator("#course-lab-topic").fill(topic)
        attempts=[]
        for _ in range(2):
            page.locator("#course-lab-consent").check()
            with page.expect_response(lambda r:r.url.endswith("/api/course-labs") and r.request.method=="POST",timeout=125000) as event:
                page.locator("#course-lab-generate").click()
            response=event.value
            attempts.append(response.status)
            if response.status==201:break
            expect(page.locator("#course-lab-generate")).to_be_enabled(timeout=15000)
        assert response.status==201,(attempts,response.text())
        data=response.json()
        assert data["provider"] and data["model"]
        assert data["document_id"]==did and all(s["document_id"]==did and s["page"]==pagenum for s in data["sources"])
        expect(page.locator("#course-lab-title")).to_have_text(data["plan"]["title"],timeout=20000)
        board_visible(page,"#course-lab-board");page.wait_for_timeout(8000)
        page.screenshot(path=str(OUT/(data["id"]+".png")))
        return data
    try:
        page.goto(BASE);page.locator("#demo-login").click()
        expect(page.locator("#auth-overlay")).to_be_hidden()
        wait_for(page,"state.user && state.aiEnabled && !state.labBusy",timeout=45000)
        if page.evaluate("state.language")=="fr":page.locator("#language").click()
        first=upload(bio);second=upload(physics)
        checks["two_unrelated_pdfs"]=True
        page.locator('[data-view="lab"]').click()
        select(first)
        a=generate(first,"Diffusion rate and concentration gradient",0)
        checks["biology_grounded"]=True
        page.locator("#course-lab-hypothesis").fill("Increasing the concentration gradient should increase the transport rate.")
        page.locator("#course-lab-observation").fill("Baseline trial.")
        page.locator("#course-lab-record").click()
        expect(page.locator("#course-lab-trials article")).to_have_count(1)
        before=page.locator("#course-lab-outputs").inner_text()
        changed=False
        for v in a["plan"]["variables"]:
            slider=page.locator("#lab-var-"+v["id"]);slider.focus()
            for key in ("End","Home"):
                slider.press(key);page.wait_for_timeout(1200)
                after=page.locator("#course-lab-outputs").inner_text()
                if after!=before and page.locator("#course-lab-record").is_enabled():changed=True;break
            if changed:break
        assert changed,"No useful slider changed the computed result"
        board_visible(page,"#course-lab-board");page.wait_for_timeout(8500)
        page.locator("#course-lab-observation").fill("Changed one variable; measured the new model output.")
        page.locator("#course-lab-record").click()
        expect(page.locator("#course-lab-trials article")).to_have_count(2)
        page.locator("#course-lab-conclusion").fill("The recorded trials show how changing the selected variable affects the model output.")
        page.locator("#course-lab-save").click()
        expect(page.locator("#course-lab-notebook-status")).to_contain_text("Notebook saved")
        hold(page,"#course-lab-trials",8500)
        checks["interactive_notebook"]=True
        token=page.evaluate("state.token")
        headers={"Authorization":"Bearer "+token}
        saved=page.request.get(BASE+"/api/course-labs/"+a["id"],headers=headers).json()
        assert len(saved["trials"])==2 and saved["hypothesis"] and saved["conclusion"]
        assert saved["trials"][0]["outputs"]!=saved["trials"][1]["outputs"]
        b=generate(first,"Particle amount at fixed concentration and varying volume",1)
        assert b["id"]!=a["id"]
        expect(page.locator("#course-lab-saved .course-lab-saved-row")).to_have_count(2)
        checks["multiple_labs_same_pdf"]=True
        select(second)
        expect(page.locator("#course-lab-saved .course-lab-saved-row")).to_have_count(0)
        c=generate(second,"Small-angle pendulum period as a function of length",0)
        assert all(s["document_id"]==second for s in c["sources"])
        expect(page.locator("#course-lab-saved .course-lab-saved-row")).to_have_count(1)
        checks["physics_grounded_isolated"]=True
        select(first)
        expect(page.locator("#course-lab-saved .course-lab-saved-row")).to_have_count(2)
        page.locator("#course-lab-saved").get_by_role("button",name=a["plan"]["title"],exact=True).click()
        expect(page.locator("#course-lab-hypothesis")).to_have_value(saved["hypothesis"])
        expect(page.locator("#course-lab-conclusion")).to_have_value(saved["conclusion"])
        expect(page.locator("#course-lab-trials article")).to_have_count(2)
        checks["saved_notebook_restored"]=True
        hold(page,"#course-lab-trials",8000)
        page.locator("#course-lab-workbench details summary").click()
        page.locator("#course-lab-workbench details button").first.click()
        expect(page.locator("#reader-title")).to_contain_text("Biology",timeout=15000)
        checks["source_navigation"]=True
        page.locator('[data-view="lab"]').click()
        page.locator("#course-lab-mechanics").click()
        expect(page.locator("#advanced-length")).to_be_visible()
        page.get_by_role("button",name="Calculate / Calculer").click()
        expect(page.get_by_text("Support 0 m:",exact=False)).to_be_visible()
        hold(page,"#advanced-length",6000)
        checks["mechanics_preserved"]=True
        evidence={"biology":a,"biology_second":b,"physics":c,"notebook":saved}
        assert not errors,errors
    finally:
        (OUT/"results.json").write_text(json.dumps({"checks":checks,"evidence":evidence,"browser_errors":errors},ensure_ascii=False,indent=2))
        stop_capture(rec,video);ctx.close();browser.close()
assert len(checks)==8,checks
print("PASS",checks,flush=True)
