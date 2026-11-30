"""Check the actual browser composite, not just WebGL draw-call metadata."""
from io import BytesIO
from browser_wait import wait_for
from PIL import Image, ImageChops

def geometry_pixels(page, min_fraction=.001):
    host=page.locator("#studio-3d")
    canvas=host.frame_locator("iframe").locator("canvas") if host.locator("iframe").count() else host.locator("canvas")
    canvas.wait_for(state="visible",timeout=15000)
    wait_for(page,"document.querySelector('#studio-3d').dataset.ready === 'true'",timeout=15000)
    page.wait_for_timeout(100)
    # Preserve the geometry/labels/camera exactly. Only hide the WebGL layer.
    # Identical screenshots imply the geometry is obscured, even if WebGL drew it.
    shown=Image.open(BytesIO(host.screenshot(animations="disabled"))).convert("RGB")
    original=canvas.evaluate("e=>e.style.visibility")
    try:
        canvas.evaluate("e=>e.style.visibility='hidden'")
        hidden=Image.open(BytesIO(host.screenshot(animations="disabled"))).convert("RGB")
    finally:
        canvas.evaluate("(e,v)=>e.style.visibility=v",original)
    assert shown.size==hidden.size,(shown.size,hidden.size)
    diff=ImageChops.difference(shown,hidden)
    # Require appreciable pixel differences; ignore tiny color-management noise.
    mask=ImageChops.lighter(ImageChops.lighter(diff.getchannel("R"),diff.getchannel("G")),diff.getchannel("B"))
    pixels=sum(mask.histogram()[18:])
    fraction=pixels/(shown.width*shown.height)
    report={"changed_pixels":pixels,"fraction":round(fraction,6),"size":list(shown.size)}
    assert fraction>=min_fraction, f"Geometry is absent/obscured in the actual composited board: {report}"
    return report
