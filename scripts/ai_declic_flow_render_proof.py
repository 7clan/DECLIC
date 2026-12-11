"""Render exact archived AI-selected solver states in DÉCLIC's existing sandbox.
No live AI or generated code execution in the server; the deterministic renderer
is specific to the selected numerical representation, not a lesson fallback.
"""
import hashlib, io, json, subprocess, sys, time, zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageChops,ImageDraw,ImageFont
from playwright.sync_api import sync_playwright
import imageio_ffmpeg
from scripts.browser_wait import wait_for

OUT=Path("ai-field-render-proof");OUT.mkdir(exist_ok=True)
archive=Path(sys.argv[1]);digest=hashlib.sha256(archive.read_bytes()).hexdigest()
summary={}
def dump(path,data):path.write_text(json.dumps(data,indent=2,allow_nan=False))
def caption(raw,path,case,t,metrics):
    frame=Image.open(raw).convert("RGB")
    im=Image.new("RGB",(frame.width,frame.height+112),"#ffffff")
    im.paste(frame,(0,52));d=ImageDraw.Draw(im)
    try:
        title=ImageFont.truetype("DejaVuSans-Bold.ttf",23)
        text=ImageFont.truetype("DejaVuSans.ttf",15)
    except OSError:title=text=ImageFont.load_default()
    name="Traveling wall: computed transport" if case=="traveling-wall" else "Stationary tube: pressure-driven transport"
    d.text((18,12),name,fill="#183147",font=title)
    d.text((frame.width-160,18),f"t = {t:.3f} s",fill="#183147",font=text)
    y=frame.height+57
    d.rectangle((18,y+1,35,y+14),fill="#116c72");d.text((42,y-1),"Rightward flow",fill="#183147",font=text)
    d.rectangle((202,y+1,219,y+14),fill="#c45128");d.text((226,y-1),"Leftward flow",fill="#183147",font=text)
    for i in range(90):
        q=i/89;d.line((402+i,y+1,402+i,y+14),fill=tuple(round(a+(b-a)*q) for a,b in zip((184,229,230),(10,67,138))))
    d.text((500,y-1),"Passive tracer, 0 to 1",fill="#183147",font=text)
    d.text((18,y+24),"Radius exaggerated 4x • cross-sectional average • arrow length relative to case maximum • prescribed wall",fill="#405264",font=text)
    im.save(path)

def get_event(page,offset,p):
    wait_for(page,"n=>pilotEvents.slice(n).some(e=>e.kind==='error'||(e.kind==='rendered'&&e.graph))",arg=offset,timeout=15000)
    event=page.evaluate("n=>pilotEvents.slice(n).find(e=>e.kind==='error'||(e.kind==='rendered'&&e.graph))",offset)
    if event["kind"]=="error":raise ValueError(event.get("message","sandbox error"))
    if abs(event["progress"]-p)>1e-8:raise ValueError("Rendered incorrect time")
    return event

def request(page,p,camera=None):
    offset=page.evaluate("pilotEvents.length")
    page.evaluate("""q=>document.querySelector('#proof').contentWindow.postMessage({channel:'declic-custom3d',kind:'inspect',progress:q.p,camera:q.camera},'*')""",{"p":p,"camera":camera or [0,.22,1]})
    return get_event(page,offset,p)

def verify_binding(event,x,arrays,i):
    """Verify rendered buffer coordinates/colors and signed arrow orientation
    against independent interpolation of the original solver data."""
    parts=event["graph"]["transforms"]
    section=next(p for p in parts if p["name"]=="Cross-sectional mean tracer")
    if not section["visible"] or not section.get("vertex_samples"):raise ValueError("Missing actual cross-section geometry")
    x0,x1=float(x[0]),float(x[-1]);length=x1-x0
    def linear(rgb):
        a=np.array(rgb,dtype=float)/255
        return np.where(a<=.04045,a/12.92,((a+.055)/1.055)**2.4)
    cold=linear([184,229,230]);hot=linear([10,67,138])
    radius_error=color_error=0.
    for v in section["vertex_samples"]:
        X,Y,Z=v["world"];coord=x0+(X+3)*length/6
        expected_radius=float(np.interp(coord,x,arrays["radius"][i]))*24/length
        expected_color=cold+(hot-cold)*float(np.clip(np.interp(coord,x,arrays["tracer"][i]),0,1))
        radius_error=max(radius_error,abs(abs(Y)-expected_radius),abs(Z))
        color_error=max(color_error,float(np.max(np.abs(np.array(v["color"])-expected_color))))
    if radius_error>2e-5 or color_error>2e-5:raise ValueError("Actual mesh differs from numerical field")
    arrows=[p for p in parts if p["name"]=="Computed axial velocity arrowhead"]
    if len(arrows)!=11:raise ValueError("Missing actual arrowhead geometry")
    checked=0
    for a in arrows:
        matrix=a["parent_matrix_world"];X=matrix[12];coord=x0+(X+3)*length/6
        v=float(np.interp(coord,x,arrays["velocity"][i]))
        if not a["visible"]:continue
        if abs(v)<1e-12 or matrix[4]*v<=0:raise ValueError("Rendered arrow direction contradicts signed velocity")
        checked+=1
    return {"radius_display_error":radius_error,"linear_rgb_error":color_error,"visible_arrow_directions_checked":checked}

