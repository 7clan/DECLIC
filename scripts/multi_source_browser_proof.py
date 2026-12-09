"""Record actual DÉCLIC Studio browser frames, not external solver images."""
import hashlib,json,os,subprocess,sys,io,wave,time,re,contextlib
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from PIL import Image,ImageChops
out=Path(sys.argv[1]);out.mkdir(exist_ok=True,parents=True)
pdf=Path(sys.argv[2]);question=sys.argv[3];row=None;track=None
errors=[];external=[];samples=[];audio_responses=[];voice_report=[];spoken_motion=[]
class ScreenRecording:
    """Continuous actual browser screen and PulseAudio recording; no synthetic voiceover."""
    def __init__(self):
        self.proc=None;self.start_time=None;self.clips=[]
    def start(self):
        self.start_time=time.monotonic()
        self.proc=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-thread_queue_size','512','-f','x11grab','-framerate','12','-video_size','1440x1000','-i',os.environ['DISPLAY'],'-thread_queue_size','512','-f','pulse','-i','declic.monitor','-c:v','libx264','-preset','ultrafast','-crf','29','-pix_fmt','yuv420p','-fps_mode','cfr','-r','12','-af','aresample=async=1000:first_pts=0','-c:a','aac','-movflags','+faststart',str(out/'full-interaction-uncut.mp4')],stdin=subprocess.PIPE)
    def now(self):return max(0,time.monotonic()-self.start_time)
    def clip(self,name,start,end):
        if end>start:self.clips.append({"name":name,"start":start,"end":end})
    def stop(self):
        if self.proc is None:return
        if self.proc.poll() is None:self.proc.communicate(b'q',timeout=60)
        assert self.proc.returncode==0
        self.proc=None
    def export(self):
        source=out/'full-interaction-uncut.mp4'
        if not source.is_file():return
        probe=subprocess.run(['ffprobe','-v','error','-show_entries','stream=codec_type,start_time,duration,avg_frame_rate,nb_frames','-of','json',str(source)],capture_output=True,text=True,check=True)
        (out/'recording-streams.json').write_text(probe.stdout)
        for clip in self.clips:
            name=clip["name"];target=out/(name+'.mp4')
            subprocess.run(['ffmpeg','-y','-loglevel','error','-ss',str(clip["start"]),'-i',str(source),'-t',str(clip["end"]-clip["start"]),'-c:v','libx264','-preset','fast','-crf','23','-c:a','aac','-movflags','+faststart',str(target)],check=True)
            volume=subprocess.run(['ffmpeg','-hide_banner','-i',str(target),'-vn','-af','volumedetect','-f','null','-'],capture_output=True,text=True,check=True).stderr
            peak=re.search(r'max_volume: (-?[0-9.]+) dB',volume)
            clip["recorded_peak_db"]=float(peak.group(1)) if peak else None
            assert peak and float(peak.group(1))>-50,(name,"No recorded speech")
        (out/'recording-timeline.json').write_text(json.dumps(self.clips,indent=2))
        if self.clips:
            playlist=out/'recording-concat.txt'
            playlist.write_text("".join("file '"+c["name"]+".mp4'\n" for c in self.clips))
            subprocess.run(['ffmpeg','-y','-loglevel','error','-f','concat','-safe','0','-i',str(playlist),'-c','copy','-movflags','+faststart',str(out/'complete-narrated-demonstration.mp4')],check=True)
    @contextlib.contextmanager
    def scope(self):
        try:yield self
        finally:
            self.stop()
            if self.clips and not (out/'recording-timeline.json').exists():
                try:self.export()
                except Exception as exc:print('Partial evidence export failed:',type(exc).__name__,str(exc),flush=True)

