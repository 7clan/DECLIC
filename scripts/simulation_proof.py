"""Actual browser pointer interaction and time integration, not a generated video."""
import json,math
from pathlib import Path
import fitz
from playwright.sync_api import sync_playwright,expect
from browser_wait import wait_for
from demo_capture import start_capture,stop_capture,hold,board_visible
OUT=Path("simulation-proof");OUT.mkdir(exist_ok=True)
BASE="http://127.0.0.1:8000"
checks={};evidence={};errors=[]
doc=fitz.open()
doc.new_page().insert_textbox((40,40,550,620),"Falling objects under gravity. In a vacuum, the acceleration of both a pen and a feather is g, independent of mass. In air, resistance depends on shape and motion. Release both objects from rest and compare the time taken to reach the ground from different heights.",fontsize=15)
doc.new_page().insert_textbox((40,40,550,620),"Uniform motion: distance equals speed multiplied by elapsed time. Starting from a position x0, position equals x0 plus v times t. Adjust the initial position and velocity to compare the movement of an object along a straight track.",fontsize=15)
path=OUT/"Physics-falling-objects.pdf";doc.save(path);doc.close()
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=False,args=["--kiosk","--window-size=1920,1080","--window-position=0,0"])
    ctx=browser.new_context(no_viewport=True)
    page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("dialog",lambda d:d.accept())
    video=OUT/"interactive-simulation.mp4";rec=start_capture(video)
    def drag_object(board,variable,index,y):
        board_visible(page,board)
        box=page.locator(board).bounding_box()
        node=page.locator(board+' [data-sim-drag="'+str(index)+'"]')
        p=node.bounding_box()
        assert p and box
        dest=page.locator(board).evaluate("(svg,y)=>{const p=svg.createSVGPoint();p.x=420;p.y=y;const q=p.matrixTransform(svg.getScreenCTM());return {x:q.x,y:q.y}}",y)
        page.mouse.move(p["x"]+p["width"]/2,p["y"]+p["height"]/2)
        page.mouse.down()
        page.mouse.move(dest["x"],dest["y"],steps=20)
        page.mouse.up()
        val=float(page.locator(variable).input_value())
        assert val<.5,val
        page.wait_for_timeout(1700)
        return val
    try:
        page.goto(BASE);page.locator("#demo-login").click()
        expect(page.locator("#auth-overlay")).to_be_hidden()
        wait_for(page,"state.user && !state.labBusy",timeout=45000)
        if page.evaluate("state.language")=="fr":page.locator("#language").click()
        page.locator('[data-view="library"]').click()
        page.locator("#course-file").set_input_files(str(path))
        with page.expect_response(lambda r:r.url.endswith("/api/documents") and r.request.method=="POST",timeout=30000) as evt:
            page.locator('#upload-form button[type="submit"]').click()
        assert evt.value.status==201
        did=evt.value.json()["id"]
        expect(page.locator("#reader-title")).to_contain_text("Physics")
        page.locator('[data-view="lab"]').click()
        page.locator("#course-lab-document").select_option(did)
        expect(page.locator("#course-lab-page")).to_be_visible()
        page.locator("#course-lab-fall-template-0").evaluate("(b)=>b.closest('details').open=true")
        with page.expect_response(lambda r:r.url.endswith("/api/course-labs") and r.request.method=="POST",timeout=30000) as event:
            page.locator("#course-lab-fall-template-0").click()
        assert event.value.status==201,event.value.text()
        lab=event.value.json()
        assert lab["template"]=="falling_objects" and lab["provider"]=="local_formula"
        expect(page.locator("#course-lab-title")).to_contain_text("Pen and feather")
        board_visible(page,"#course-lab-board");page.wait_for_timeout(5000)
        checks["source_linked_model"]=True
        page.locator("#course-lab-hypothesis").fill("At equal heights the pen lands first with air resistance. Moving the feather close to the floor can reverse the order.")
        page.locator("#course-lab-sim-play").click()
        page.wait_for_timeout(650)
        page.locator("#course-lab-sim-play").click()
        t=float(page.locator("#lab-var-time").input_value())
        assert .2<t<2,t
        paused=page.locator("#course-lab-sim-clock").inner_text()
        page.wait_for_timeout(1000)
        assert page.locator("#course-lab-sim-clock").inner_text()==paused
        checks["play_pause"]=True
        page.locator("#course-lab-sim-play").click()
        expect(page.locator("#course-lab-sim-state")).to_have_attribute("data-phase","completed",timeout=15000)
        assert all(float(n.get_attribute("cy"))>=284.5 for n in page.locator("#course-lab-board circle").all())
        checks["equal_height_full_completion"]=True
        board_visible(page,"#course-lab-board");page.wait_for_timeout(3000)
        page.locator("#course-lab-observation").fill("Equal release heights, air resistance enabled.")
        page.locator("#course-lab-record").click()
        expect(page.locator("#course-lab-trials article")).to_have_count(1)
        page.locator("#course-lab-sim-restart").click()
        h=drag_object("#course-lab-board","#lab-var-feather_h",6,274)
        assert float(page.locator("#lab-var-pen_h").input_value())==4
        assert float(page.locator("#lab-var-time").input_value())==0
        checks["independent_drag_rewinds"]=True
        board_visible(page,"#course-lab-board")
        page.locator("#course-lab-sim-play").click()
        # Sample without touching playback; the slower object must continue.
        page.locator("#course-lab-sim-speed").select_option("0.25")
        page.wait_for_timeout(1700)
        circles=page.locator("#course-lab-board circle")
        ypen=float(circles.nth(0).get_attribute("cy"));yfeather=float(circles.nth(1).get_attribute("cy"))
        assert yfeather>=284.5 and ypen<280,(ypen,yfeather)
        checks["drag_changes_actual_motion"]=True
        expect(page.locator("#course-lab-sim-state")).to_have_attribute("data-phase","completed",timeout=15000)
        assert all(float(n.get_attribute("cy"))>=284.5 for n in circles.all())
        checks["repositioned_full_completion"]=True
        page.wait_for_timeout(4500)
        page.locator("#course-lab-observation").fill("Both objects fell together; the feather reached the ground first and the pen continued until it landed.")
        page.locator("#course-lab-record").click()
        expect(page.locator("#course-lab-trials article")).to_have_count(2)
        page.locator("#course-lab-conclusion").fill("Changing the release height can reverse the impact order. The result is conditional on the model's linear drag coefficients.")
        page.locator("#course-lab-save").click()
        expect(page.locator("#course-lab-notebook-status")).to_contain_text("Notebook saved")
        token=page.evaluate("state.token");headers={"Authorization":"Bearer "+token}
        saved=page.request.get(BASE+"/api/course-labs/"+lab["id"],headers=headers).json()
        first,second=saved["trials"]
        assert first["outputs"][2]["value"]<first["outputs"][3]["value"]
        assert second["outputs"][3]["value"]<second["outputs"][2]["value"]
        checks["server_calculated_impact_order"]=True
        hold(page,"#course-lab-trials",6500)
        evidence["trials"]=saved["trials"]
        # Test the same engine in Studio Live without relying on model availability.
        page.locator('[data-view="studio"]').click()
        page.locator("#experiment-open").click()
        page.locator("#experiment-model").select_option("falling_objects")
        expect(page.locator("#experiment-title")).to_contain_text("Pen and feather")
        drag_object("#experiment-board","#experiment-var-feather_h",6,274)
        page.locator("#experiment-sim-speed").select_option("0.25")
        page.locator("#experiment-sim-play").click()
        expect(page.locator("#experiment-sim-state")).to_have_attribute("data-phase","completed",timeout=15000)
        assert all(float(n.get_attribute("cy"))>=284.5 for n in page.locator("#experiment-board circle").all())
        checks["studio_shared_interaction"]=True
        board_visible(page,"#experiment-board");page.wait_for_timeout(5500)
        page.locator("#experiment-sim-restart").click()
        assert float(page.locator("#experiment-var-feather_h").input_value())<.5
        checks["restart_keeps_edited_positions"]=True
        # A different motion model: both racers start at zero, the faster
        # one stops at the finish while the other continues, then both finish.
        page.locator("#experiment-model").select_option("race")
        assert float(page.locator("#experiment-var-time").input_value())==0
        page.locator("#experiment-sim-speed").select_option("2")
        board_visible(page,"#experiment-board")
        page.locator("#experiment-sim-play").click()
        expect(page.locator("#experiment-sim-state")).to_have_attribute("data-phase","completed",timeout=20000)
        assert all(float(n.get_attribute("cx"))>=534.9 for n in page.locator("#experiment-board circle").all())
        checks["race_full_completion"]=True
        hold(page,"#experiment-board",4000)
        page.locator("#experiment-model").select_option("ohm")
        expect(page.locator("#experiment-sim-play")).to_be_hidden()
        before=page.locator("#experiment-outputs").inner_text()
        page.locator("#experiment-var-voltage").press("End")
        assert page.locator("#experiment-outputs").inner_text()!=before
        checks["static_model_unchanged"]=True
        # Real AI instructor, not simulated response.
        page.locator('[data-view="lab"]').click()
        expect(page.locator("#course-lab-title")).to_contain_text("Pen and feather")
        page.locator("#course-lab-workbench section input[type=checkbox]").check()
        with page.expect_response(lambda r:r.url.endswith("/feedback") and r.request.method=="POST",timeout=120000) as event:
            page.locator("#course-lab-review").click()
        response=event.value
        assert response.status==200,response.text()
        report=response.json()
        assert report["provider"] and report["explanation"] and report["next_experiment"]
        expect(page.locator("#course-lab-feedback")).to_contain_text("Next challenge")
        checks["live_ai_instructor"]=True
        evidence["feedback"]=report
        hold(page,"#course-lab-feedback",8000)
        assert not errors,errors
    finally:
        (OUT/"results.json").write_text(json.dumps({"checks":checks,"evidence":evidence,"browser_errors":errors},ensure_ascii=False,indent=2))
        stop_capture(rec,video);ctx.close();browser.close()
assert len(checks)==12,checks
print("PASS",checks,flush=True)