def playback_probe(page,seconds=6):
    """Measure actual acknowledged updates under a browser animation clock.
    No screenshots, inspection messages or artificial delays during playback."""
    request(page,0)
    return page.evaluate("""seconds=>new Promise(resolve=>{
      const start=performance.now(),offset=pilotEvents.length;
      let sent=0,last=-Infinity;
      const step=now=>{
        const elapsed=now-start;
        if(elapsed>=seconds*1000){
          const a=pilotEvents.slice(offset).filter(e=>e.kind==='rendered'&&e.received_ms<=now);
          const unique=a.filter((e,i)=>i===0||e.progress!==a[i-1].progress);
          const gaps=unique.slice(1).map((e,i)=>e.received_ms-unique[i].received_ms).sort((a,b)=>a-b);
          resolve({wall_seconds:elapsed/1000,requested_updates:sent,acknowledged_updates:unique.length,
           acknowledged_fps:unique.length/(elapsed/1000),p95_ack_gap_ms:gaps.length?gaps[Math.floor(.95*(gaps.length-1))]:null,
           maximum_progress:unique.length?Math.max(...unique.map(e=>e.progress)):0,
           errors:pilotEvents.slice(offset).filter(e=>e.kind==='error').map(e=>e.message)});
          return;
        }
        if(now-last>=15){last=now;sent++;document.querySelector('#proof').contentWindow.postMessage({channel:'declic-custom3d',kind:'progress',progress:Math.max(0,elapsed/(seconds*1000))},'*');}
        requestAnimationFrame(step);
      };requestAnimationFrame(step);
    })""",seconds)

