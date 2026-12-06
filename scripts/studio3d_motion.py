"""Measure visible object animation with a fixed camera, independent of AI claims."""
from io import BytesIO
from PIL import Image,ImageChops
from browser_wait import wait_for

def frame_difference(a,b):
    diff=ImageChops.difference(a,b)
    mask=ImageChops.lighter(ImageChops.lighter(diff.getchannel("R"),diff.getchannel("G")),diff.getchannel("B"))
    return sum(mask.histogram()[18:])/(a.width*a.height)

def check_motion(page,mode,frame_prefix=None):
    host=page.locator("#studio-3d")
    images=[];camera=host.get_attribute("data-camera")
    for phase in (.05,.27,.52,.78,.95):
        if mode=="custom3d":
            page.evaluate("""p=>{const d=document.querySelector('#studio-3d'),a=Number(d.dataset.phaseStart||0),b=Number(d.dataset.phaseEnd||1);d.querySelector('iframe').contentWindow.postMessage({channel:'declic-custom3d',kind:'progress',progress:a+(b-a)*p},'*')}""",phase)
            wait_for(page,"p=>Math.abs(Number(document.querySelector('#studio-3d').dataset.renderedProgress)-p)<.001",phase,timeout=10000)
        else:
            page.evaluate("p=>Declic3D.progress(p)",phase)
        page.wait_for_timeout(150)
        assert host.get_attribute("data-camera")==camera,"Camera moved during fixed-camera animation check"
        images.append(Image.open(BytesIO(host.screenshot(animations="disabled"))).convert("RGB"))
        if frame_prefix is not None:images[-1].save(str(frame_prefix)+f"-{phase:.2f}.png")
    diffs=[round(frame_difference(a,b),6) for a,b in zip(images,images[1:])]
    # This detects visible change; human review still determines if the
    # motion is physically meaningful rather than decorative or label-only.
    return {"fixed_camera":True,"phase_differences":diffs,"moving":sum(d>.003 for d in diffs)>=2}
