"""Replay exact archived AI code and numerical data with the current renderer.
No Gemini calls, no authored replacement geometry, no changes to solver values.
Perturbations only measure visual dependence, never represent alternative physics.
"""
import hashlib, json, sys, zipfile, subprocess
from pathlib import Path
from io import BytesIO
import numpy as np
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright
from scripts.browser_wait import wait_for

OUT=Path("ai-archived-field-replay");OUT.mkdir(exist_ok=True)
archive=Path(sys.argv[1])
with zipfile.ZipFile(archive) as z:
    matches=[n for n in z.namelist() if n.endswith("/full-response.json") or n=="full-response.json"]
    if len(matches)!=1:raise ValueError("Missing archived lesson")
    raw=z.read(matches[0]);answer=json.loads(raw)
assert answer["field_workspace"]["status"]=="computed"
code=answer["steps"][0]["code3d"]
fields=answer["sampled_fields3d"]
assert all(s["code3d"]==code for s in answer["steps"])
report={"archive_sha256":hashlib.sha256(archive.read_bytes()).hexdigest(),"response_sha256":hashlib.sha256(raw).hexdigest(),"code_sha256":hashlib.sha256(code.encode()).hexdigest(),"new_ai_calls":0,"scope":"Exact code replay after renderer repair, not fresh AI generation, full Studio narration or scientific certification","browser_errors":[]}
def save():(OUT/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False))
def difference(a,b):
    return float(np.mean(np.max(np.abs(np.asarray(a,dtype=np.int16)-np.asarray(b,dtype=np.int16)),axis=2)>=15))

def launch_scene(browser,rows,bounds=None):
    page=browser.new_page(viewport={"width":1000,"height":560},device_scale_factor=1)
    page.on("pageerror",lambda e:report["browser_errors"].append(str(e)))
    page.route("**/*",lambda r:r.continue_() if r.request.url.startswith("http://127.0.0.1:8000/") else r.abort())
    page.goto("http://127.0.0.1:8000/",wait_until="domcontentloaded")
    page.evaluate("""payload=>{
      document.body.replaceChildren();document.body.style.cssText='margin:0;padding:0;overflow:hidden';
      window.events=[];
      const f=document.createElement('iframe');f.id='proof';f.setAttribute('sandbox','allow-scripts');f.style.cssText='display:block;width:100vw;height:100vh;border:0';
      addEventListener('message',e=>{if(e.source!==f.contentWindow||e.origin!=='null'||e.data?.channel!=='declic-custom3d')return;
        events.push(e.data);if(e.data.kind==='loaded')f.contentWindow.postMessage({channel:'declic-custom3d',kind:'init',code:payload.code,sampledFields:payload.fields,comparisonBounds:payload.bounds??undefined,progress:0},'*');});
      f.src='/studio3d-sandbox';document.body.append(f);
    }""",{"code":code,"fields":rows,"bounds":bounds})
    wait_for(page,"()=>events.some(e=>e.kind==='rendered'||e.kind==='error')",timeout=25000)
    e=page.evaluate("()=>events.find(e=>e.kind==='rendered'||e.kind==='error')")
    if e["kind"]=="error":raise ValueError(e.get("message","Initialization failed"))
    return page

def capture(page,p,camera=[.45,.35,1]):
    offset=page.evaluate("events.length")
    page.evaluate("""q=>document.querySelector('#proof').contentWindow.postMessage({channel:'declic-custom3d',kind:'inspect',progress:q.p,showLabels:false,camera:q.camera},'*')""",{"p":p,"camera":camera})
    wait_for(page,"n=>events.slice(n).some(e=>e.kind==='error'||(e.kind==='rendered'&&e.graph))",arg=offset,timeout=15000)
    e=page.evaluate("n=>events.slice(n).find(e=>e.kind==='error'||(e.kind==='rendered'&&e.graph))",offset)
    if e["kind"]=="error":raise ValueError(e.get("message","Render failed"))
    if abs(e["progress"]-p)>1e-8 or e.get("showLabels") is not False:raise ValueError("Wrong phase/label state")
    page.wait_for_timeout(60)
    return Image.open(BytesIO(page.locator("#proof").screenshot())).convert("RGB"),e

def controls(browser,rows,tag,blank=False,bounds=None):
    p=launch_scene(browser,rows,bounds);images=[];geometry=[];distances=[]
    try:
        for i,phase in enumerate((.15,.45,.75)):
            im,e=capture(p,phase);im.save(OUT/f"{tag}-{i}.png");images.append(im)
            if bounds is not None and e["visual"]["physical_bounds"]!=bounds:raise ValueError("Comparison bounds changed")
            distances.append(e["visual"]["camera_distance"])
            if blank:
                c=p.frame_locator("#proof").locator("canvas");old=c.evaluate("e=>e.style.visibility")
                try:
                    c.evaluate("e=>e.style.visibility='hidden'")
                    hidden=Image.open(BytesIO(p.locator("#proof").screenshot())).convert("RGB")
                finally:c.evaluate("(e,v)=>e.style.visibility=v",old)
                geometry.append(difference(im,hidden))
        return images,geometry,distances
    finally:p.close()

