"""Fresh source upload and live AI author call in actual DÉCLIC Studio."""
import hashlib,json,os,subprocess,sys,time,re
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
pdf=Path(sys.argv[2]);q=sys.argv[3];expected=sys.argv[4];errors=[]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox','--enable-unsafe-swiftshader','--use-angle=swiftshader'])
    page=browser.new_page(viewport={'width':1440,'height':1000})
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://127.0.0.1:8000');page.locator('#demo-login').click();expect(page.locator('#auth-overlay')).to_be_hidden(timeout=30000)
    for _ in range(3):
        if page.evaluate('state.language')=='en':break
        page.locator('#language').click()
    page.locator('[data-view="library"]').click();page.locator('#course-file').set_input_files({'name':'fresh.pdf','mimeType':'application/pdf','buffer':pdf.read_bytes()})
    with page.expect_response(lambda r:r.url.endswith('/api/documents') and r.request.method=='POST',timeout=120000) as upload:page.locator('#upload-form button').click()
    doc=upload.value.json();assert upload.value.status==201,doc
    page.locator('[data-view="studio"]').click();page.locator('#studio-document').select_option(doc['id'])
    page.locator('#studio-advanced > summary').click();page.locator('#studio-consent').check();page.locator('#studio-question').fill(q)
    with page.expect_response(lambda r:r.url.endswith('/api/solver-author') and r.request.method=='POST',timeout=420000) as ev:page.locator('#studio-solver-author').click()
    result=ev.value.json();(out/'result.json').write_text(json.dumps(result,indent=2));assert ev.value.status==200 and result['status']=='generated',result
    assert result['solver']==expected and result['document_sha256']==hashlib.sha256(pdf.read_bytes()).hexdigest()
    base='/api/solver-author/'+result['id']
    plan=page.evaluate("async u=>await api(u)",base+'/plan');track=page.evaluate("async u=>await api(u)",base+'/track')
    (out/'plan.json').write_text(json.dumps(plan,indent=2));(out/'track.json').write_text(json.dumps(track))
    host=page.locator('#studio-3d');expect(host).to_have_attribute('data-ready','true',timeout=90000)
    phases=track['phases'];assert len(phases)==81;samples=[]
    for k,phase in enumerate(phases):
        page.locator('#studio-reference-phase').evaluate("(el,k)=>{el.value=String(k);el.dispatchEvent(new Event('input',{bubbles:true}));}",k)
        snap=page.evaluate('window.Declic3D.referenceSnapshot()')
        assert snap['phase']==k and snap['drawTriangles']>0
        assert set(snap['sourceTransforms'])==set(phase['world_transforms'])
        err=max(abs(a-b) for key,m in phase['world_transforms'].items() for ar,br in zip(m,snap['sourceTransforms'][key]) for a,b in zip(ar,br))
        assert err<1e-7
        samples.append(err);host.screenshot(path=str(out/f'frame-{k:03}.png'),timeout=30000)
        if k in (0,40,80):page.screenshot(path=str(out/f'app-{k:03}.png'),timeout=60000)
    page.locator('#studio-play').click()
    expect(host).to_have_attribute('data-reference-phase',re.compile(r'^(?:[5-9]|[1-8][0-9])$'),timeout=15000)
    page.locator('#studio-clear').click();expect(host).to_be_hidden()
    browser.close()
assert not errors,errors
subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate','20','-i',str(out/'frame-%03d.png'),'-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-c:v','libx264','-pix_fmt','yuv420p',str(out/'studio.mp4')],check=True)
(out/'browser-report.json').write_text(json.dumps({'phases':81,'max_matrix_error':max(samples),'errors':errors,'scope':'Fresh AI author call in actual Studio, no retrieved model; visual and source review separately required.'},indent=2))
