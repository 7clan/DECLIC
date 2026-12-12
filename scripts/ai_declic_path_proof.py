"""Controlled generic geometry fixture, not an AI-authored lesson.
Render actual isolated worker frames and measure the same meshes at 81 phases.
"""
import json,math,subprocess
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from playwright.sync_api import sync_playwright
from scripts.browser_wait import wait_for

OUT=Path("path-proof");OUT.mkdir(exist_ok=True)
CODE="""
const path=api.solidPath([[-1,0,0],[0,.6,0],[1,0,.2]],.035,0x1769aa,{name:'measured-path'});
const arrow=api.vectorGlyph(0xc75127,{shaftRadius:.025,headRadius:.06,headFraction:.25});
arrow.group.name='measured-arrow';
scene.add(path.group,arrow.group);
return p=>{
 const a=[-1,0,0],b=[.2*Math.sin(2*Math.PI*p),.6+.2*Math.cos(2*Math.PI*p),.1*p],c=[1,-.2*p,.2];
 path.setPoints([a,b,c]);
 arrow.setEndpoints(b,[b[0],b[1]+.35,b[2]]);
};
"""
def transform(row,point):
    m=np.array(row["matrix_world"]).reshape(4,4,order="F")
    return (m@np.array([*point,1.]))[:3]
def err(a,b):return float(np.linalg.norm(np.asarray(a)-np.asarray(b)))
report={"scope":"Deterministic generic geometry fixture, not a scientific lesson or AI authoring proof","phases":0,"max_endpoint_error":0.,"stable_mesh_ids":True}
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,args=["--enable-unsafe-swiftshader","--use-angle=swiftshader"])
    try:
        page=browser.new_page(viewport={"width":1000,"height":560})
        page.goto("http://127.0.0.1:8000/",wait_until="domcontentloaded")
        page.evaluate("""code=>{
          document.body.replaceChildren();document.body.style.cssText='margin:0;padding:0;overflow:hidden';
          window.events=[];
          const f=document.createElement('iframe');f.id='proof';f.setAttribute('sandbox','allow-scripts');f.style.cssText='display:block;width:100vw;height:100vh;border:0';
          addEventListener('message',e=>{if(e.source!==f.contentWindow||e.origin!=='null'||e.data?.channel!=='declic-custom3d')return;
            events.push(e.data);if(e.data.kind==='loaded')f.contentWindow.postMessage({channel:'declic-custom3d',kind:'init',code,scientificTrackMode:true,progress:0},'*');});
          f.src='/studio3d-sandbox';document.body.append(f);
        }""",CODE)
        wait_for(page,"()=>events.some(e=>e.kind==='rendered'||e.kind==='error')",timeout=25000)
        assert not page.evaluate("events.some(e=>e.kind==='error')")
        frames=OUT/"frames";frames.mkdir(exist_ok=True)
        prior=None;receipts=[]
        for i in range(81):
            p=i/80;offset=page.evaluate("events.length")
            page.evaluate("""p=>document.querySelector('#proof').contentWindow.postMessage({channel:'declic-custom3d',kind:'inspect',progress:p,showLabels:false,camera:[.45,.25,1]},'*')""",p)
            wait_for(page,"n=>events.slice(n).some(e=>e.kind==='error'||(e.kind==='rendered'&&e.graph))",arg=offset,timeout=15000)
            e=page.evaluate("n=>events.slice(n).find(e=>e.kind==='error'||(e.kind==='rendered'&&e.graph))",offset)
            assert e["kind"]=="rendered",e
            assert abs(e["progress"]-p)<1e-8
            rows={r["name"]:r for r in e["graph"]["transforms"] if r["name"] in ("path-segment-0","path-segment-1","vector-shaft","vector-head")}
            assert len(rows)==4 and all(r["visible"] for r in rows.values())
            ids={k:r["id"] for k,r in rows.items()}
            if prior is not None:assert ids==prior
            prior=ids
            a=np.array([-1,0,0]);b=np.array([.2*math.sin(2*math.pi*p),.6+.2*math.cos(2*math.pi*p),.1*p]);c=np.array([1,-.2*p,.2])
            tip=b+np.array([0,.35,0]);join=b+np.array([0,.35*.75,0])
            endpoints={"path-segment-0":(a,b),"path-segment-1":(b,c),"vector-shaft":(b,join),"vector-head":(join,tip)}
            for k,(start,end) in endpoints.items():
                r=rows[k];error=max(err(transform(r,[0,-.5,0]),start),err(transform(r,[0,.5,0]),end))
                report["max_endpoint_error"]=max(report["max_endpoint_error"],error)
                assert error<1e-6,(i,k,error)
            receipts.append({"phase":p,"meshes":rows})
            page.locator("#proof").screenshot(path=str(frames/f"frame-{i:03d}.png"))
            report["phases"]+=1
        (OUT/"phase-receipts.json").write_text(json.dumps(receipts))
        sheet=Image.new("RGB",(1500,900),"white");draw=ImageDraw.Draw(sheet)
        for j,i in enumerate(range(0,81,10)):
            im=Image.open(frames/f"frame-{i:03d}.png").convert("RGB");im.thumbnail((500,280))
            x=j%3*500;y=j//3*300;sheet.paste(im,(x,y+20));draw.text((x+5,y+3),f"Phase {i}",fill="black")
        sheet.save(OUT/"contact-sheet.png")
        subprocess.run(["ffmpeg","-y","-loglevel","error","-framerate","20","-i",str(frames/"frame-%03d.png"),"-c:v","libx264","-pix_fmt","yuv420p",str(OUT/"path-replay.mp4")],check=True)
        report["status"]="geometry_fixture_pass_visual_review_required"
    except Exception as exc:
        report.update(status="failed",error=type(exc).__name__+": "+str(exc)[:500]);raise
    finally:
        browser.close();(OUT/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