with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,args=["--enable-unsafe-swiftshader","--use-angle=swiftshader"])
    try:
        page=launch_scene(browser,fields)
        initial=page.evaluate("()=>events.find(e=>e.kind==='rendered')")
        bounds=initial.get("visual",{}).get("physical_bounds")
        if not bounds:raise ValueError("No physical baseline bounds for controlled comparisons")
        t=np.asarray(fields[0]["times"],float)
        assert len(t)>=2 and np.allclose(np.diff(t),1/60,atol=1e-10,rtol=0)
        frames=OUT/"frames";frames.mkdir(exist_ok=True)
        receipts=[];diffs=[];prior=None;first=None
        for i,sec in enumerate(t):
            phase=float((sec-t[0])/(t[-1]-t[0]));im,e=capture(page,phase)
            im.save(frames/f"frame-{i:03d}.png")
            if first is None:first=im
            if prior is not None:diffs.append(difference(prior,im))
            prior=im;receipts.append({"frame":i,"time_s":float(sec),"coverage":e.get("visual",{}).get("sampled_field_coverage",{}),"temporal_coverage":e.get("visual",{}).get("sampled_field_temporal_coverage",{}),"field_reads":e.get("visual",{}).get("sampled_field_reads",{})})
            if i%20==0:(OUT/"receipts.json").write_text(json.dumps(receipts))
        (OUT/"receipts.json").write_text(json.dumps(receipts))
        seek,_=capture(page,0.);seek.save(OUT/"seek-zero.png")
        for i,phase in enumerate((0.,.5,1.)):
            im,_=capture(page,phase,[0,.22,1]);im.save(OUT/f"side-{i}.png")
        page.close()
        indices=np.unique(np.round(np.linspace(0,len(t)-1,6)).astype(int))
        sheet=Image.new("RGB",(1500,600),"white")
        for j,i in enumerate(indices):
            im=Image.open(frames/f"frame-{i:03d}.png");im.thumbnail((500,280))
            x=j%3*500;y=j//3*300
            sheet.paste(im,(x,y+20));ImageDraw.Draw(sheet).text((x+6,y+3),f"t = {t[i]:.2f} s",fill="black")
        sheet.save(OUT/"contact-sheet.png")
        subprocess.run(["ffmpeg","-y","-loglevel","error","-framerate","60","-i",str(frames/"frame-%03d.png"),"-c:v","libx264","-pix_fmt","yuv420p",str(OUT/"replay-60fps.mp4")],check=True)
        minima={f["id"]:{"bins":min(r["coverage"].get(f["id"],{}).get("spatial_bins",0) for r in receipts),"span":min(r["coverage"].get(f["id"],{}).get("normalized_span",0) for r in receipts)} for f in fields}
        temporal={f["id"]:max(r["temporal_coverage"].get(f["id"],{}).get("max_phase_error",1.) for r in receipts) for f in fields}
        report["maximum_field_phase_error"]=temporal
        report.update(rendered_frames=len(t),physical_duration_s=float(t[-1]-t[0]),encoded_fps=60,changed_frames=sum(d>0 for d in diffs),p95_pixel_change=float(np.percentile(diffs,95)),backward_seek_difference=difference(first,seek),minimum_spatial_coverage=minima);save()
        base,geometry,camera_distances=controls(browser,fields,"original",True,bounds)
        repeat,_,repeat_distances=controls(browser,fields,"repeat",bounds=bounds)
        if repeat_distances!=camera_distances:raise ValueError("Repeat camera changed")
        noise=max(difference(a,b) for a,b in zip(base,repeat));sensitivity={}
        for f in fields:
            constant=0. if f["id"]=="velocity" else float(np.mean(f["values"]))
            modified=[{**r,"values":[constant]*len(r["values"])} if r["id"]==f["id"] else r for r in fields]
            images,_,distances=controls(browser,modified,"constant-"+f["id"],bounds=bounds)
            if distances!=camera_distances:raise ValueError("Counterfactual camera changed")
            values=[difference(a,b) for a,b in zip(base,images)]
            sensitivity[f["id"]]={"pixel_difference":values,"maximum":max(values)}
        # Sign-only counterfactuals preserve the magnitude distribution. This
        # distinguishes a sign-responsive representation from an abs-only one.
        # These are diagnostic renders, never alternate physical simulations.
        signed={}
        for f in fields:
            if not min(f["values"])<0<max(f["values"]):continue
            inverted=[{**r,"values":[-v for v in r["values"]]} if r["id"]==f["id"] else r for r in fields]
            images,_,distances=controls(browser,inverted,"inverted-sign-"+f["id"],bounds=bounds)
            if distances!=camera_distances:raise ValueError("Sign inversion camera changed")
            dif=[difference(a,b) for a,b in zip(base,images)]
            signed[f["id"]]={"pixel_difference":dif,"maximum":max(dif)}
        report.update(label_free_geometry_fraction=geometry,repeat_noise=noise,field_sensitivity=sensitivity,signed_field_inversion_sensitivity=signed,controlled_comparison_bounds=bounds,controlled_camera_distances=camera_distances)
        passed=all(v["bins"]>=8 and v["span"]>=.75 for v in minima.values()) and all(v<=1e-9 for v in temporal.values()) and min(geometry)>=.001 and noise<=.001 and all(v["maximum"]>=max(.001,5*noise) for v in sensitivity.values()) and report["changed_frames"]>=5 and report["backward_seek_difference"]<=.01 and not report["browser_errors"]
        report["status"]="technical_pass_visual_review_required" if passed else "rejected"
    except Exception as e:report.update(status="failed",error=type(e).__name__+": "+str(e)[:500])
    finally:browser.close();save()
print(json.dumps(report),flush=True)
if report["status"]!="technical_pass_visual_review_required":raise SystemExit(1)
