"""Record actual DÉCLIC Studio browser frames, not external solver images."""
import hashlib,json,os,subprocess,sys
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from PIL import Image,ImageChops
out=Path(sys.argv[1]);out.mkdir(exist_ok=True,parents=True)
root=Path(os.environ['DECLIC_REFERENCE_LIBRARY_DIR']);pdf=Path(sys.argv[2]);expected=sys.argv[3]
row=None;track=None
errors=[];external=[];samples=[]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox','--enable-unsafe-swiftshader','--use-angle=swiftshader'])
    page=browser.new_page(viewport={'width':1440,'height':1000},device_scale_factor=1)
    page.on('pageerror',lambda e:errors.append(str(e)))
    def restrict(route):
        if route.request.url.startswith('http://127.0.0.1:8000/'):route.continue_()
        else:external.append(route.request.url);route.abort()
    page.route('**/*',restrict)
    page.goto('http://127.0.0.1:8000')
    page.locator('#demo-login').click();expect(page.locator('#auth-overlay')).to_be_hidden(timeout=30000)
    for _ in range(3):
        if page.evaluate('state.language')=='en':break
        page.locator('#language').click()
    page.locator('[data-view="library"]').click()
    page.locator('#course-file').set_input_files({'name':'unseen-source.pdf','mimeType':'application/pdf','buffer':pdf.read_bytes()})
    with page.expect_response(lambda r:r.url.endswith('/api/documents') and r.request.method=='POST',timeout=120000) as upload:
        page.locator('#upload-form button').click()
    doc=upload.value.json();assert upload.value.status==201,doc
    page.locator('[data-view="studio"]').click()
    page.locator('#studio-document').select_option(doc['id'])
    expect(page.locator('#studio-reference-controls')).to_be_visible(timeout=20000)
    # The browser submits only the selected PDF. Expected ID is used after response.
    page.locator('#studio-question').fill('Show and explain the principal physical structure in this document.')
    with page.expect_response(lambda r:r.url.endswith('/api/reference-models/lookup') and r.request.method=='POST') as lookup:
        page.locator('#studio-reference-find').click()
    result=lookup.value.json();assert lookup.value.status==200,result
    assert result['document_sha256']==hashlib.sha256(pdf.read_bytes()).hexdigest()
    (out/'retrieval-result.json').write_text(json.dumps(result,indent=2))
    actual=(result.get('selected') or {}).get('id','none')
    assert actual==expected,(actual,expected,result)
    if actual=='none':
        expect(page.locator('#studio-reference-controls')).to_have_attribute('data-lookup-status','no_supported_reference')
        expect(page.locator('#studio-3d')).to_be_hidden()
        page.screenshot(path=str(out/'no-reference.png'))
        browser.close()
        sys.exit(0)
    row=result['selected'];track=json.loads((root/row['id']/'track.json').read_text());assert len(track['phases']) in (1,81)
    host=page.locator('#studio-3d')
    expect(host).to_have_attribute('data-ready','true',timeout=90000)
    expect(host).to_have_attribute('data-reference-model',row['id'])
    board=page.locator('#studio-explanation')
    phases=track['phases']
    for k,phase in enumerate(phases):
        page.locator('#studio-reference-phase').evaluate("(el,k)=>{el.value=String(k);el.dispatchEvent(new Event('input',{bubbles:true}));}",k)
        expect(host).to_have_attribute('data-reference-phase',str(k))
        snap=page.evaluate('window.Declic3D.referenceSnapshot()')
        assert snap['phase']==k and snap['drawTriangles']>0
        error=max((abs(a-b) for id,m in phase['world_transforms'].items() for ar,br in zip(m,snap['sourceTransforms'][id]) for a,b in zip(ar,br)),default=0.0)
        assert set(snap['sourceTransforms'])==set(phase['world_transforms'])
        assert error<1e-7, (k,error)
        samples.append({'phase':k,'matrix_max_error':error,'meshInstances':snap['meshInstances'],'drawTriangles':snap['drawTriangles'],'sourceVisual':snap.get('sourceVisual')})
        board.screenshot(path=str(out/f'frame-{k:03d}.png'),animations='disabled',timeout=30000)
        if k in (0,len(phases)//2,len(phases)-1):page.screenshot(path=str(out/f'app-{k:03d}.png'),animations='disabled')
    # Verify the actual built-in studio playback button, and manual seek after play.
    if row['animated']:
        page.locator('#studio-play').click()
        expect(host).to_have_attribute("data-reference-phase",__import__("re").compile(r"^(?:[5-9]|[1-8][0-9])$"),timeout=15000)
        page.locator('#studio-play').click()
        page.locator('#studio-reference-phase').evaluate("(el)=>{el.value='0';el.dispatchEvent(new Event('input',{bubbles:true}));}")
        expect(host).to_have_attribute('data-reference-phase','0')
    # Orbit interaction is not a screenshot overlay: camera position must change.
    before=page.evaluate('window.Declic3D.referenceSnapshot().camera')
    box=host.bounding_box();page.mouse.move(box['x']+box['width']*.55,box['y']+box['height']*.4);page.mouse.down();page.mouse.move(box['x']+box['width']*.67,box['y']+box['height']*.5,steps=8);page.mouse.up()
    after=page.evaluate('window.Declic3D.referenceSnapshot().camera')
    assert sum(abs(a-b) for a,b in zip(before,after))>1e-8
    page.screenshot(path=str(out/'app-orbit.png'))
    page.locator('#studio-clear').click();expect(host).to_be_hidden()
    browser.close()
assert not errors,errors
if len(samples)>1:
    a=Image.open(out/'frame-000.png').convert('RGB');b=Image.open(out/f'frame-{len(samples)//2:03d}.png').convert('RGB')
    assert ImageChops.difference(a,b).getbbox() is not None
    subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate','20','-i',str(out/'frame-%03d.png'),'-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-c:v','libx264','-pix_fmt','yuv420p',str(out/'declic-studio.mp4')],check=True)
report={'reference':row,'source_phase_count':len(samples),'samples':samples,'max_source_matrix_error':max(s['matrix_max_error'] for s in samples),'app_ui':'DÉCLIC Studio, real application route and controls','orbit_verified':True,'reset_verified':True,'browser_errors':errors,'blocked_external_requests':external,'scope':'Automatic local source-text reference selection in actual Studio. Generic prerecorded solver test, not AI-directed scientific animation.'}
(out/'browser-report.json').write_text(json.dumps(report,indent=2))
print(json.dumps({k:report[k] for k in ('source_phase_count','max_source_matrix_error','orbit_verified','reset_verified','browser_errors')}))