with sync_playwright() as p, ScreenRecording().scope() as recorder:
    browser=p.chromium.launch(headless=False,ignore_default_args=['--mute-audio'],args=['--no-sandbox','--enable-unsafe-swiftshader','--use-angle=swiftshader','--autoplay-policy=no-user-gesture-required','--kiosk','--disable-features=Translate','--disable-translate'])
    page=browser.new_page(viewport={'width':1440,'height':1000},device_scale_factor=1)
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('response',lambda r:audio_responses.append(r) if r.url.endswith('/api/studio/audio') and r.request.method=='POST' else None)
    def restrict(route):
        if route.request.url.startswith('http://127.0.0.1:8000/'):route.continue_()
        else:external.append(route.request.url);route.abort()
    page.route('**/*',restrict)
    page.goto('http://127.0.0.1:8000')
    page.locator('#demo-login').click();expect(page.locator('#auth-overlay')).to_be_hidden(timeout=30000)
    for _ in range(3):
        if page.evaluate('state.language')==os.getenv('DECLIC_TEST_LANG','en'):break
        page.locator('#language').click()
    assert page.evaluate('state.language')==os.getenv('DECLIC_TEST_LANG','en')
    page.locator('[data-view="library"]').click()
    page.locator('#course-file').set_input_files({'name':'unseen-paper.pdf','mimeType':'application/pdf','buffer':pdf.read_bytes()})
    previous_ids=page.evaluate("state.documents.map(d=>d.id)")
    with page.expect_response(lambda r:r.url.endswith('/api/documents') and r.request.method=='POST',timeout=120000) as upload:
        page.locator('#upload-form button').click()
    # Chromium may evict the response body during a large upload or reader load.
    # Verify status, new owner-scoped library entry and actual stored bytes;
    # never rely on an inspector-cache copy or upload the file a second time.
    assert upload.value.status==201,("PDF upload HTTP status",upload.value.status)
    page.wait_for_function("ids=>state.documents.filter(d=>!ids.includes(d.id)).length===1",arg=previous_ids,timeout=120000)
    doc=page.evaluate("ids=>state.documents.find(d=>!ids.includes(d.id))",previous_ids)
    expected_hash=hashlib.sha256(pdf.read_bytes()).hexdigest()
    stored=page.evaluate("""async id=>{const r=await fetch('/api/documents/'+encodeURIComponent(id)+'/pdf',{headers:{Authorization:'Bearer '+state.token}});if(!r.ok)throw Error('Stored PDF HTTP '+r.status);const b=await r.arrayBuffer();const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b)),x=>x.toString(16).padStart(2,'0')).join('');return {hash,bytes:b.byteLength};}""",doc['id'])
    assert stored['hash']==expected_hash and stored['bytes']==pdf.stat().st_size,stored
    (out/'upload-integrity.json').write_text(json.dumps({'http_status':201,'document_id':doc['id'],'source_sha256':expected_hash,'stored':stored,'page_count':doc['page_count']},indent=2))
    print("Stored PDF integrity verified:",stored['bytes'],"bytes",doc['page_count'],"pages",flush=True)
    expect(page.locator('#upload-form button')).to_be_enabled(timeout=120000)
    page.locator('[data-view="studio"]').click()
    expect(page.locator('#studio-settings')).to_be_hidden()
    expect(page.locator('#studio-document')).to_be_hidden()
    page.locator('#studio-settings-open').click()
    expect(page.locator('#studio-settings')).to_be_visible()
    page.locator('#studio-document').select_option(doc['id'])
    # The application automatically selects the only configured provider mode.
    # Never override disabled selectors or bypass the user's explicit consent.
    page.wait_for_function("['cloud','hybrid'].includes(state.aiMode)")
    page.locator('#studio-advanced').evaluate("(el)=>el.open=true")
    page.locator('#studio-presentation').select_option('pdf_reference')
    page.locator('#studio-gemini-model').select_option('')
    assert page.locator('#studio-gemini-model').input_value()==''
    mode=page.locator('#studio-ai-mode')
    assert mode.input_value() in ('cloud','hybrid'),mode.input_value()
    page.locator('#studio-consent').check()
    page.locator('#studio-voice').check()
    page.locator('#studio-voice-engine').select_option('local')
    expect(page.locator('#studio-consent')).to_be_checked()
    print("PDF upload confirmed:",doc['id'],"AI mode:",mode.input_value(),flush=True)
    page.screenshot(path=str(out/'settings-open.png'))
    page.locator('#studio-settings-close').click()
    expect(page.locator('#studio-settings')).to_be_hidden()
    assert page.locator('#studio-document').input_value()==doc['id']
    expect(page.locator('#studio-question')).to_be_visible()
    page.locator('#studio-question').fill(question)
    page.screenshot(path=str(out/'pdf-question.png'),full_page=True)
    recorder.start()
    send_time=time.monotonic()
    with page.expect_response(lambda r:r.url.endswith('/api/pdf-reference-lesson') and r.request.method=='POST',timeout=930000) as resp:
        page.locator('#studio-send').click()
    response_seconds=time.monotonic()-send_time
    result=resp.value.json();(out/'lesson-response.json').write_text(json.dumps(result,indent=2))
    assert resp.value.status==200 and result['status'] in ('generated','partial'),result
    assert result['document_sha256']==hashlib.sha256(pdf.read_bytes()).hexdigest()
    assert result['selected_model'].startswith(os.getenv('DECLIC_EXPECTED_MODEL_PREFIX','aloha/')),result
    row=result['descriptor']
    track=page.evaluate("(id)=>api('/api/pdf-reference-lesson/'+id+'/track')",row['id'])
    static=bool(result.get('external_static'))
    assert len(track['phases'])==(1 if static else 81)
    assert static == (not row['animated']),result
    if static:assert track.get('surface_ranges') and track.get('appearance'),track.keys()
    if os.getenv('DECLIC_EXPECT_EXTERNAL')=='1':assert static and result['selected_model'].startswith('external:'),result
    if os.getenv('DECLIC_EXPECT_EXTERNAL')=='0':assert not static and not result['selected_model'].startswith('external:'),result
    assert not static or all(s['phase_range']==[0,0] for s in row.get('lesson_steps',[]))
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
    if static:
        snap=page.evaluate('window.Declic3D.referenceSnapshot()')
        ownership=snap['surfaceOwnership']
        assert ownership['renderedSourceTriangles']<=ownership['uniqueSourceMeshTriangles'],ownership
        (out/'external-surface-ownership.json').write_text(json.dumps(ownership,indent=2))
        board.screenshot(path=str(out/'external-initial.png'))
    ready_seconds=time.monotonic()-send_time
    (out/'user-latency.json').write_text(json.dumps({'api_response_seconds':response_seconds,'interactive_ready_seconds':ready_seconds,'backend_timing':result.get('performance')},indent=2))
    if result['status']=='generated':
        steps=row['lesson_steps']
        assert steps and all(15<=len(s['narration'])<=450 for s in steps)
        # Record the actual browser screen and its PulseAudio monitor together.
        # The application speaks its own generated narration; no separate voiceover.
        initial_start=max(0,recorder.now()-3)
        def wait_narration(expected,kind):
            observed=[];deadline=time.monotonic()+600
            while time.monotonic()<deadline:
                status=page.evaluate("""()=>{const s=window.Declic3D.referenceSnapshot();return {audio:document.querySelector('#studio-svg').dataset.audio,step:document.querySelector('#studio-count').textContent,phase:Number(document.querySelector('#studio-3d').dataset.referencePhase),button:document.querySelector('#studio-play').textContent,backend:document.querySelector('#studio-svg').dataset.voiceBackend,cameraDistance:s?.cameraDistance,cameraTarget:s?.cameraTarget,view:s?.workspaceMode,viewIds:s?.workspaceIds,transitioning:s?.cameraTransitioning,transitionCount:s?.cameraTransitionCount,visibleLabels:s?.labels?.filter(r=>r.visible).map(r=>r.geom),visibleObjects:s?.sourceVisual?.visibleSourceObjects};}""")
                if status['audio']=='playing':
                    index=int(status['step'].split('/')[0].strip())-1
                    step=expected[index];start,end=step['phase_range']
                    assert round(start*80)-1<=status['phase']<=round(end*80)+1,status
                    if step.get('visual_action') and step.get('visual_status')=='bound' and step['visual_action'] not in ('explain','retrieve'):
                        assert status['view']==step['visual_action'],status
                    observed.append(status)
                if observed and status['button'].strip().endswith('Play') and status['step'].strip()==f"{len(expected)} / {len(expected)}":break
                page.wait_for_timeout(250)
            else:raise AssertionError("Narrated segment did not finish: "+kind)
            assert {int(x['step'].split('/')[0]) for x in observed}==set(range(1,len(expected)+1)),kind
            assert all(x['backend']=='piper-neural' for x in observed),kind
            return observed
        spoken_motion.extend(wait_narration(steps,'initial'))
        recorder.clip('narrated-studio',initial_start,recorder.now())
        (out/'recording-checkpoints.json').write_text(json.dumps(recorder.clips,indent=2))
        assert any(x['view'] in ('focus','isolate','transparent','section') and x['viewIds'] for x in spoken_motion),"No automatically directed component view during narration"
        assert max(x['transitionCount'] for x in spoken_motion)>0,"No automatic camera transition observed"
        heard=set()
        for i,r in enumerate(audio_responses):
            assert r.status==200,(r.status,r.url)
            assert r.headers.get('x-studio-voice')=='piper-neural',r.headers
            payload=r.request.post_data_json
            data=r.body()
            with wave.open(io.BytesIO(data),'rb') as wav:
                frames=wav.readframes(wav.getnframes());duration=len(frames)/(wav.getframerate()*wav.getsampwidth()*wav.getnchannels())
                assert duration>0.1 and any(frames)
            (out/f'voice-step-{i+1:02d}.wav').write_bytes(data)
            heard.add(payload['text']);voice_report.append({'text':payload['text'],'backend':r.headers.get('x-studio-voice'),'duration':duration})
        assert heard=={step['narration'] for step in steps}, "Some generated explanation steps were not synthesized"
        assert spoken_motion and all(x['backend']=='piper-neural' for x in spoken_motion)
        if static:assert all(x['phase']==0 for x in spoken_motion),spoken_motion
        else:assert any(len({x['phase'] for x in spoken_motion if x['step']==step})>1 for step in {x['step'] for x in spoken_motion}),"No changing native pose observed during narration"
        (out/'narration-report.json').write_text(json.dumps({'steps':voice_report,'playback_samples':spoken_motion},indent=2))
        if os.getenv('DECLIC_TEST_LANG')=='ar':
            assert all(re.search(r'[\u0600-\u06ff]',s['narration']) for s in steps)
            assert all(r.request.post_data_json.get('lang')=='ar' for r in audio_responses)
        page.locator('#studio-steps button').first.click()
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
        visible=[r for r in snap['labels'] if r['visible']]
        assert len(visible)<=6 and len({r['displayGroup'] for r in visible})==len(visible),visible
        samples.append({'label_anchor_error':label_error,'visible_labels':sum(r['visible'] for r in snap['labels']),'phase':k,'matrix_max_error':error,'meshInstances':snap['meshInstances'],'drawTriangles':snap['drawTriangles'],'sourceVisual':snap.get('sourceVisual')})
        board.screenshot(path=str(out/f'frame-{k:03d}.png'),animations='disabled',timeout=30000)
        if k in (0,len(phases)//2,len(phases)-1):page.screenshot(path=str(out/f'app-{k:03d}.png'),animations='disabled',timeout=90000)
    if label_ids:
        page.locator('#studio-reference-label-toggle').click();expect(page.locator('#studio-reference-label-toggle')).to_have_text('Show labels')
        page.locator('#studio-reference-label-toggle').click();expect(page.locator('#studio-reference-label-toggle')).to_have_text('Hide labels')
    # Verify the actual built-in studio playback button, and manual seek after play.
    if row['animated'] and result['status']!='generated':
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
    # Static geometry requires real chat cuts, never fake motion or a native-only sourceVisual.
    followups=[]
    if result['status']=='generated' and (static or os.getenv('DECLIC_BASELINE_ONLY')!='1' or os.getenv('DECLIC_ARABIC_CUT')=='1'):
        def ask_workspace(question,name,timeout=600000):
            page.locator('#studio-question').fill(question)
            asked_at=recorder.now()
            with page.expect_response(lambda r:r.url.endswith('/api/scientific-workspace') and r.request.method=='POST',timeout=timeout) as event:
                page.locator('#studio-send').click()
            response=event.value.json()
            (out/f'workspace-{name}-response.json').write_text(json.dumps(response,indent=2))
            assert event.value.status==200,response
            expect(page.locator('#studio-send')).to_be_enabled(timeout=120000)
            ready_at=recorder.now()
            expect(host).to_have_attribute('data-ready','true',timeout=90000)
            # Wait for actual narration, including camera transition; do not stop playback.
            if response['action']=='motion':
                expected=response['revision']['descriptor']['lesson_steps']
            else:
                phase=response['phase']/80
                expected=[{"phase_range":[phase,phase],"visual_action":response['action'],"visual_status":"bound"}]
            observed=wait_narration(expected,name)
            recorder.clip('followup-'+name,max(asked_at,ready_at-2),recorder.now())
            (out/'recording-checkpoints.json').write_text(json.dumps(recorder.clips,indent=2))
            snap=page.evaluate('window.Declic3D.referenceSnapshot()')
            page.screenshot(path=str(out/f'workspace-{name}.png'))
            followups.append({"question":question,"response":response,"snapshot":snap,"narration_samples":observed,"request_time":asked_at,"response_time":ready_at})
            (out/'workspace-report.json').write_text(json.dumps(followups,indent=2))
            return response,snap
        if static:
            _,baseline=ask_workspace('Restore the complete original model.','static-overview')
            target=row['components'][0]['name']
            requests=[
                ('static-in-assembly',f'Cut through the {target} at its midpoint, keeping the rest of the model visible. Explain the actual source geometry.'),
                ('static-isolated',f'Show only the {target}, cut through its middle and hide all other components.'),
                ('static-both-halves',f'Show both complementary halves of the {target} with a gap, cut along the original model Z axis at its midpoint. Hide other components.'),
                ('static-transparent',f'Show only the {target} with a midpoint cross section and make the retained half translucent.'),
                ('static-restore','Restore the complete original model with no cuts, hidden parts or separated copies.')
            ]
            checks=[]
            for name,question in requests:
                a,s=ask_workspace(question,name);v=s.get('sectionView') or {}
                valid={'source_unchanged':s['sourceTransforms']==baseline['sourceTransforms'],'model_unchanged':host.get_attribute('data-reference-model')==row['id']}
                if name=='static-restore':valid.update(restored=a['action']=='restore' and not s['clippingPlanes'] and not s['splitCopies'])
                else:
                    valid.update(section=a['action']=='section' and bool(s['workspaceIds']) and len(s['clippingPlanes'])==1,visibility=s['sectionIsolated']==(name!='static-in-assembly'))
                    if name=='static-both-halves':valid.update(both=v.get('side')=='both' and v.get('axis')=='z' and abs(v.get('position',0)-.5)<.02 and s['splitCopies']==2*len(s['workspaceIds']) and s['splitGap']>0)
                    if name=='static-transparent':valid.update(transparency=v.get('transparent') is True)
                checks.append({'name':name,'checks':valid,'response':a,'snapshot':s})
                (out/'static-cut-report.json').write_text(json.dumps(checks,indent=2))
            assert all(all(x['checks'].values()) for x in checks),checks
        elif os.getenv('DECLIC_ARABIC_CUT')=='1':
            _,baseline=ask_workspace('Restore the complete original model.','overview')
            target=os.environ['DECLIC_CUT_TARGET']
            original_count=baseline['sourceVisual']['visibleSourceObjects']
            observed=[]
            requests=[
                ('in-assembly',f'Cut through the {target} at its midpoint, keeping the rest of the model visible. Explain the visible parts in simple English. Do not invent internal geometry.'),
                ('isolated',f'Show only the {target}, cut through the middle and hide the rest of the model. Explain what I can actually see.'),
                ('both-halves',f'Show both complementary halves of the {target} side by side with a visible gap between them, using a cut along the original model vertical Z axis at the midpoint. Hide the other components. Explain in simple English that this is a visual cut and not a new solid model.'),
                ('opposite-side',f'Show only the {target} with the opposite (negative) side retained after a cut along the original model X axis, 35 percent across its bounds. Do not show the other half.'),
                ('transparent-cut',f'Show the {target} alone with a midpoint cross-section and make the retained half translucent so I can look through it. Explain what is present and what is missing.'),
                ('restore','Restore the complete original model, with no cuts, separated copies, hidden parts or changed materials.')
            ]
            for name,question in requests:
                before_audio=len(audio_responses)
                a,s=ask_workspace(question,name)
                src=s['sourceVisual'];view=s.get('sectionView') or {}
                checks={'source_unchanged':s['sourceTransforms']==baseline['sourceTransforms'],'model_unchanged':host.get_attribute('data-reference-model')==row['id']}
                if name=='restore':
                    checks.update(restored=a['action']=='restore' and not s['clippingPlanes'] and not s.get('splitCopies') and src['visibleSourceObjects']==original_count and src['sectionedSourceObjects']==0 and src['translucentSourceObjects']==0)
                else:
                    checks.update(section=a['action']=='section' and len(s['clippingPlanes'])==1 and src['sectionedSourceObjects']>0,visibility=(src['visibleSourceObjects']==original_count and not s['sectionIsolated']) if name=='in-assembly' else (0<src['visibleSourceObjects']<original_count and s['sectionIsolated']))
                    if name=='both-halves':checks.update(both=view.get('side')=='both' and view.get('axis')=='z' and abs(view.get('position',0)-.5)<.02 and s.get('splitCopies',0)==2*src['sectionedSourceObjects'] and s.get('splitGap',0)>0)
                    elif name=='opposite-side':checks.update(direction=view.get('axis')=='x' and view.get('side')=='negative' and abs(view.get('position',0)-.35)<.02 and not s.get('splitCopies'))
                    elif name=='transparent-cut':checks.update(transparent=view.get('transparent') is True)
                audio=[]
                for r in audio_responses[before_audio:]:
                    if r.request.post_data_json.get('text')!=a['narration']:continue
                    data=r.body()
                    with wave.open(io.BytesIO(data),'rb') as wav:
                        assert wav.getnframes()>0 and any(wav.readframes(wav.getnframes()))
                    assert r.status==200 and r.headers.get('x-studio-voice')=='piper-neural' and r.request.post_data_json.get('lang')=='en'
                    (out/f'voice-{name}.wav').write_bytes(data)
                    audio.append('piper-neural/en')
                checks['english_voice']=bool(audio)
                observed.append({'name':name,'checks':checks,'response':a,'snapshot':s})
                (out/'independent-cut-report.json').write_text(json.dumps(observed,indent=2))
                print('Cut behavior:',name,json.dumps(checks), 'planner visibility:',a.get('visibility'),'rendered isolation:',s.get('sectionIsolated'), 'visible:',src['visibleSourceObjects'],'baseline:',original_count,flush=True)
            assert all(all(x['checks'].values()) for x in observed),[(x['name'],x['checks']) for x in observed]
        else:
            # Start from the restored view, not from the last directed teaching close-up.
            _,baseline=ask_workspace('Restore the complete original model before inspecting a component.','overview')
            a,s=ask_workspace('Zoom in on only the left gripper so I can clearly see its actual fingers. Isolate it from the surroundings. Do not generate a new model.','isolate')
            assert a['action']=='isolate' and a['geoms'],a
            assert s['workspaceMode']=='isolate' and s['workspaceIds']==a['geoms']
            assert s['cameraDistance']<baseline['cameraDistance'],s['cameraDistance']
            assert any(r['geom'] in a['geoms'] and r['visible'] for r in s['labels']),'Inspected component has no visible annotation'
            assert host.get_attribute('data-reference-model')==row['id']
            assert s['sourceTransforms']==baseline['sourceTransforms']
            a,s=ask_workspace('Restore the complete original model and all its visible components.','restore')
            assert a['action']=='restore' and s['workspaceMode']=='restore'
            assert host.get_attribute('data-reference-model')==row['id']
            assert s['sourceTransforms']==baseline['sourceTransforms']
            a,s=ask_workspace('Show the left gripper close up and explain its actual function, without hiding other components.','focus')
            assert a['action']=='focus' and s['workspaceMode']=='focus'
            assert host.get_attribute('data-reference-model')==row['id']
            assert s['sourceTransforms']==baseline['sourceTransforms']
            a,s=ask_workspace('Make only the left gripper outer housing translucent so I can see the existing geometry behind it. Do not invent internals.','transparent')
            assert a['action']=='transparent' and s['workspaceMode']=='transparent',a
            assert s['sourceVisual']['translucentSourceObjects']>0,s['sourceVisual']
            assert s['sourceTransforms']==baseline['sourceTransforms']
            a,s=ask_workspace('Cut a cross-section through the existing left gripper housing using a clipping plane. Show only source geometry; do not invent internal parts.','section')
            assert a['action']=='section' and s['workspaceMode']=='section',a
            assert len(s['clippingPlanes'])==1 and s['sourceVisual']['sectionedSourceObjects']>0,s['sourceVisual']
            assert s['sourceTransforms']==baseline['sourceTransforms']
            a,s=ask_workspace('Restore the complete model, including original materials and no section cut.','restore-after-section')
            assert a['action']=='restore' and not s['clippingPlanes']
            assert s['sourceVisual']['sectionedSourceObjects']==0 and s['sourceVisual']['translucentSourceObjects']==0
            assert s['sourceTransforms']==baseline['sourceTransforms']
            a,s=ask_workspace('If the detailed internal motor windings and gearbox teeth are absent from this model, search for a separate compatible detailed reference. Do not invent or replace any part.','missing-detail')
            assert a['action']=='retrieve' and 'candidates' in a,a
            assert host.get_attribute('data-reference-model')==row['id']
            assert s['sourceTransforms']==baseline['sourceTransforms']
            # Record a separate, newly solved motion on the original source.
            a,s=ask_workspace('Change the animation: open and close the two grippers using their existing actuators while keeping the shoulder and elbow controls unchanged. Use the same original model.','motion',timeout=1500000)
            assert a['action']=='motion',a
            revision=a['revision'];assert revision['status']=='generated',revision
            assert revision['parent_lesson']==row['id'] and revision['selected_model']==result['selected_model']
            assert host.get_attribute('data-reference-model')==revision['descriptor']['id']
            revised=page.evaluate("(id)=>api('/api/pdf-reference-lesson/'+id+'/track')",revision['descriptor']['id'])
            assert len(revised['phases'])==81 and set(revised['meshes'])==set(track['meshes'])
            assert any(x['qpos']!=y['qpos'] for x,y in zip(revised['phases'],track['phases'])),'No changed native trajectory'
            # This ALOHA-specific test checks the requested behavior, not a generic
            # production rule. Inspect actual actuator trajectories and finger gaps.
            source_dir=next(Path(os.environ['DECLIC_PDF_REFERENCE_DIR']).glob('*/'+revision['descriptor']['id']))
            control=json.loads((source_dir/'motion'/'control-source.json').read_text())
            controls={x['name']:x['id'] for x in control['actuators']}
            for name,id in controls.items():
                values=[p['ctrl'][id] for p in revised['phases']]
                if name in ('left/gripper','right/gripper'):
                    assert max(values)-min(values)>1e-5,(name,values)
                else:assert max(values)-min(values)<1e-8,(name,'unrequested actuator changes')
            import math
            fingers={}
            for side in ('left','right'):
                ids=[]
                for hand in ('left','right'):
                    ids.append(next(id for id,m in revised['meshes'].items() if m['source_body_name']==side+'/'+hand+'_finger_link'))
                gaps=[math.dist([p['world_transforms'][ids[0]][j][3] for j in range(3)],[p['world_transforms'][ids[1]][j][3] for j in range(3)]) for p in revised['phases']]
                fingers[side]={"minimum_gap_m":min(gaps),"maximum_gap_m":max(gaps),"initial_gap_m":gaps[0],"final_gap_m":gaps[-1]}
                assert max(gaps)-min(gaps)>.001,(side,gaps)
            followups[-1]["finger_gap_measurements"]=fingers
            for k in range(81):
                page.locator('#studio-reference-phase').evaluate("(el,k)=>{el.value=String(k);el.dispatchEvent(new Event('input',{bubbles:true}));}",k)
                expect(host).to_have_attribute('data-reference-phase',str(k))
                board.screenshot(path=str(out/f'revised-frame-{k:03d}.png'),animations='disabled',timeout=30000)
            subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate','20','-i',str(out/'revised-frame-%03d.png'),'-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-c:v','libx264','-pix_fmt','yuv420p',str(out/'workspace-revised-motion.mp4')],check=True)
            followups[-1]["revised_geometry_identity_verified"]=True
            followups[-1]["changed_solver_trajectory_verified"]=True
            (out/'workspace-report.json').write_text(json.dumps(followups,indent=2))
    page.locator('#studio-clear').click();expect(host).to_be_hidden()
    recorder.stop();recorder.export()
    browser.close()
assert not errors,errors
if len(samples)>1:
    a=Image.open(out/'frame-000.png').convert('RGB');b=Image.open(out/f'frame-{len(samples)//2:03d}.png').convert('RGB')
    assert ImageChops.difference(a,b).getbbox() is not None
    subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate','20','-i',str(out/'frame-%03d.png'),'-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-c:v','libx264','-pix_fmt','yuv420p',str(out/'declic-studio.mp4')],check=True)
report={'reference':row,'source_phase_count':len(samples),'label_count':len(label_ids),'max_label_anchor_error':max(s['label_anchor_error'] for s in samples),'samples':samples,'max_source_matrix_error':max(s['matrix_max_error'] for s in samples),'app_ui':'DÉCLIC Studio, real application route and controls','orbit_verified':True,'reset_verified':True,'browser_errors':errors,'blocked_external_requests':external,'scope':'Real PDF upload, standard Send, fresh AI retrieval, private lesson assets and recorded browser playback. Static geometry has no physical simulation.' if static else 'Real PDF upload, standard Send, fresh AI retrieval and native simulation, private lesson assets and recorded browser playback.','wheel_zoom_verified':True,'pdf_sha256':result['document_sha256'],'selected_model':result['selected_model'],'component_count':len(row['components']),'lesson_status':result['status'],'label_status':result.get('label_status'),'focus_status':result.get('focus_status'),'settings_verified':True,'narration_steps_verified':len(voice_report),'narration_playback_samples':len(spoken_motion)}
(out/'browser-report.json').write_text(json.dumps(report,indent=2))
print(json.dumps({k:report[k] for k in ('source_phase_count','max_source_matrix_error','orbit_verified','reset_verified','browser_errors')}))

assert result['status']=='generated','Simulation delivered and browser verified; full explanation still incomplete'
