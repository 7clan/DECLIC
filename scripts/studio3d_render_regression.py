"""Deterministic browser regression; fixtures are not AI generation evidence."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from studio3d_pixels import geometry_pixels
from app.scene3d import normalize

OUT=Path("studio3d-proof");OUT.mkdir(exist_ok=True)
# Distinct spatial arrangements: solid/rod, translucent shell and internal objects,
# and asymmetric mesh/curved path. No subject-specific renderer logic.
fixtures=[
 [{"kind":"box","size":[3,2,1],"color":"blue","label":"Solid"},
  {"kind":"segment","from":[-2,-1,0],"to":[2,2,0],"radius":.14,"color":"red","label":"Axis"}],
 [{"kind":"sphere","radius":2,"opacity":.28,"color":"cyan","label":"Outer shell"},
  {"kind":"sphere","radius":.7,"position":[.7,0,.2],"color":"orange","label":"Interior"},
  {"kind":"arrow","from":[-1,0,0],"to":[1,0,0],"radius":.1,"label":"Direction","color":"red"}],
 [{"kind":"mesh","vertices":[[0,0,0],[2,0,0],[1,2,0],[1,1,1]],"faces":[[0,1,2],[0,1,3],[1,2,3],[0,2,3]],"color":"purple","label":"Mesh"},
  {"kind":"tube","points":[[-1,0,0],[0,1,0],[2,1,1]],"radius":.15,"color":"green","label":"Path"}]
]
results=[]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader"])
    page=browser.new_page(viewport={"width":1440,"height":1000})
    page.goto("http://127.0.0.1:8000")
    page.locator("#demo-login").click()
    expect(page.locator("#auth-overlay")).to_be_hidden()
    page.locator('[data-view="studio"]').click()
    page.add_script_tag(url="/static/studio3d.bundle.js")
    for i,raw in enumerate(fixtures):
        steps,_,_=normalize(json.dumps({"steps":[{"title":"Renderer fixture","narration":"A spatial rendering check.","objects3d":raw}]}))
        page.evaluate("""objects=>{const host=document.getElementById('studio-3d');host.hidden=false;document.getElementById('studio-svg').style.display='none';Declic3D.show(host,objects,1)}""",steps[0]["objects3d"])
        host=page.locator("#studio-3d")
        assert host.locator("svg.studio3d-leaders").evaluate("e=>getComputedStyle(e).backgroundColor")=="rgba(0, 0, 0, 0)"
        info=geometry_pixels(page,.003)
        # Negative control reproduces the previous opaque overlay bug.
        leader=host.locator("svg.studio3d-leaders")
        leader.evaluate("e=>e.style.setProperty('background','#f4f7fb','important')")
        try:
            try:geometry_pixels(page,.003)
            except AssertionError as e:
                assert "Geometry is absent/obscured" in str(e),str(e)
            else:raise AssertionError("Pixel regression did not detect the intentionally obscured scene")
        finally:leader.evaluate("e=>e.style.removeProperty('background')")
        host.screenshot(path=str(OUT/f"renderer-fixture-{i}.png"))
        results.append({"fixture":i,**info,"negative_control_detected":True})
        (OUT/"render-regression.json").write_text(json.dumps(results,indent=2))
    browser.close()