with zipfile.ZipFile(archive) as z,sync_playwright() as pw:
    source=json.loads(z.read("summary.json"))
    if source["unsupported-anatomy"]["status"]!="correct_abstention":raise ValueError("Original solver-selection control not passed")
    browser=pw.chromium.launch(headless=True,args=["--enable-unsafe-swiftshader","--use-angle=swiftshader"])
    for case in ("traveling-wall","opposed-pressure"):
        folder=OUT/case;folder.mkdir(exist_ok=True)
        row={"case":case,"source_archive_sha256":digest,"scope":"Actual DÉCLIC worker rendering; reduced-order field, radial magnification 4x; offline 60 FPS encoding is not a real-time performance benchmark"}
        errors=[];page=None
        try:
            report=source[case]
            if report["status"]!="computed":raise ValueError("Source was not a successful numerical run")
            raw=z.read(case+"/states.npz");row["states_sha256"]=hashlib.sha256(raw).hexdigest()
            with np.load(io.BytesIO(raw),allow_pickle=False) as npz:
                x=npz["x"];t=npz["t"];fields=[];arrays={}
                for name in ("radius","tracer","velocity"):
                    a=npz[name];arrays[name]=a
                    if a.shape!=(len(t),len(x)) or not np.isfinite(a).all():raise ValueError("Invalid archived field shape")
                    fields.append({"id":name,"times":t.tolist(),"coordinates":x.tolist(),"values":a.ravel().tolist()})
            if not np.allclose(np.diff(t),1/60,rtol=0,atol=1e-10):raise ValueError("Archive not sampled at 60 FPS")
            config={"maxVelocity":float(np.abs(arrays["velocity"]).max()),"maxRadius":float(arrays["radius"].max())}
            code="const FLOW_RENDER_CONFIG="+json.dumps(config)+";\n"+Path("scripts/ai_declic_flow_scene.js").read_text()
            (folder/"scene.js").write_text(code);dump(folder/"source-report.json",report)
            page=browser.new_page(viewport={"width":1000,"height":560},device_scale_factor=1)
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.route("**/*",lambda route:route.continue_() if route.request.url.startswith("http://127.0.0.1:8000/") else route.abort())
            page.goto("http://127.0.0.1:8000/",wait_until="domcontentloaded")
            page.evaluate("""payload=>{
              document.body.replaceChildren();document.body.style.cssText='margin:0;padding:0;overflow:hidden';
              window.pilotEvents=[];
              const f=document.createElement('iframe');f.id='proof';f.setAttribute('sandbox','allow-scripts');f.style.cssText='display:block;width:100vw;height:100vh;border:0';
              addEventListener('message',e=>{if(e.source!==f.contentWindow||e.origin!=='null'||e.data?.channel!=='declic-custom3d')return;
               window.pilotEvents.push({...e.data,received_ms:performance.now()});if(e.data.kind==='loaded')f.contentWindow.postMessage({channel:'declic-custom3d',kind:'init',code:payload.code,sampledFields:payload.fields,progress:0},'*');});
              f.src='/studio3d-sandbox';document.body.append(f);
            }""",{"code":code,"fields":fields})
            wait_for(page,"()=>pilotEvents.some(e=>e.kind==='rendered'||e.kind==='error')",timeout=25000)
            initial=page.evaluate("()=>pilotEvents.find(e=>e.kind==='rendered'||e.kind==='error')")
            if initial["kind"]=="error":raise ValueError(initial.get("message","Initialization error"))
            frames=folder/"frames";frames.mkdir(exist_ok=True);records=[];previous=None;changed=0;start=time.monotonic()
            read_previous={};binding_checks=[]
            for i,sec in enumerate(t):
                p=float((sec-t[0])/(t[-1]-t[0]))
                e=request(page,p)
                reads=e.get("visual",{}).get("sampled_field_reads",{})
                if any(reads.get(k,0)<=read_previous.get(k,0) for k in ("radius","tracer","velocity")):raise ValueError("Missing new field reads at phase "+str(i))
                read_previous=reads
                binding_checks.append(verify_binding(e,x,arrays,i))
                page.wait_for_timeout(45)
                tmp=folder/"raw.png";page.locator("#proof").screenshot(path=str(tmp))
                img=Image.open(tmp).convert("RGB")
                if previous is not None and ImageChops.difference(img,previous).getbbox():changed+=1
                if i==0:img.save(folder/"raw-start.png")
                previous=img
                caption(tmp,frames/f"frame-{i:03d}.png",case,float(sec),report["metrics"])
                records.append({"frame":i,"time_s":float(sec),"progress":p,"reads":reads,"signed_velocity_min":float(arrays["velocity"][i].min()),"signed_velocity_max":float(arrays["velocity"][i].max())})
                if i%60==0:dump(folder/"field-reads.json",records)
            dump(folder/"field-reads.json",records)
            request(page,0);page.wait_for_timeout(100);page.locator("#proof").screenshot(path=str(folder/"raw-seek-zero.png"))
            seek_a=np.asarray(Image.open(folder/"raw-start.png").convert("RGB"),dtype=np.int16)
            seek_b=np.asarray(Image.open(folder/"raw-seek-zero.png").convert("RGB"),dtype=np.int16)
            seek_diff=float(np.mean(np.max(np.abs(seek_a-seek_b),axis=2)>12))
            dump(folder/"binding-checks.json",binding_checks)
            # Separate genuine orbit evidence from the preserved side-view video.
            for j,p in enumerate((0.,.5,1.)):
                request(page,p,[.68,.48,1]);page.wait_for_timeout(100)
                page.locator("#proof").screenshot(path=str(folder/f"oblique-{j}.png"))
            request(page,0)
            playback=playback_probe(page);dump(folder/"playback-report.json",playback)
            if playback["errors"] or playback["acknowledged_updates"]<2:raise ValueError("Interactive playback did not operate")
            ids=np.unique(np.round(np.linspace(0,len(t)-1,6)).astype(int))
            sheet=Image.new("RGB",(1500,448*2),"white")
            for j,i in enumerate(ids):
                im=Image.open(frames/f"frame-{i:03d}.png");im.thumbnail((500,448));sheet.paste(im,(j%3*500,j//3*448))
            sheet.save(folder/"contact-sheet.png")
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-y","-loglevel","error","-framerate","60","-i",str(frames/"frame-%03d.png"),"-c:v","libx264","-pix_fmt","yuv420p",str(folder/"animation-60fps.mp4")],check=True)
            row.update(status="rendered",rendered_frames=len(t),fps=60,changed_raw_frames=changed,field_reads=read_previous,backward_seek_changed_pixel_fraction=seek_diff,offline_capture_seconds=time.monotonic()-start,browser_errors=errors,binding_frames=len(binding_checks),maximum_radius_display_error=max(b["radius_display_error"] for b in binding_checks),maximum_linear_rgb_error=max(b["linear_rgb_error"] for b in binding_checks),arrow_direction_checks=sum(b["visible_arrow_directions_checked"] for b in binding_checks),interactive_playback=playback)
            if changed<1 or seek_diff>.01 or errors:row["status"]="insufficient"
        except Exception as exc:row.update(status="failed",error=type(exc).__name__+": "+str(exc)[:400],browser_errors=errors)
        finally:
            if page:page.close()
        dump(folder/"render-report.json",row);summary[case]=row;dump(OUT/"summary.json",summary);print(case,row,flush=True)
    browser.close()
if any(r["status"]!="rendered" for r in summary.values()):raise SystemExit(1)
