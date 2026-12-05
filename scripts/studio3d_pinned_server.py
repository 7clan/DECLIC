"""Test-only real-inference server. Never imported by the normal app."""
import os, asyncio, time, json
import httpx
from app import providers
from app.main import app

original=providers.route
provider=os.environ["DECLIC_AUDIT_PROVIDER"]
model=os.environ["DECLIC_AUDIT_MODEL"]

async def pinned(prompt,validator,budget=3000,**kwargs):
    if kwargs.get("role","lesson") not in ("lesson","scene3d","custom3d"):
        return await original(prompt,validator,budget,**kwargs)
    if providers.mode() not in ("cloud","hybrid"):return None
    key_names={"gemini":("GEMINI_API_KEY","GEMEINI"),"groq":("GROQ_API_KEY",)}
    key=next((os.environ.get(k) for k in key_names[provider] if os.environ.get(k)),None)
    if not key:raise RuntimeError("Pinned audit credential missing")
    replay=os.getenv("DECLIC_STRUCTURAL_REPLAY")
    if replay and kwargs.get("role")=="custom3d":
        from pathlib import Path
        # Replay exact live-generated model for normal-speed app narration/video.
        raw=Path(replay).read_text()
        print("STRUCTURAL_REPLAY",json.dumps({"model":model,"file":Path(replay).parent.name}),flush=True)
        return validator(raw),provider,model
    variant=os.getenv("DECLIC_HELPER_VARIANT")
    if variant and kwargs.get("role")=="custom3d":
        from scripts.studio3d_prompt_variants import transform,digest
        prompt=transform(prompt,variant)
        print("HELPER_COMPARISON_PROMPT",json.dumps({"variant":variant,"sha256":digest(prompt),"bytes":len(prompt.encode())}),flush=True)
    started=time.monotonic()
    record={"provider":provider,"model":model,"role":kwargs.get("role","lesson"),"helper_variant":variant}
    try:
        sent,effective=providers.groq_request(prompt,budget) if provider=="groq" else (prompt,budget)
        async with httpx.AsyncClient(timeout=httpx.Timeout(45,connect=6,read=180 if provider=="gemini" else 45),trust_env=False) as client:
            for attempt in range(2):
                try:
                    raw=await asyncio.wait_for(providers.complete(client,provider,model,key,sent,effective),timeout=210 if provider=="gemini" else 50)
                    break
                except httpx.HTTPStatusError as error:
                    if error.response.status_code not in (502,503,504) or attempt:raise
                    print("PINNED_MODEL_TRANSIENT",json.dumps({**record,"status":error.response.status_code,"attempt":attempt+1}),flush=True)
                    await asyncio.sleep(3)
        value=validator(raw)
        record["parsed"]=True
        return value,provider,model
    except httpx.HTTPStatusError as e:
        record["status"]=e.response.status_code
        return None
    except (httpx.HTTPError,asyncio.TimeoutError,ValueError,TypeError,IndexError,KeyError,AttributeError) as e:
        record["error"]=type(e).__name__
        return None
    finally:
        record["seconds"]=round(time.monotonic()-started,2)
        print("PINNED_MODEL",json.dumps(record),flush=True)

providers.route=pinned

# Test-only: measure the original assembled graph before behavior planning.
if os.getenv("DECLIC_LIBRARY_MEASURE_REST")=="1":
    from app import library_structural
    from scripts.studio3d_rest_inspection import inspect_assembled_world
    library_structural.measure_scene=inspect_assembled_world

# This fixture is set only by the isolated benchmark, not by user input.
if os.getenv("DECLIC_ARCHIVED_SPATIAL_CANDIDATE"):
    from pathlib import Path
    from app import library_structural
    archive=json.loads(Path(os.environ["DECLIC_ARCHIVED_SPATIAL_CANDIDATE"]).read_text())
    assert archive["source_sha256"]==os.environ["DECLIC_TEST_PDF_SHA256"]
    assert archive["generation"]["provider"]==provider and archive["generation"]["model"]==model
    library_structural.archived_spatial_candidate=archive

if os.getenv("DECLIC_VISUAL_ASSEMBLY_SEARCH")=="1" or os.getenv("DECLIC_PARAMETRIC_CONSTRUCTION")=="1":
    from app import library_structural
    from scripts.studio3d_rest_inspection import inspect_assembled_world
    def render_two_views(code,label):
        from PIL import Image,ImageDraw
        from pathlib import Path
        import base64,hashlib
        if label not in ("baseline","challenger"):raise ValueError("Unexpected render label")
        out=Path(os.environ.get("DECLIC_PROOF_OUT","engine-pdf-3d-proof"))
        out.mkdir(parents=True,exist_ok=True)
        paths=[]
        for i,camera in enumerate(((.72,.42,1),(-.85,.25,1))):
            path=out/(label+"-rest-view-"+str(i+1)+".png")
            inspect_assembled_world(code,inspection_only=False,screenshot_path=str(path),camera=camera)
            paths.append(path)
        canvas=Image.new("RGB",(1000,680),"white")
        draw=ImageDraw.Draw(canvas)
        for i,path in enumerate(paths):
            im=Image.open(path).convert("RGB");im.thumbnail((990,310))
            draw.text((8,i*340+4),label+" view "+str(i+1),fill="black")
            canvas.paste(im,((1000-im.width)//2,i*340+25))
        target=out/(label+"-rest-comparison.png");canvas.save(target)
        raw=target.read_bytes()
        return {"label":label,"sha256":hashlib.sha256(raw).hexdigest(),"data":base64.b64encode(raw).decode("ascii")}
    library_structural.render_scene=render_two_views
