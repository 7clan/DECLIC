"""Shared zero-AI rest/causal inspection in the existing isolated browser worker.

The graphical path remains available for comparison; the data-only path does
not initialize WebGL and reports inspection-ready/inspected, not rendered.
"""
import time
from playwright.sync_api import sync_playwright,expect
from scripts.browser_wait import wait_for

def inspect_assembled_world(code,causal=False,inspection_only=True,trace=None,unified_behavior=None):
    trace={} if trace is None else trace
    start=time.monotonic()
    trace.update(inspection_only=inspection_only,causal=causal,phase="browser_setup")
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(headless=True,args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader"])
        try:
            page=browser.new_page(viewport={"width":1280,"height":900})
            trace["page_errors"]=[];trace["sandbox_http_statuses"]=[];trace["sandbox_console_errors"]=[]
            page.on("pageerror",lambda e:trace["page_errors"].append(str(e)[:1000]))
            page.on("response",lambda response:trace["sandbox_http_statuses"].append(response.status) if response.url.endswith("/studio3d-sandbox") else None)
            page.on("console",lambda message:trace["sandbox_console_errors"].append(message.text[:1000]) if message.type=="error" and len(trace["sandbox_console_errors"])<40 else None)
            preflight=page.request.get("http://127.0.0.1:8000/studio3d-sandbox")
            trace["sandbox_preflight_status"]=preflight.status
            if not preflight.ok:raise RuntimeError(f"Sandbox endpoint HTTP {preflight.status}; check DECLIC_ENABLE_CUSTOM_3D and viewer bundle")
            page.goto("http://127.0.0.1:8000")
            page.locator("#demo-login").click();expect(page.locator("#auth-overlay")).to_be_hidden()
            page.locator('[data-view="studio"]').click()
            trace["phase"]="initialization"
            init_start=time.monotonic()
            page.evaluate("""args=>{
             const host=document.getElementById('studio-3d');host.hidden=false;host.replaceChildren();document.getElementById('studio-svg').style.display='none';
             window.sandboxEvents=[];const f=document.createElement('iframe');f.setAttribute('sandbox','allow-scripts');f.style.cssText='width:100%;height:100%;border:0';f.src='/studio3d-sandbox';
             addEventListener('message',e=>{if(e.source!==f.contentWindow||e.origin!=='null'||e.data?.channel!=='declic-custom3d')return;window.sandboxEvents.push(e.data);if(e.data.kind==='loaded')f.contentWindow.postMessage({channel:'declic-custom3d',kind:'init',code:args.code,progress:0,lang:'ar',inspectionOnly:args.inspectionOnly,unifiedBehavior:args.unifiedBehavior},'*');});host.append(f);
            }""",{"code":code,"inspectionOnly":inspection_only,"unifiedBehavior":unified_behavior})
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
            return event["graph"]
        except Exception as error:
            trace.update(status="failure",error_type=type(error).__name__,error=str(error)[:500])
            if "page" in locals():
                try:trace["last_event_kinds"]=page.evaluate("() => (window.sandboxEvents || []).map(e=>e.kind)")
                except Exception:pass
            raise
        finally:
            trace["elapsed_ms"]=round((time.monotonic()-start)*1000,3)
            browser.close()
