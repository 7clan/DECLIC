"""Record actual DÉCLIC Studio browser frames, not external solver images."""
import hashlib,json,os,subprocess,sys
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from PIL import Image,ImageChops
out=Path(sys.argv[1]);out.mkdir(exist_ok=True,parents=True)
pdf=Path(sys.argv[2]);question=sys.argv[3];row=None;track=None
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
    page.locator('#course-file').set_input_files({'name':'unseen-paper.pdf','mimeType':'application/pdf','buffer':pdf.read_bytes()})
    with page.expect_response(lambda r:r.url.endswith('/api/documents') and r.request.method=='POST',timeout=120000) as upload:
        page.locator('#upload-form button').click()
    doc=upload.value.json();assert upload.value.status==201,doc
    page.locator('[data-view="studio"]').click()
    page.locator('#studio-document').select_option(doc['id'])
    # The application automatically selects the only configured provider mode.
    # Never override disabled selectors or bypass the user's explicit consent.
    page.wait_for_function("['cloud','hybrid'].includes(state.aiMode)")
    page.locator('#studio-advanced').evaluate("(el)=>el.open=true")
    page.locator('#studio-presentation').select_option('pdf_reference')
    mode=page.locator('#studio-ai-mode')
    assert mode.input_value() in ('cloud','hybrid'),mode.input_value()
    page.locator('#studio-consent').check()
    expect(page.locator('#studio-consent')).to_be_checked()
    print("PDF upload confirmed:",doc['id'],"AI mode:",mode.input_value(),flush=True)
    page.locator('#studio-question').fill(question)
    page.screenshot(path=str(out/'pdf-question.png'),full_page=True)
    with page.expect_response(lambda r:r.url.endswith('/api/pdf-reference-lesson') and r.request.method=='POST',timeout=930000) as resp:
        page.locator('#studio-send').click()
    result=resp.value.json();(out/'lesson-response.json').write_text(json.dumps(result,indent=2))
    assert resp.value.status==200 and result['status'] in ('generated','partial'),result
    assert result['document_sha256']==hashlib.sha256(pdf.read_bytes()).hexdigest()
    assert result['selected_model'].startswith('aloha/'),result
    row=result['descriptor']
    track=page.evaluate("(id)=>api('/api/pdf-reference-lesson/'+id+'/track')",row['id'])
    assert len(track['phases'])==81
    if row['components']:expect(page.locator('#studio-component-guide')).to_be_visible()
    else:expect(page.locator('#studio-component-guide')).to_be_hidden()
    assert page.locator('#studio-component-list p').count()==len(row['components'])
    if result['status']=='generated':assert row['source_evidence'] and len(row['components'])>0
    elif not row['components']:assert result.get('label_status')=='unavailable'
    page.screenshot(path=str(out/'lesson-and-components.png'),full_page=True)
    host=page.locator('#studio-3d')
    expect(host).to_have_attribute('data-ready','true',timeout=90000)
    expect(host).to_have_attribute('data-reference-model',row['id'])
    board=host
    label_ids={r['geom'] for r in track.get('labels',[])}
    if label_ids:
        expect(page.locator('#studio-reference-label-toggle')).to_be_visible()
        overlay=host.locator('svg.studio3d-leaders')
        assert overlay.count()==1
        style=overlay.evaluate("(el)=>({background:getComputedStyle(el).backgroundColor,image:getComputedStyle(el).backgroundImage,shadow:getComputedStyle(el).boxShadow})")
        assert style['background'] in ('rgba(0, 0, 0, 0)','transparent') and style['image']=='none' and style['shadow']=='none',style
        board.screenshot(path=str(out/'labels-on-phase0.png'))
        page.locator('#studio-reference-label-toggle').click()
        board.screenshot(path=str(out/'labels-off-phase0.png'))
        page.locator('#studio-reference-label-toggle').click()
        (out/'overlay-style.json').write_text(json.dumps(style,indent=2))
    phases=track['phases']
    for k,phase in enumerate(phases):
        page.locator('#studio-reference-phase').evaluate("(el,k)=>{el.value=String(k);el.dispatchEvent(new Event('input',{bubbles:true}));}",k)
        expect(host).to_have_attribute('data-reference-phase',str(k))
        snap=page.evaluate('window.Declic3D.referenceSnapshot()')
        if not (snap['phase']==k and snap['drawTriangles']>0):
            board.screenshot(path=str(out/f'failed-frame-{k:03d}.png'));(out/'failure-snapshot.json').write_text(json.dumps(snap,indent=2));raise AssertionError(('No visible geometry or phase mismatch',k,snap['drawTriangles']))
        error=max((abs(a-b) for id,m in phase['world_transforms'].items() for ar,br in zip(m,snap['sourceTransforms'][id]) for a,b in zip(ar,br)),default=0.0)
        assert set(snap['sourceTransforms'])==set(phase['world_transforms'])
        assert error<1e-7, (k,error)
        assert {r['geom'] for r in snap['labels']}==label_ids
        label_error=max((abs(a-b) for r in snap['labels'] for a,b in zip(r['sourceAnchor'],[phase['world_transforms'][r['geom']][j][3] for j in range(3)])),default=0.)
        assert label_error<1e-7
        samples.append({'label_anchor_error':label_error,'visible_labels':sum(r['visible'] for r in snap['labels']),'phase':k,'matrix_max_error':error,'meshInstances':snap['meshInstances'],'drawTriangles':snap['drawTriangles'],'sourceVisual':snap.get('sourceVisual')})
        board.screenshot(path=str(out/f'frame-{k:03d}.png'),animations='disabled',timeout=30000)
        if k in (0,len(phases)//2,len(phases)-1):page.screenshot(path=str(out/f'app-{k:03d}.png'),animations='disabled',timeout=90000)
    if label_ids:
        page.locator('#studio-reference-label-toggle').click();expect(page.locator('#studio-reference-label-toggle')).to_have_text('Show labels')
        page.locator('#studio-reference-label-toggle').click();expect(page.locator('#studio-reference-label-toggle')).to_have_text('Hide labels')
    # Verify the actual built-in studio playback button, and manual seek after play.
    if row['animated']:
        page.locator('#studio-play').click()
        expect(host).to_have_attribute("data-reference-phase",__import__("re").compile(r"^(?:[5-9]|[1-8][0-9])$"),timeout=15000)
        page.locator('#studio-play').click()
        page.locator('#studio-reference-phase').evaluate("(el)=>{el.value='0';el.dispatchEvent(new Event('input',{bubbles:true}));}")
        expect(host).to_have_attribute('data-reference-phase','0')
    # Orbit interaction is not a screenshot overlay: camera position must change.
    before=page.evaluate('window.Declic3D.referenceSnapshot().camera')
    host.scroll_into_view_if_needed();box=host.bounding_box();page.mouse.move(box['x']+box['width']*.55,box['y']+box['height']*.4);page.mouse.down();page.mouse.move(box['x']+box['width']*.67,box['y']+box['height']*.5,steps=8);page.mouse.up()
    after=page.evaluate('window.Declic3D.referenceSnapshot().camera')
    assert sum(abs(a-b) for a,b in zip(before,after))>1e-8
    page.screenshot(path=str(out/'app-orbit.png'),timeout=90000)
    page.locator('#studio-expand-view').click();host.scroll_into_view_if_needed();box=host.bounding_box();page.mouse.move(box['x']+box['width']*.55,box['y']+box['height']*.45);a=page.evaluate('window.Declic3D.referenceSnapshot().cameraDistance');page.mouse.wheel(0,-180);page.wait_for_timeout(200);b=page.evaluate('window.Declic3D.referenceSnapshot().cameraDistance');assert b<a,(a,b);page.screenshot(path=str(out/'app-zoom-expanded.png'),timeout=90000)
    # Expanded workspace hides the conversation toolbar; restore it before Reset.
    page.locator('#studio-expand-view').click()
    expect(page.locator('#studio-clear')).to_be_visible()
    page.locator('#studio-clear').click();expect(host).to_be_hidden()
    browser.close()
assert not errors,errors
if len(samples)>1:
    a=Image.open(out/'frame-000.png').convert('RGB');b=Image.open(out/f'frame-{len(samples)//2:03d}.png').convert('RGB')
    assert ImageChops.difference(a,b).getbbox() is not None
    subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate','20','-i',str(out/'frame-%03d.png'),'-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-c:v','libx264','-pix_fmt','yuv420p',str(out/'declic-studio.mp4')],check=True)
report={'reference':row,'source_phase_count':len(samples),'label_count':len(label_ids),'max_label_anchor_error':max(s['label_anchor_error'] for s in samples),'samples':samples,'max_source_matrix_error':max(s['matrix_max_error'] for s in samples),'app_ui':'DÉCLIC Studio, real application route and controls','orbit_verified':True,'reset_verified':True,'browser_errors':errors,'blocked_external_requests':external,'scope':'Real PDF upload, standard Send with experimental visualization selected, fresh AI retrieval and simulation, private lesson assets and recorded browser playback.','wheel_zoom_verified':True,'pdf_sha256':result['document_sha256'],'selected_model':result['selected_model'],'component_count':len(row['components']),'lesson_status':result['status'],'label_status':result.get('label_status'),'focus_status':result.get('focus_status')}
(out/'browser-report.json').write_text(json.dumps(report,indent=2))
print(json.dumps({k:report[k] for k in ('source_phase_count','max_source_matrix_error','orbit_verified','reset_verified','browser_errors')}))

assert result['status']=='generated','Simulation delivered and browser verified; full explanation still incomplete'
