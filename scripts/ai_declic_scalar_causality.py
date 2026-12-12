"""Actual browser replay, 81 phases and fixed-camera scalar counterfactuals."""
import json,sys,hashlib,subprocess
from pathlib import Path
from io import BytesIO
import numpy as np
from PIL import Image,ImageDraw
from playwright.sync_api import sync_playwright
from scripts.browser_wait import wait_for
from app.scientific_library import track_binding

root=Path("scalar-revision")
answer=json.loads((root/"revised-response.json").read_text())
w=answer["scientific_library"]["workspace"]
body=(root/"revised-body.js").read_text()
code=answer["steps"][0]["code3d"]
assert track_binding(body,w)[0]==code
OUT=root/"causality";OUT.mkdir(exist_ok=True)
report={"scope":"Fixed-camera visual dependence, not scientific certification. Constant track probes are nonphysical diagnostics.","browser_errors":[],"tracks_sha256":hashlib.sha256(json.dumps(w["tracks"],sort_keys=True).encode()).hexdigest()}
def save():(OUT/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False))
def diff(a,b):
    return float(np.mean(np.max(np.abs(np.asarray(a,dtype=np.int16)-np.asarray(b,dtype=np.int16)),axis=2)>=15))
def launch(browser,program,bounds=None):
    page=browser.new_page(viewport={"width":1000,"height":560},device_scale_factor=1)
    page.on("pageerror",lambda e:report["browser_errors"].append(str(e)))
    page.goto("http://127.0.0.1:8000/",wait_until="domcontentloaded")
    page.evaluate("""payload=>{
      document.body.replaceChildren();document.body.style.cssText='margin:0;padding:0;overflow:hidden';
      window.events=[];
      const f=document.createElement('iframe');f.id='proof';f.setAttribute('sandbox','allow-scripts');f.style.cssText='display:block;width:100vw;height:100vh;border:0';
      addEventListener('message',e=>{if(e.source!==f.contentWindow||e.origin!=='null'||e.data?.channel!=='declic-custom3d')return;
        events.push(e.data);if(e.data.kind==='loaded')f.contentWindow.postMessage({channel:'declic-custom3d',kind:'init',code:payload.code,scientificTrackMode:true,comparisonBounds:payload.bounds??undefined,progress:0},'*');});
      f.src='/studio3d-sandbox';document.body.append(f);
    }""",{"code":program,"bounds":bounds})
    wait_for(page,"()=>events.some(e=>e.kind==='rendered'||e.kind==='error')",timeout=25000)
    e=page.evaluate("()=>events.find(e=>e.kind==='rendered'||e.kind==='error')")
    if e["kind"]=="error":raise ValueError(e.get("message","Initialization failed"))
    return page,e["visual"]["physical_bounds"]
def capture(page,p):
    offset=page.evaluate("events.length")
    page.evaluate("""p=>document.querySelector('#proof').contentWindow.postMessage({channel:'declic-custom3d',kind:'inspect',progress:p,showLabels:false,camera:[.45,.35,1]},'*')""",p)
    wait_for(page,"n=>events.slice(n).some(e=>e.kind==='error'||(e.kind==='rendered'&&e.graph))",arg=offset,timeout=15000)
    e=page.evaluate("n=>events.slice(n).find(e=>e.kind==='error'||(e.kind==='rendered'&&e.graph))",offset)
    if e["kind"]=="error":raise ValueError(e.get("message","Render failed"))
    assert abs(e["progress"]-p)<1e-8 and e["showLabels"] is False
    page.wait_for_timeout(60)
    return Image.open(BytesIO(page.locator("#proof").screenshot())).convert("RGB"),e
def probe(browser,program,bounds,tag):
    page,actual=launch(browser,program,bounds);images=[];distances=[]
    try:
        assert actual==bounds
        for i,p in enumerate((.15,.35,.65,.85)):
            im,e=capture(page,p);assert e["visual"]["physical_bounds"]==bounds
            im.save(OUT/f"{tag}-{i}.png");images.append(im);distances.append(e["visual"]["camera_distance"])
        return images,distances
    finally:page.close()
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,args=["--enable-unsafe-swiftshader","--use-angle=swiftshader"])
    try:
        page,bounds=launch(browser,code)
        assert bounds
        frames=OUT/"frames";frames.mkdir(exist_ok=True)
        rows=[];prior=None;first=None;changed=0
        for i in range(81):
            im,e=capture(page,i/80)
            im.save(frames/f"frame-{i:03d}.png")
            if first is None:first=im
            if prior is not None and diff(prior,im)>0:changed+=1
            prior=im;rows.append({"progress":i/80,"graph":e["graph"],"visual":e["visual"]})
        seek,_=capture(page,0.);page.close()
        (OUT/"phase-receipts.json").write_text(json.dumps(rows))
        sheet=Image.new("RGB",(1500,900),"white")
        for j,i in enumerate(range(0,81,10)):
            im=Image.open(frames/f"frame-{i:03d}.png");im.thumbnail((500,280))
            x=j%3*500;y=j//3*300;sheet.paste(im,(x,y+20));ImageDraw.Draw(sheet).text((x+5,y+3),f"Phase {i}",fill="black")
        sheet.save(OUT/"contact-sheet.png")
        subprocess.run(["ffmpeg","-y","-loglevel","error","-framerate","20","-i",str(frames/"frame-%03d.png"),"-c:v","libx264","-pix_fmt","yuv420p",str(OUT/"normalized-replay.mp4")],check=True)
        report.update(rendered_phases=81,changed_frames=changed,backward_seek_difference=diff(first,seek),comparison_bounds=bounds)
        save()
        original,dist=probe(browser,code,bounds,"original")
        repeat,d=probe(browser,code,bounds,"repeat")
        assert d==dist
        noise=max(diff(a,b) for a,b in zip(original,repeat));effects={}
        required=answer["scientific_library"]["referenced_varying_track_ids"]
        for k in required:
            values=w["tracks"][k]
            modified={**w,"tracks":{**w["tracks"],k:[float(np.mean(values))]*len(values)}}
            counter=track_binding(body,modified)[0]
            images,d=probe(browser,counter,bounds,"constant-"+k)
            assert d==dist
            effects[k]=[diff(a,b) for a,b in zip(original,images)]
        report.update(repeat_noise=noise,track_pixel_differences=effects,camera_distances=dist)
        passed=bool(effects) and all(max(v)>=max(.001,5*noise) for v in effects.values()) and noise<=.001 and changed>=5 and report["backward_seek_difference"]<=.001 and not report["browser_errors"]
        report["status"]="technical_pass_visual_review_required" if passed else "rejected"
    except Exception as e:
        report.update(status="failed",error=type(e).__name__+": "+str(e)[:500])
    finally:browser.close();save()
print(json.dumps(report),flush=True)
if report["status"]!="technical_pass_visual_review_required":raise SystemExit(1)
