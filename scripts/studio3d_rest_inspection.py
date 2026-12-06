"""Shared zero-AI rest/causal inspection in the existing isolated browser worker.

The graphical path remains available for comparison; the data-only path does
not initialize WebGL and reports inspection-ready/inspected, not rendered.
"""
import time
from playwright.sync_api import sync_playwright,expect
from scripts.browser_wait import wait_for

def inspect_assembled_world(code,causal=False,inspection_only=True,trace=None,capture=False):
    trace={} if trace is None else trace
    start=time.monotonic()
    trace.update(inspection_only=inspection_only,causal=causal,phase="browser_setup")
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(headless=True,args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader"])
        try:
            page=browser.new_page(viewport={"width":1280,"height":900})
            page.goto("http://127.0.0.1:8000")
            page.locator("#demo-login").click();expect(page.locator("#auth-overlay")).to_be_hidden()
            page.locator('[data-view="studio"]').click()
            trace["phase"]="initialization"
            init_start=time.monotonic()
            page.evaluate("""args=>{
             const host=document.getElementById('studio-3d');host.hidden=false;host.replaceChildren();document.getElementById('studio-svg').style.display='none';
             window.sandboxEvents=[];const f=document.createElement('iframe');f.setAttribute('sandbox','allow-scripts');f.style.cssText='width:100%;height:100%;border:0';f.src='/studio3d-sandbox';
             addEventListener('message',e=>{if(e.source!==f.contentWindow||e.origin!=='null'||e.data?.channel!=='declic-custom3d')return;window.sandboxEvents.push(e.data);if(e.data.kind==='loaded')f.contentWindow.postMessage({channel:'declic-custom3d',kind:'init',code:args.code,progress:0,lang:'ar',inspectionOnly:args.inspectionOnly},'*');});host.append(f);
            }""",{"code":code,"inspectionOnly":inspection_only})
            ready="inspection-ready" if inspection_only else "rendered"
            wait_for(page,"kind=>sandboxEvents.some(e=>e.kind===kind||e.kind==='error')",ready,timeout=15000)
            events=page.evaluate("sandboxEvents")
            trace["initialization_ms"]=round((time.monotonic()-init_start)*1000,3)
            trace["initial_event_kinds"]=[e["kind"] for e in events]
            if any(e["kind"]=="error" for e in events):raise RuntimeError(next(e["message"] for e in events if e["kind"]=="error"))
            previous=len(events)
            trace["phase"]="inspection"
            inspect_start=time.monotonic()
            page.evaluate("""causal=>document.querySelector('#studio-3d iframe').contentWindow.postMessage({channel:'declic-custom3d',kind:'inspect',camera:[.72,.42,1],progress:0,causal},'*')""",causal)
            complete="inspected" if inspection_only else "rendered"
            wait_for(page,"args=>sandboxEvents.slice(args.n).some(e=>e.kind==='error'||(e.kind===args.kind&&e.graph))",{"n":previous,"kind":complete},timeout=10000)
            event=page.evaluate("args=>sandboxEvents.slice(args.n).find(e=>e.kind==='error'||(e.kind===args.kind&&e.graph))",{"n":previous,"kind":complete})
            trace["inspection_ms"]=round((time.monotonic()-inspect_start)*1000,3)
            trace["inspection_event_kind"]=event["kind"]
            if event["kind"]=="error":raise RuntimeError(event["message"])
            trace.update(phase="completed",status="success")
            result=event["graph"]
            if capture:
                if inspection_only:raise ValueError("Visual review requires actual graphical render")
                import hashlib,base64,os
                from pathlib import Path
                host=page.locator("#studio-3d")
                host.scroll_into_view_if_needed()
                png=host.screenshot(animations="disabled")
                digest=hashlib.sha256(png).hexdigest()
                out=Path(os.getenv("DECLIC_PROOF_OUT","engine-pdf-3d-proof"))/"source-visual-review"
                out.mkdir(parents=True,exist_ok=True)
                (out/(digest+".png")).write_bytes(png)
                # Synthetic page ID 0 marks a rendered image, not source page.
                result["review_image"]={"page":0,"sha256":digest,"data":base64.b64encode(png).decode("ascii")}
            return result
        except Exception as error:
            trace.update(status="failure",error_type=type(error).__name__,error=str(error)[:500])
            raise
        finally:
            trace["elapsed_ms"]=round((time.monotonic()-start)*1000,3)
            browser.close()
