/* Live studio: allowlisted visual scenes, browser-native speech, bounded dialogue. */
(()=>{'use strict';
const by=id=>document.getElementById(id);
const ui={steps:[],index:0,playing:false,timer:null,epoch:0,history:[],busy:false,recognition:null,request:null,turn:0,audioRequest:null};
const fr=()=>state.language==='fr';
const say=(a,b)=>t(a,b);
const settings=by('studio-settings'),settingsOpen=by('studio-settings-open'),settingsClose=by('studio-settings-close');
function updateSettingsSummary(){
 const language=state.language,doc=by('studio-document'),selected=doc.selectedOptions[0];
 settingsOpen.textContent=language==='ar'?'الإعدادات':language==='fr'?'Paramètres':'Settings';
 settingsClose.textContent=language==='ar'?'تم':language==='fr'?'Terminé':'Done';
 const source=doc.value?selected?.textContent||'':language==='ar'?'كل ملفات PDF':language==='fr'?'Tous les PDF':'All library PDFs';
 const page=by('studio-source-page').value;
 const mode=by('studio-ai-mode').value;
 const consent=by('studio-consent').checked;
 by('studio-selection-summary').textContent=[source,page!==''?'p. '+(Number(page)+1):'',mode,consent?(language==='ar'?'موافقة خارجية':language==='fr'?'Accord externe':'External AI consent'):''].filter(Boolean).join(' · ');
}
settingsOpen.onclick=()=>{updateSettingsSummary();if(!settings.open)settings.showModal();};
settingsClose.onclick=()=>settings.close();
settings.addEventListener('close',()=>{updateSettingsSummary();settingsOpen.focus();});
settings.addEventListener('change',updateSettingsSummary);
window.addEventListener('declic:language',updateSettingsSummary);
window.addEventListener('declic:ai-mode',updateSettingsSummary);
window.addEventListener('declic:view',e=>{if(e.detail!=='studio'&&settings.open)settings.close();});

const geminiPicker=by('studio-gemini-model'),geminiRefresh=by('studio-gemini-refresh'),geminiStatus=by('studio-gemini-status');
const selectedGemini=()=>geminiPicker.value||null;
geminiRefresh.onclick=async()=>{
  geminiRefresh.disabled=true;
  const previous=geminiPicker.value;
  geminiStatus.textContent='Discovering models with the configured server credential…';
  try{
    const result=await api('/api/providers/gemini/models');
    if(result.status!=='listed')throw Error('Gemini discovery unavailable: '+result.status);
    const items=[new Option('Automatic / Automatique',''),...result.models.map(model=>new Option(model.display_name+' · '+model.id,model.id))];
    // Never silently switch an explicit selection to automatic.
    if(previous&&!result.models.some(m=>m.id===previous))items.push(new Option(previous+' (not currently listed)',previous));
    geminiPicker.replaceChildren(...items);geminiPicker.value=previous;
    geminiStatus.textContent=result.models.length+' listed models. Listing does not verify quota or generation compatibility.'+(previous&&!result.models.some(m=>m.id===previous)?' Selected model is unavailable; choose another explicitly.':'');
  }catch(error){geminiStatus.textContent=error.message+' · Selection unchanged.';}
  finally{geminiRefresh.disabled=false;}
};
geminiPicker.addEventListener('change',()=>{geminiStatus.textContent=selectedGemini()?'Fixed: '+selectedGemini()+' · Cloud consent required. No model fallback for Studio generation.':'Automatic routing enabled.';});

const svg=by('studio-svg');
const scene3d=by('studio-3d');let loader3d=null,render3dEpoch=0,latest3dProgress=0;
const workspace=scene3d.closest('.studio-layout'),widthControl=by('studio-board-width'),heightControl=by('studio-view-height'),expandControl=by('studio-expand-view');
const viewTools=by('studio-3d-view-tools'),cameraTools=by('studio-camera-tools'),cameraHint=by('studio-camera-hint');
widthControl.addEventListener('input',()=>workspace.style.setProperty('--studio-board-share',widthControl.value+'%'));
heightControl.addEventListener('input',()=>{scene3d.style.setProperty('--studio-view-height',heightControl.value+'px');by('studio-view-height-value').textContent=heightControl.value+' px';});
expandControl.addEventListener('click',()=>{const expanded=workspace.classList.toggle('explanation-expanded');expandControl.setAttribute('aria-pressed',String(expanded));expandControl.textContent=expanded?'Restore conversation':'Expand explanation';widthControl.disabled=expanded;});
for(const button of cameraTools.querySelectorAll('[data-studio-camera]'))button.addEventListener('click',()=>window.Declic3D?.view(button.dataset.studioCamera));
function refreshWorkspaceControls(){viewTools.hidden=scene3d.hidden;const supported=!scene3d.hidden&&scene3d.dataset.ready==='true'&&!scene3d.querySelector('iframe');cameraTools.hidden=!supported;cameraHint.hidden=!supported;}
new MutationObserver(refreshWorkspaceControls).observe(scene3d,{attributes:true,attributeFilter:['hidden','data-ready'],childList:true});refreshWorkspaceControls();
let customFrame=null,customListener=null,customTimer=null,customWorld=null,customPhase=[0,1],customInstance=0;
function worldProgress(p){return customPhase[0]+(customPhase[1]-customPhase[0])*Math.max(0,Math.min(1,p));}
function setCustomPhase(step){customPhase=step.shared_world3d&&Array.isArray(step.phase3d)?step.phase3d:[0,1];scene3d.dataset.phaseStart=String(customPhase[0]);scene3d.dataset.phaseEnd=String(customPhase[1]);}
function sendCustomProgress(p){customFrame?.contentWindow?.postMessage({channel:'declic-custom3d',kind:'progress',progress:worldProgress(p)},'*');}
function clearCustom3D(){clearTimeout(customTimer);if(customListener)window.removeEventListener('message',customListener);customListener=null;customFrame?.remove();customFrame=null;customWorld=null;customPhase=[0,1];delete scene3d.dataset.phaseStart;delete scene3d.dataset.phaseEnd;delete scene3d.dataset.worldInstance;delete scene3d.dataset.ready;delete scene3d.dataset.customError;delete scene3d.dataset.renderedProgress;delete scene3d.dataset.frameCount;}
function hide3D(){by('studio-component-guide').hidden=true;by('studio-component-list').replaceChildren();render3dEpoch++;clearCustom3D();window.Declic3D?.clear();scene3d.hidden=true;svg.style.display='';}
function showCustom3D(step){if(step.shared_world3d&&customFrame&&customWorld===step.code3d&&scene3d.dataset.ready==='true'&&!scene3d.dataset.customError){setCustomPhase(step);latest3dProgress=ui.playing?0:1;sendCustomProgress(latest3dProgress);return;}const rev=++render3dEpoch;clearCustom3D();setCustomPhase(step);customWorld=step.shared_world3d?step.code3d:null;scene3d.dataset.worldInstance=String(++customInstance);window.Declic3D?.clear();scene3d.replaceChildren();scene3d.hidden=false;svg.style.display='none';latest3dProgress=ui.playing?0:1;const frame=document.createElement('iframe');customFrame=frame;frame.setAttribute('sandbox','allow-scripts');frame.referrerPolicy='no-referrer';frame.title='Experimental isolated custom 3D';frame.style.cssText='width:100%;height:100%;border:0;display:block';const fail=message=>{if(rev!==render3dEpoch)return;clearTimeout(customTimer);scene3d.dataset.customError=message;delete scene3d.dataset.ready;by('studio-status').textContent='Custom 3D: '+message;};customListener=e=>{if(rev!==render3dEpoch||e.source!==frame.contentWindow||e.origin!=='null'||e.data?.channel!=='declic-custom3d')return;const d=e.data;if(d.kind==='loaded'){clearTimeout(customTimer);customTimer=setTimeout(()=>fail('Renderer did not respond'),9000);frame.contentWindow.postMessage({channel:'declic-custom3d',kind:'init',code:step.code3d,lang:state.language,progress:worldProgress(latest3dProgress)},'*');}else if(d.kind==='rendered'){clearTimeout(customTimer);scene3d.dataset.ready='true';scene3d.dataset.camera=Array.isArray(d.camera)?d.camera.join(','):'';if(Number.isFinite(d.progress)){scene3d.dataset.renderedWorldProgress=String(d.progress);scene3d.dataset.renderedProgress=String(Math.max(0,Math.min(1,(d.progress-customPhase[0])/Math.max(.0001,customPhase[1]-customPhase[0]))));}scene3d.dataset.frameCount=String((Number(scene3d.dataset.frameCount)||0)+1);}else if(d.kind==='error')fail(String(d.message).slice(0,240));};window.addEventListener('message',customListener);customTimer=setTimeout(()=>fail('Sandbox unavailable'),9000);frame.src='/studio3d-sandbox';scene3d.append(frame);}
let referenceCatalogue=[];
async function refreshReferences(){
 try{const rows=await api('/api/reference-models');referenceCatalogue=rows;const select=by('studio-reference-model');const old=select.value;select.replaceChildren(...rows.map(r=>new Option(r.label,r.id)));if(rows.some(r=>r.id===old))select.value=old;by('studio-reference-controls').hidden=!rows.length;}catch{by('studio-reference-controls').hidden=true;}
}
function openReference(row,lookup=null,keepTurn=false){
 if(!row)return;
 if(!keepTurn)interrupt();else stop();activeExperimentScene=null;pendingExperiment=null;experimentFollowup='';lessonScope=null;ui.index=0;
 ui.steps=row.native_pdf&&row.lesson_steps?.length?row.lesson_steps.map(s=>({...s,scene:'reference3d',reference:row,formula:row.external_static?'Static source geometry':'Recorded source solver states'})):[{scene:'reference3d',reference:row,title:row.label,narration:row.scope,formula:row.animated?'Recorded source solver states':'Static reference geometry'}];
 if(row.native_pdf)ui.lessonLang=row.lesson_lang||state.language;
 by('studio-mode').textContent=row.native_authored?'Native MuJoCo · experimental':lookup?'PDF reference match · experimental':'Reference · experimental';by('studio-sources').replaceChildren();const link=document.createElement('a');link.href=row.source_url;link.target='_blank';link.rel='noopener noreferrer';link.textContent='Original reference source';by('studio-sources').append(link);if(lookup){const p=document.createElement('p');p.textContent='PDF identity evidence: '+lookup.candidates[0].evidence.map(e=>e.phrase+' (p. '+e.page+')').join('; ');by('studio-sources').append(p);}render();
 const guide=by('studio-component-guide'),list=by('studio-component-list');list.replaceChildren();guide.hidden=!row.components?.length;guide.open=false;
 for(const part of row.components||[]){const p=document.createElement('p'),name=document.createElement('strong');name.textContent=part.name+': ';p.append(name,document.createTextNode(part.function));list.append(p);}
 for(const e of row.source_evidence||[]){const p=document.createElement('p');p.textContent='PDF p. '+e.page+': '+e.quote;by('studio-sources').append(p);}
}
by('studio-solver-author').onclick=async()=>{
 const did=by('studio-document').value,q=by('studio-question').value.trim();if(!did||!q||!by('studio-consent').checked){by('studio-solver-status').textContent='Select PDF, enter a question and enable external AI consent';return;}
 interrupt();const turn=ui.turn,btn=by('studio-solver-author');btn.disabled=true;by('studio-solver-status').textContent='Authoring simulation…';
 try{const result=await api('/api/solver-author',{method:'POST',body:JSON.stringify({document_id:did,question:q,consent_external:true})});if(turn!==ui.turn||did!==by('studio-document').value)return;if(result.status!=='generated'){by('studio-solver-status').textContent=result.reason;return;}openReference(result.descriptor);if(settings.open)settings.close();by('studio-mode').textContent='AI-authored solver · experimental';by('studio-solver-status').textContent='Generated using '+result.solver+'; source pages '+result.source_pages.join(', ');}catch(e){by('studio-solver-status').textContent=e.message;}finally{btn.disabled=false;}
};
by('studio-reference-open').onclick=()=>{const row=referenceCatalogue.find(r=>r.id===by('studio-reference-model').value);if(row){openReference(row);if(settings.open)settings.close();}};
by('studio-reference-find').onclick=async()=>{
 const did=by('studio-document').value;if(!did){by('studio-reference-status').textContent='Select a PDF first';return;}
 const btn=by('studio-reference-find');interrupt();const turn=ui.turn;btn.disabled=true;by('studio-reference-status').textContent='Searching local references from PDF text…';
 try{const result=await api('/api/reference-models/lookup',{method:'POST',body:JSON.stringify({document_id:did,question:by('studio-question').value})});if(turn!==ui.turn||did!==by('studio-document').value)return;
 by('studio-reference-controls').dataset.lookupStatus=result.status;
 if(!result.selected){hide3D();ui.steps=[];ui.index=0;by('studio-play').disabled=true;by('studio-title').textContent='No supported reference';by('studio-caption').textContent=result.scope;by('studio-sources').replaceChildren();by('studio-reference-status').textContent='No supported reference. Use original construction instead.';return;}
 by('studio-reference-model').value=result.selected.id;openReference(result.selected,result);if(settings.open)settings.close();
 }catch(e){by('studio-reference-status').textContent=e.message;}finally{btn.disabled=false;}
};
let referenceLoad=Promise.resolve(),lastDirectedStep=null;
function showReference3D(step){
 const applyStep=()=>{
  progressBoard(0);
  if(step.visual_action&&lastDirectedStep!==step){
   lastDirectedStep=step;
   if(step.visual_status==='unavailable')by('studio-status').textContent='Requested visual detail is absent from the source model.';
   else{
    window.Declic3D?.referenceAnnotations?.(step.visual_labels||[],step.visual_action==='restore',false);
    window.Declic3D?.referenceWorkspace?.(step.visual_action,step.view_geoms||[],{smooth:true,phaseRange:step.phase_range,isolateSection:step.isolate_section===true,isolateView:step.isolate_view===true,sectionView:step.section_view});
   }
  }
  window.Declic3D?.referenceLabels?.(step.label_geoms??null);
 };
 if(step.reference.native_pdf&&scene3d.dataset.ready==='true'&&scene3d.dataset.referenceModel===step.reference.id){applyStep();referenceLoad=Promise.resolve();return;}
 lastDirectedStep=null;const rev=++render3dEpoch;clearCustom3D();window.Declic3D?.clear();scene3d.replaceChildren();scene3d.hidden=false;svg.style.display='none';latest3dProgress=0;
 by('studio-reference-status').textContent='Loading local model…';
 if(!loader3d)loader3d=new Promise((ok,fail)=>{const script=document.createElement('script');script.src='/static/studio3d.bundle.js';script.onload=ok;script.onerror=()=>fail(Error('3D bundle unavailable'));document.head.append(script);});
 const base=(step.reference.native_pdf?'/api/pdf-reference-lesson/':step.reference.generated?'/api/solver-author/':'/api/reference-models/')+encodeURIComponent(step.reference.id);
 referenceLoad=Promise.all([loader3d,api(base+'/model').then(r=>r.arrayBuffer()),api(base+'/track')]).then(async([_,buffer,track])=>{
  if(rev!==render3dEpoch)return;await window.Declic3D.showReference(scene3d,buffer,track,step.reference,0);
  if(rev===render3dEpoch){by('studio-reference-status').textContent='Local reference ready';by('studio-play').disabled=!step.reference.animated&&!step.reference.lesson_steps?.length;applyStep();}
 }).catch(e=>{if(rev===render3dEpoch){hide3D();by('studio-reference-status').textContent=String(e.message||e);}});
}
function show3D(step){const rev=++render3dEpoch;clearCustom3D();window.Declic3D?.clear();scene3d.replaceChildren();scene3d.hidden=false;svg.style.display='none';latest3dProgress=ui.playing?0:1;if(!loader3d)loader3d=new Promise((ok,fail)=>{const script=document.createElement('script');script.src='/static/studio3d.bundle.js';script.onload=ok;script.onerror=()=>fail(new Error('3D bundle not installed. Build frontend3d first.'));document.head.append(script)});loader3d.then(()=>{if(rev===render3dEpoch)window.Declic3D.show(scene3d,step.objects3d,latest3dProgress)}).catch(e=>{if(rev===render3dEpoch){loader3d=null;hide3D();svg.replaceChildren();by('studio-status').textContent=e.message;}});}

const NS='http://www.w3.org/2000/svg';
const sourceDoc=by('studio-document'),sourcePage=by('studio-source-page'),deepContext=by('studio-deep-context'),pageImages=by('studio-page-images');
const visualMode=by('studio-visual-mode'),visualInspect=by('studio-visual-inspect'),visualReport=by('studio-visual-report');
let lessonScope=null,previewURL=null,visualRevision=0;
function clearVisual(){visualRevision++;visualReport.textContent='';by('studio-vision-preview').hidden=true;by('studio-vision-details').hidden=true;by('studio-vision-raw').textContent='';by('studio-vision-overlay').replaceChildren();if(previewURL){URL.revokeObjectURL(previewURL);previewURL=null;}}
async function showVisualPreview(result,scope,rev){
 const e=result.evidence.local_visual_evidence;const target=by('studio-vision-overlay');
 const response=await api('/api/documents/'+encodeURIComponent(scope.document_id)+'/pages/'+(scope.source_page??0)+'/image?scale=1.4');const blob=await response.blob();
 if(rev!==visualRevision)return;
 let size=e?.size_pt;
 if(!size){const bitmap=await createImageBitmap(blob);size=[bitmap.width,bitmap.height];bitmap.close();if(rev!==visualRevision)return;}
 if(previewURL)URL.revokeObjectURL(previewURL);previewURL=URL.createObjectURL(blob);
 target.setAttribute('viewBox','0 0 '+size.join(' '));target.replaceChildren();
 const add=(tag,attrs)=>{const n=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));target.append(n);return n;};
 add('image',{href:previewURL,x:0,y:0,width:size[0],height:size[1]});
 if(e){for(const l of e.native_lines||[])add('line',{x1:l.a[0],y1:l.a[1],x2:l.b[0],y2:l.b[1],stroke:'#2563eb','stroke-width':2,'stroke-opacity':.85});for(const l of e.raster_lines||[])add('line',{x1:l.a[0],y1:l.a[1],x2:l.b[0],y2:l.b[1],stroke:'#f97316','stroke-width':1.2,'stroke-dasharray':'4 3'});for(const p of e.intersections||[])add('circle',{cx:p[0],cy:p[1],r:3,fill:'#16a34a'});}
 by('studio-vision-caption').textContent=e?'Original PDF · blue: native lines · orange: raster detections · green: intersections. Observed geometry, not semantic classification.':'Original PDF page supplied for vision analysis';
 by('studio-vision-preview').hidden=false;
 by('studio-vision-raw').textContent=e?JSON.stringify(e,null,2):'';
 by('studio-vision-details').hidden=!e;
}
function visualSummary(v){if(!v)return '';const l=v.local,c=v.cloud;return [v.requested_mode+' → '+(v.used||[]).join(' + '),l?'PyMuPDF: '+l.vector_paths+' vector paths · OpenCV: '+l.opencv_status+' · '+l.raster_lines+' lines · '+l.contours+' contours · OCR: '+l.ocr_status+' · '+l.intersections+' intersections':'',c?'Vision: '+c.provider+' / '+c.model+' · page '+c.page+(c.cached?' · reused page analysis':' · fresh API response'):'',v.cloud_reason||'',v.notice||''].filter(Boolean).join('\n');}
visualInspect.onclick=async()=>{const scope=selectedScope();if(!scope.document_id)return;clearVisual();const rev=visualRevision;visualInspect.disabled=true;visualReport.textContent='Inspecting…';try{const result=await api('/api/studio/visual-inspect',{method:'POST',body:JSON.stringify({...scope,page:scope.source_page??0,question:by('studio-question').value||'Describe this page visual features',fresh:scope.visual_mode==='cloud',gemini_model:selectedGemini(),consent_external:by('studio-consent').checked,ai_mode:state.aiMode||'hybrid'})});if(rev!==visualRevision)return;visualReport.textContent=visualSummary(result.visual)+'\n'+(result.evidence.visual_description||'');await showVisualPreview(result,scope,rev);}catch(e){if(rev===visualRevision)visualReport.textContent=e.message;}finally{if(rev===visualRevision)visualInspect.disabled=!sourceDoc.value;}};
visualMode.onchange=()=>{clearVisual();visualInspect.disabled=!sourceDoc.value;};
function refreshSourcePages(){
 const prev=sourcePage.value,doc=state.documents.find(d=>d.id===sourceDoc.value);
 sourcePage.replaceChildren(new Option(say('Automatique','Automatic'),''));
 if(doc)for(let i=0;i<doc.page_count;i++)sourcePage.add(new Option(say('Page ','Page ')+(i+1),String(i)));
 if([...sourcePage.options].some(x=>x.value===prev))sourcePage.value=prev;
 sourcePage.disabled=!doc;by('studio-auto-context').disabled=!doc;deepContext.disabled=!doc;pageImages.disabled=!doc;visualMode.disabled=!doc;visualInspect.disabled=!doc;
 if(!doc){deepContext.checked=false;pageImages.checked=false}
}
function refreshStudioDocuments(){
 const prev=sourceDoc.value;
 sourceDoc.replaceChildren(new Option(say('Tous les PDF','All library PDFs'),''));
 for(const d of state.documents)sourceDoc.add(new Option(d.title+' · '+d.page_count+' '+say('pages','pages'),d.id));
 if([...sourceDoc.options].some(x=>x.value===prev))sourceDoc.value=prev;
 refreshSourcePages();updateSettingsSummary();
}
window.DeclicStudioDocuments={refresh:refreshStudioDocuments};
deepContext.addEventListener('change',()=>{by('studio-auto-context').checked=false;});
function selectedScope(){return {document_id:sourceDoc.value||null,source_page:sourcePage.value===''?null:Number(sourcePage.value),deep_context:deepContext.checked&&!deepContext.disabled,automatic_context:by('studio-auto-context').checked&&!deepContext.disabled,page_images:pageImages.checked&&!pageImages.disabled,visual_mode:sourceDoc.value?visualMode.value:null};}
function describeRetrieval(result){
 const r=result.retrieval;if(!r)return;if(r.visual)visualReport.textContent=visualSummary(r.visual);
 const pages=r.source_pages||[],labels=pages.map(x=>x.page);
 const vision=(r.page_images||[]).map(x=>x.provider+' / '+x.model+' · p. '+x.page).join(', ');
 const extra=r.additional_context?(r.additional_context.pages.length?r.additional_context.pages.join(', '):say('aucune nécessaire','none needed')):say('non disponible','not requested or unavailable');
 by('studio-retrieval-status').textContent=(r.semantic_model?say('Recherche hybride','Hybrid semantic + keyword search'):say('Recherche par mots-clés','Keyword retrieval'))+' · '+say('Pages ','Pages ')+labels.join(', ')+' · '+(r.context_characters||0)+' chars · '+say('Contexte supplémentaire : ','Additional context: ')+extra+(vision?' · '+say('Vision réelle : ','Actual page vision: ')+vision:r.image_notice?' · '+r.image_notice:'');
}
sourceDoc.onchange=()=>{clearVisual();sourcePage.value='';refreshSourcePages();lessonScope=null;by('studio-clear').click();by('studio-retrieval-status').textContent='';};
sourcePage.onchange=()=>{clearVisual();visualInspect.disabled=!sourceDoc.value;lessonScope=null;by('studio-clear').click();by('studio-retrieval-status').textContent='';};
function shape(name,attrs={},text){const x=document.createElementNS(NS,name);Object.entries(attrs).forEach(([k,v])=>x.setAttribute(k,String(v)));if(text!==undefined)x.textContent=text;svg.appendChild(x);return x;}
function line(x1,y1,x2,y2,color='#73819b',width=2,dash=''){return shape('line',{x1,y1,x2,y2,stroke:color,'stroke-width':width,'stroke-dasharray':dash,'stroke-linecap':'round'});}
function text(x,y,content,color='#24314b',size=15){return shape('text',{x,y,fill:color,'font-size':size,'font-weight':600,'text-anchor':'middle'},content);}
function arrow(x,y1,y2,color,label){line(x,y1,x,y2,color,3);const d=y2>y1?1:-1;shape('path',{d:'M '+(x-6)+' '+(y2-d*9)+' L '+x+' '+y2+' L '+(x+6)+' '+(y2-d*9),fill:'none',stroke:color,'stroke-width':3});if(label)text(x,y1+(d===1?-9:19),label,color,13);}
function draw(scene='load'){
 svg.replaceChildren();if(scene==='unavailable'){text(300,135,say('Leçon générative indisponible','Generated lesson unavailable'),'#24314b',21);text(300,175,say('Réessaie ou utilise le guide RDM2','Retry or use the RDM2 guide'),'#687995',15);return;}const left=70,right=530,y=184,mid=300,p=185;
 text(300,28,say('EXEMPLE ILLUSTRATIF · RDM2','ILLUSTRATIVE EXAMPLE · RDM2'),'#687995',12);
 line(left,y,right,y,'#253955',10);
 for(const x of [left,right]){shape('path',{d:'M '+x+' '+(y+7)+' l -17 25 h 34 z',fill:'#d2daeb',stroke:'#71829e'});line(x-22,y+35,x+22,y+35);}
 text(left,y+58,'A');text(right,y+58,'B');
 line(left,275,right,275,'#a1adc1',1);line(left,269,left,281);line(right,269,right,281);text(mid,297,'L = 8 m');
 if(scene==='distributed'||scene==='balance'||scene==='moment'){
   for(let x=85;x<=515;x+=43)arrow(x,78,148,'#8096bd','');
   line(85,78,515,78,'#8096bd',2);text(mid,64,'q = 2 kN/m','#526f9f',13);
 }
 if(scene==='distributed'){
   const a=shape('g',{class:'studio-enter'});const l=arrow(mid,105,179,'#6358dc','');text(mid,98,'Q = q × L','#6358dc',16);
   line(mid,185,mid,265,'#6358dc',1,'4 5');
 }else{
   arrow(p,104,177,'#e16c50','P = 12 kN');
 }
 if(scene==='load'||scene==='moment'||scene==='compare'){
   line(left,252,p,252,'#6358dc',3);line(left,245,left,259,'#6358dc');line(p,245,p,259,'#6358dc');text((left+p)/2,244,'a','#6358dc',16);
 }
 if(scene==='moment'){shape('circle',{cx:left,cy:y,r:17,fill:'none',stroke:'#6358dc','stroke-width':4,class:'studio-pulse'});text(130,145,say('Pivot A','Pivot A'),'#6358dc',13);}
 if(scene==='balance'){arrow(left,171,108,'#16866f','');arrow(right,171,108,'#16866f','');text(left,100,'RA','#16866f');text(right,100,'RB','#16866f');}
 if(scene==='compare'){const g=shape('g',{});const a=shape('path',{d:'M 185 115 V 176 M 179 165 L 185 176 L 191 165',stroke:'#6358dc','stroke-width':3,fill:'none',opacity:.8});const anim=document.createElementNS(NS,'animateTransform');anim.setAttribute('attributeName','transform');anim.setAttribute('type','translate');anim.setAttribute('values','0 0;230 0;0 0');anim.setAttribute('dur','5s');anim.setAttribute('repeatCount','indefinite');if(!matchMedia('(prefers-reduced-motion: reduce)').matches)a.appendChild(anim);line(p,91,415,91,'#6358dc',2,'6 5');text(mid,79,say('Même force, position différente','Same force, different position'),'#6358dc',13);}
 if(scene==='check')text(mid,113,say('Quelle équation choisir ?','Which equation would you choose?'),'#6358dc',19);
}
const palette={ink:'#24314b',blue:'#4775c9',purple:'#6358dc',green:'#16866f',orange:'#e16c50',muted:'#8194ad',red:'#c33b50',cyan:'#15a7bd',gold:'#d4a12d',pink:'#cc5897'};
let boardTimers=[],boardReveals=[],voiceAudio=null,voiceUrl=null,boardRAF=0;
function animateAudio3D(audio,active){cancelAnimationFrame(boardRAF);let last=0;const tick=now=>{if(!active()||voiceAudio!==audio||audio.ended)return;if(!audio.paused&&Number.isFinite(audio.duration)&&audio.duration>0&&now-last>=1000/30){last=now;progressBoard(audio.currentTime/audio.duration);}boardRAF=requestAnimationFrame(tick);};boardRAF=requestAnimationFrame(tick);}
const narrationCache=new Map();
function releaseAudio(){if(voiceAudio){voiceAudio.pause();voiceAudio.removeAttribute('src');voiceAudio=null;}if(voiceUrl){URL.revokeObjectURL(voiceUrl);voiceUrl=null;}}
function progressBoard(p){if(!scene3d.hidden){const range=ui.steps[ui.index]?.phase_range;if(range)p=range[0]+Math.max(0,Math.min(1,p))*(range[1]-range[0]);latest3dProgress=p;if(customFrame)sendCustomProgress(p);else window.Declic3D?.progress(p);}for(const item of boardReveals){if(!item.done&&p>=item.at){item.done=true;item.reveal();}}}
function finishBoard(){progressBoard(1);}
function timedBoard(duration){clearBoardTimers();const start=performance.now();const tick=()=>{const p=Math.min(1,(performance.now()-start)/duration);progressBoard(p);if(p<1)boardTimers.push(setTimeout(tick,60));};tick();}
function clearBoardTimers(){boardTimers.forEach(clearTimeout);boardTimers=[];cancelAnimationFrame(boardRAF);boardRAF=0;}
// Place each label using measured SVG font bounds, not character estimates alone.
function arrangeLabels(labels){
 const occupied=[];
 const intersects=(a,b)=>a.x<b.x+b.width+5&&a.x+a.width+5>b.x&&a.y<b.y+b.height+5&&a.y+a.height+5>b.y;
 for(const {node,group,object} of labels){
  const base=node.getBBox();
  const moves=[[0,0]];
  for(const r of [12,24,38,54,72,96,120])for(const [dx,dy] of [[0,-r],[0,r],[-r,0],[r,0],[-r,-r],[r,-r],[-r,r],[r,r]])moves.push([dx,dy]);
  const options=moves.map(([dx,dy])=>{
   const x=Math.max(8,Math.min(592-base.width,base.x+dx)),y=Math.max(8,Math.min(322-base.height,base.y+dy));
   const box={x,y,width:base.width,height:base.height};
   return {box,dx:x-base.x,dy:y-base.y,cost:(x-base.x)**2+(y-base.y)**2};
  }).sort((a,b)=>a.cost-b.cost);
  const selected=options.find(c=>!occupied.some(b=>intersects(c.box,b)))||options[0];
  node.setAttribute('transform','translate('+selected.dx+' '+selected.dy+')');
  node.setAttribute('paint-order','stroke fill');
  node.setAttribute('stroke','#f8faff');node.setAttribute('stroke-width','3');node.setAttribute('stroke-linejoin','round');
  group.dataset.labelCollision=String(occupied.some(b=>intersects(selected.box,b)));
  occupied.push(selected.box);
 }
}
function drawGenerated(step,animate=false){
 clearBoardTimers();boardReveals=[];svg.replaceChildren();
 const duration=Math.max(3500,step.narration.length*55);
 const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
 const labels=[];
 for(const o of step.objects){
  const color=palette[o.color]||palette.ink;
  const g=shape('g',{'data-generated':o.kind});let n;
  const attrs={stroke:color,'stroke-width':o.width||3,'stroke-linecap':'round','stroke-linejoin':'round',fill:o.fill?color:'none','fill-opacity':o.fill||0};
  function child(tag,a,txt){const e=document.createElementNS(NS,tag);Object.entries(a).forEach(([k,v])=>e.setAttribute(k,String(v)));if(txt!==undefined)e.textContent=txt;g.appendChild(e);return e;}
  if(o.kind==='line'||o.kind==='arrow'){n=child('line',{...attrs,x1:o.x,y1:o.y,x2:o.x2,y2:o.y2});if(o.kind==='arrow'){const a=Math.atan2(o.y2-o.y,o.x2-o.x);child('polyline',{...attrs,points:[[o.x2-10*Math.cos(a-.5),o.y2-10*Math.sin(a-.5)],[o.x2,o.y2],[o.x2-10*Math.cos(a+.5),o.y2-10*Math.sin(a+.5)]].map(p=>p.join(',')).join(' ')});}}
  else if(o.kind==='rect')n=child('rect',{...attrs,x:o.x,y:o.y,width:o.w,height:o.h,rx:4});
  else if(o.kind==='circle')n=child('circle',{...attrs,cx:o.x,cy:o.y,r:o.r});
  else if(o.kind==='ellipse')n=child('ellipse',{...attrs,cx:o.x,cy:o.y,rx:o.rx,ry:o.ry});
  else if(o.kind==='polyline'||o.kind==='polygon')n=child(o.kind,{...attrs,points:o.points.map(p=>p.join(',')).join(' ')});
  else if(o.kind==='curve'){let d='M '+o.points[0].join(' ');for(let i=1;i<o.points.length-1;i++){const a=o.points[i],b=o.points[i+1];d+=' Q '+a.join(' ')+' '+((a[0]+b[0])/2)+' '+((a[1]+b[1])/2);}d+=' L '+o.points[o.points.length-1].join(' ');n=child('path',{...attrs,d});}
  else if(o.kind==='text'){const font=o.size||18,maxChars=Math.max(10,Math.floor(340/(font*.58)));const words=o.text.split(/\s+/);const rows=[];let row='';for(const word of words){if(row&&(row+' '+word).length>maxChars){rows.push(row);row=word;}else row+=(row?' ':'')+word;}if(row)rows.push(row);const w=Math.min(565,Math.max(...rows.map(r=>r.length))*font*.58);const x=Math.max(15+w/2,Math.min(585-w/2,o.x));const y=Math.max(font+5,Math.min(315-(rows.length-1)*font*1.15,o.y));n=child('text',{x,y,fill:color,'font-size':font,'font-weight':600,'text-anchor':'middle'});rows.forEach((r,i)=>{const t=document.createElementNS(NS,'tspan');t.setAttribute('x',String(x));t.setAttribute('dy',i?String(font*1.15):'0');t.textContent=r;n.appendChild(t);});}
  if(o.kind==='text')labels.push({node:n,group:g,object:o});
  const reveal=()=>{g.style.opacity='1';svg.dispatchEvent(new CustomEvent('studio:reveal',{detail:{at:o.at,audioTime:voiceAudio?.currentTime??null,kind:o.kind}}));if(reduced||!animate)return;
   if(o.motion==='draw'&&n&&typeof n.getTotalLength==='function'){const len=n.getTotalLength();if(len>0){n.animate([{strokeDasharray:String(len),strokeDashoffset:len},{strokeDasharray:String(len),strokeDashoffset:0}],{duration:(o.duration||1)*1000,fill:'forwards'});}}
   else if(o.motion==='move')g.animate([{transform:'translate(0px,0px)'},{transform:'translate('+o.dx+'px,'+o.dy+'px)'}],{duration:(o.duration||1.8)*1000,fill:'forwards',easing:'ease-in-out'});
   else if(o.motion==='grow'||o.motion==='rotate'){g.style.transformBox='fill-box';g.style.transformOrigin='center';const from=o.motion==='grow'?'scale(.05)':'rotate(0deg)';const to=o.motion==='grow'?'scale(1)':'rotate('+o.angle+'deg)';g.animate([{transform:from},{transform:to}],{duration:(o.duration||1)*1000,fill:'forwards',easing:'ease-out'});}
   else if(o.motion==='pulse')g.animate([{opacity:1},{opacity:.3},{opacity:1}],{duration:1000,iterations:3});
   else if(o.motion==='fade'||o.motion==='draw')g.animate([{opacity:0},{opacity:1}],{duration:550});
  };
  if(animate&&!reduced){g.style.opacity='0';boardReveals.push({at:o.at,done:false,reveal});}else reveal();
 }
 arrangeLabels(labels);
 if(!animate)progressBoard(0);
}

function add(role,content){const node=document.createElement('div');node.className='studio-message '+role;node.textContent=content;by('studio-chatlog').appendChild(node);by('studio-chatlog').scrollTop=by('studio-chatlog').scrollHeight;}
function stop(){if(ui.audioRequest){ui.audioRequest.abort();ui.audioRequest=null;}svg.dataset.audio='stopped';releaseAudio();clearBoardTimers();svg.getAnimations({subtree:true}).forEach(a=>a.cancel());ui.epoch++;ui.playing=false;clearTimeout(ui.timer);if('speechSynthesis'in window)window.speechSynthesis.cancel();by('studio-play').textContent='▶ Play';}
function prettyFormula(value){
 let s=String(value||'—').replace(/\\(?:text|mathrm|mathbf)\{([^{}]*)\}/g,'$1');
 for(let i=0;i<6;i++){const next=s.replace(/\\frac\{([^{}]+)\}\{([^{}]+)\}/g,(_,a,b)=>'('+a+') / ('+b+')');if(next===s)break;s=next;}
 return s.replace(/\\(?:cdot|times)\b/g,' × ').replace(/\\div\b/g,' ÷ ').replace(/\\sqrt\{([^{}]*)\}/g,'√($1)').replace(/\\(?:left|right)\b/g,'').replace(/\^\{?2\}?/g,'²').replace(/\^\{?3\}?/g,'³').replace(/\\,/g,' ').replace(/\\(?:[()[\]])/g,'').replace(/\$/g,'').replace(/\s+/g,' ').trim();
}
function render(){const s=ui.steps[ui.index];if(!s)return;svg.setAttribute('role','img');svg.setAttribute('aria-label',s.title+'. '+s.narration);if(s.scene==='reference3d'&&!activeExperimentScene){clearBoardTimers();boardReveals=[];showReference3D(s);}else if(s.scene==='custom3d'&&s.code3d&&!activeExperimentScene){clearBoardTimers();boardReveals=[];showCustom3D(s);}else if(s.scene==='generated3d'&&s.objects3d?.length&&!activeExperimentScene){clearBoardTimers();boardReveals=[];show3D(s);}else{hide3D();}if((s.scene==='generated3d'||s.scene==='custom3d'||s.scene==='reference3d')&&!activeExperimentScene){}else if(activeExperimentScene){clearBoardTimers();boardReveals=[];DeclicSimulation.paint(svg,activeExperimentScene);svg.dataset.snapshot='experiment';}else{delete svg.dataset.snapshot;svg.setAttribute('viewBox','0 0 600 330');if(s.scene==='generated')drawGenerated(s,ui.playing);else draw(s.scene);}by('studio-title').textContent=s.title;by('studio-formula').textContent=prettyFormula(s.formula);by('studio-caption').textContent=s.narration;by('studio-count').textContent=(ui.index+1)+' / '+ui.steps.length;by('studio-prev').disabled=ui.index===0;by('studio-next').disabled=ui.index===ui.steps.length-1;by('studio-play').disabled=false;by('studio-steps').replaceChildren(...ui.steps.map((x,i)=>{const b=document.createElement('button');b.type='button';b.className=i===ui.index?'active':'';b.setAttribute('aria-label',x.title);b.setAttribute('aria-current',i===ui.index?'step':'false');b.onclick=()=>{stop();ui.index=i;render();};return b;}));}
function play(){
 if(!ui.steps.length)return;
 if(ui.steps[ui.index]?.scene==='reference3d'&&!ui.steps[ui.index].reference.lesson_steps?.length){
  if(!scene3d.dataset.ready||!ui.steps[ui.index].reference.animated)return;
  stop();ui.playing=true;by('studio-play').textContent='■ Stop';const start=performance.now(),epoch=ui.epoch;
  const tick=()=>{if(epoch!==ui.epoch||!ui.playing)return;const p=Math.min(1,(performance.now()-start)/4000);progressBoard(p);if(p<1)boardRAF=requestAnimationFrame(tick);else stop();};tick();return;
 }
 stop();ui.playing=true;const epoch=ui.epoch;by('studio-play').textContent='■ Stop';
 function active(){return epoch===ui.epoch&&ui.playing;}
 function advance(){if(!active())return;svg.dataset.audio='ended';clearTimeout(ui.timer);clearBoardTimers();finishBoard();const remaining=Math.max(0,...svg.getAnimations({subtree:true}).map(a=>Math.max(0,(a.effect?.getComputedTiming().endTime||0)-(a.currentTime||0))).filter(Number.isFinite));ui.timer=setTimeout(()=>{if(!active())return;if(ui.index+1>=ui.steps.length){ui.playing=false;by('studio-play').textContent='▶ Play';return;}ui.index++;run();},Math.max(1200,Math.min(4000,remaining+200)));}
 async function run(){if(!active())return;releaseAudio();render();const s=ui.steps[ui.index],duration=Math.max(3500,s.narration.length*55);
  if(s.scene==='reference3d'){await referenceLoad;if(!active())return;if(!scene3d.dataset.ready){stop();return;}}
  if(by('studio-voice').checked){try{const payload={text:s.narration,lang:ui.lessonLang||state.language,cloud:by('studio-voice-engine').value==='cloud'&&by('studio-consent').checked,consent_external:by('studio-consent').checked,ai_mode:state.aiMode||'hybrid',cues:[...new Set((s.objects3d?.length?s.objects3d:(s.objects||[])).map(o=>o.at))].sort((a,b)=>a-b).slice(0,32)};
const key=JSON.stringify(payload);let saved=narrationCache.get(key);
if(!saved){const controller=new AbortController();ui.audioRequest=controller;const res=await api('/api/studio/audio',{method:'POST',signal:controller.signal,body:JSON.stringify(payload)});if(ui.audioRequest===controller)ui.audioRequest=null;if(!active())return;const backend=res.headers.get('X-Studio-Voice')||'unknown',marks=JSON.parse(res.headers.get('X-Studio-Cues')||'[]'),blob=await res.blob();if(!active())return;saved={backend,marks,blob};if(!payload.cloud||backend==='gemini-neural'||backend==='openrouter-heygen-neural'){if(narrationCache.size>=10)narrationCache.delete(narrationCache.keys().next().value);narrationCache.set(key,saved);}}
if(!active())return;
const {backend,marks,blob}=saved;svg.dataset.voiceBackend=backend;by('studio-voice-status').textContent=backend==='gemini-neural'?'Gemini · cloud':backend==='openrouter-heygen-neural'?'HeyGen · OpenRouter':backend==='piper-neural'?(payload.cloud?say('Piper · secours local','Piper · local fallback'):'Piper · local'):backend;voiceUrl=URL.createObjectURL(blob);const audio=new Audio(voiceUrl);voiceAudio=audio;audio.onplaying=()=>{if(active()){svg.dataset.audio='playing';progressBoard(Math.max(0,audio.currentTime/(audio.duration||1)));if(!scene3d.hidden)animateAudio3D(audio,active);}};audio.ontimeupdate=()=>{if(active()&&scene3d.hidden&&Number.isFinite(audio.duration)&&audio.duration>0)progressBoard(marks.length?Math.max(0,...marks.filter(m=>m.time<=audio.currentTime+.04).map(m=>m.at)):audio.currentTime/audio.duration);};audio.onended=()=>{if(active())advance();};audio.onerror=()=>{if(active()){releaseAudio();timedBoard(duration);ui.timer=setTimeout(advance,duration);}};await audio.play();if(!active())return;svg.dataset.audio='playing';svg.dataset.cueCount=String(marks.length);progressBoard(0);return;}catch{if(!active())return;releaseAudio();}}

  if(by('studio-voice').checked&&'speechSynthesis'in window&&'SpeechSynthesisUtterance'in window){
   const u=new SpeechSynthesisUtterance(s.narration);u.lang=({fr:'fr-FR',en:'en-US',ar:'ar-LB'})[ui.lessonLang||state.language];u.rate=.95;
   svg.dataset.voiceBackend='browser';by('studio-voice-status').textContent=say('Voix du navigateur','Browser voice');let boundary=false,started=false;
   u.onstart=()=>{if(!active())return;started=true;progressBoard(0);ui.timer=setTimeout(()=>{if(active()&&!boundary)timedBoard(duration);},900);};
   u.onboundary=e=>{if(!active())return;if(!boundary){boundary=true;clearBoardTimers();clearTimeout(ui.timer);}progressBoard(e.charIndex/Math.max(1,s.narration.length));};
   u.onend=advance;
   u.onerror=()=>{if(active()){clearTimeout(ui.timer);timedBoard(duration);ui.timer=setTimeout(advance,duration);}};
   window.speechSynthesis.speak(u);
   if(!started)ui.timer=setTimeout(()=>{if(active()&&!started){window.speechSynthesis.cancel();timedBoard(duration);ui.timer=setTimeout(advance,duration);}},2500);
  }else{timedBoard(duration);ui.timer=setTimeout(advance,duration);}
 }run();
}
function interrupt(){const wasBusy=ui.busy;stop();if(wasBusy&&ui.steps.length)render();ui.turn++;if(ui.request)ui.request.abort();ui.request=null;ui.busy=false;by('studio-send').disabled=false;by('studio-status').textContent=say('Interrompu. Pose ta prochaine question.','Interrupted. Ask your next question.');}
const experimentHost=document.createElement('div');
experimentHost.id='studio-experiment-host';
const explanation=document.createElement('div');
explanation.id='studio-explanation';
const studioBoard=svg.closest('.studio-board');
const explanationNodes=Array.from(studioBoard.children);
studioBoard.append(experimentHost,explanation);
explanation.append(...explanationNodes);
let experimentFollowup='',pendingExperiment=null,activeExperimentScene=null;

const experiments=DeclicExperiments.mount({
 host:experimentHost,
 onModeChange:mode=>{explanation.hidden=mode==='experiment';if(mode==='experiment')stop();},
 language:()=>state.language,
 ask:(question,snapshot)=>{experimentFollowup=question;pendingExperiment=snapshot;by('studio-question').value=question;by('studio-question').focus();by('studio-question').scrollIntoView({block:'center',behavior:'smooth'});},
 generate:async(context,signal)=>{const result=await api('/api/studio/experiment',{method:'POST',signal,body:JSON.stringify({...context,...(lessonScope||selectedScope()),page_images:selectedScope().page_images,visual_mode:selectedScope().visual_mode,deep_context:selectedScope().deep_context,automatic_context:selectedScope().automatic_context,challenge_id:state.challenge?.id||null,lang:state.language,gemini_model:selectedGemini(),consent_external:by('studio-consent').checked,ai_mode:state.aiMode||'hybrid'})});if(!signal.aborted)describeRetrieval(result);return result;}
});
async function submitWorkspace(q,reference,scope,mode){
 const snapshot=window.Declic3D.referenceSnapshot();if(!snapshot)return;
 interrupt();const turn=++ui.turn,controller=new AbortController();ui.request=controller;ui.busy=true;by('studio-send').disabled=true;by('studio-status').textContent='Inspecting the current scientific model… Temporary AI service errors will be retried without replacing it.';add('student',q);
 try{
  const r=await api('/api/scientific-workspace',{method:'POST',signal:controller.signal,body:JSON.stringify({document_id:scope.document_id,source_page:scope.source_page,lesson_id:reference.id,phase:snapshot.phase,question:q,consent_external:true,ai_mode:mode,gemini_model:selectedGemini(),lang:state.language,history:ui.history.slice(-8)})});
  if(turn!==ui.turn)return;
  if(r.lesson_id!==reference.id)throw Error('Unexpected source model identity');
  if(r.action==='motion'){
   if(r.revision?.status!=='generated'){by('studio-status').textContent='Motion revision incomplete; original model retained.';add('tutor','The revised motion is incomplete. The original model and lesson are still available.');return;}
   if(r.revision.parent_lesson!==reference.id||r.revision.selected_model!==r.source_model)throw Error('Motion revision changed source identity');
   openReference(r.revision.descriptor,null,true);lessonScope=scope;
   add('tutor',r.revision.descriptor.scope);
   ui.history.push({role:'student',text:q},{role:'tutor',text:r.revision.descriptor.scope.slice(0,1600)});
   by('studio-status').textContent='Same source model · revised native solver motion from source starting state';
   referenceLoad.then(()=>{if(turn===ui.turn&&state.currentView==='studio'&&scene3d.dataset.ready==='true'&&!ui.playing)play();});
  }else{
   let answer=r.narration;
   if(r.action==='retrieve'){
    answer+=' '+r.retrieval_status;
    const links=document.createElement('div');
    for(const c of r.candidates||[]){const a=document.createElement('a');a.href=c.source_url;a.target='_blank';a.rel='noopener noreferrer';a.textContent=c.name+' · '+(c.source||c.id);links.append(a,document.createElement('br'));}
    by('studio-sources').append(links);
    if(!(r.candidates||[]).length)answer+=' No matching candidate found in the searched sources.';
   }
   const at=snapshot.phase/80;
   ui.steps=[{scene:'reference3d',reference,title:r.action==='retrieve'?'Missing scientific detail':'Current model · '+r.action,narration:r.narration,formula:'Source geometry unchanged',phase_range:[at,at],visual_action:r.action==='retrieve'?null:r.action,visual_status:'bound',isolate_section:r.isolate_section===true,isolate_view:r.isolate_view===true,section_view:r.section_view,view_geoms:r.geoms,visual_labels:r.labels||[],label_geoms:r.action==='restore'||r.action==='retrieve'?null:r.geoms}];
   ui.index=0;ui.lessonLang=state.language;render();add('tutor',answer);
   ui.history.push({role:'student',text:q},{role:'tutor',text:answer.slice(0,1600)});
   by('studio-status').textContent='Current source preserved · '+r.action+(r.action==='retrieve'?' · candidate search only':'');
   if(state.currentView==='studio')play();
  }
  ui.history=ui.history.slice(-8);by('studio-question').value='';
 }catch(e){if(turn===ui.turn){by('studio-status').textContent=e.message+' · Current source retained';add('tutor',e.message);}}
 finally{if(turn===ui.turn){ui.request=null;ui.busy=false;by('studio-send').disabled=false;}}
}
async function submitPDFReference(q){
 const scope=selectedScope();if(!scope.document_id||!by('studio-consent').checked){by('studio-status').textContent='Select a PDF and enable external AI consent';return;}
 const mode=state.aiMode||'hybrid';if(!['hybrid','cloud'].includes(mode)){by('studio-status').textContent='Select cloud or hybrid AI mode';return;}
 const current=ui.steps[ui.index]?.reference;
 if(current?.native_pdf&&current.lesson_steps?.length&&current.document_id===scope.document_id&&scene3d.dataset.ready==='true')return submitWorkspace(q,current,scope,mode);
 interrupt();hide3D();ui.steps=[];ui.index=0;by('studio-play').disabled=true;const turn=++ui.turn,controller=new AbortController();ui.request=controller;ui.busy=true;by('studio-send').disabled=true;by('studio-status').textContent='Reading PDF, finding a model and calculating the lesson…';add('student',q);
 try{const r=await api('/api/pdf-reference-lesson',{method:'POST',signal:controller.signal,body:JSON.stringify({document_id:scope.document_id,source_page:scope.source_page,question:q,consent_external:true,ai_mode:mode,gemini_model:selectedGemini(),lang:state.language,history:ui.history.slice(-8)})});if(turn!==ui.turn)return;
 if(!['generated','partial'].includes(r.status)){by('studio-status').textContent=r.reason;add('tutor',r.reason);return;}
 openReference(r.descriptor,null,true);add('tutor',r.descriptor.scope);by('studio-mode').textContent='PDF → scientific model · Gemini';by('studio-status').textContent=r.status==='partial'?(r.external_static?'Reference geometry ready · explanation incomplete. Send the same question again to retry only the explanation.':'Simulation ready · explanation incomplete. Send the same question again to retry only the explanation.'):'Source pages '+r.source_pages.join(', ')+(r.external_static?' · static reference; no simulated motion':' · simulated motion');by('studio-question').value=r.status==='partial'?q:'';lessonScope=scope;if(r.status==='generated'){ui.history.push({role:'student',text:q},{role:'tutor',text:r.descriptor.scope.slice(0,1600)});ui.history=ui.history.slice(-8);if(state.currentView==='studio')referenceLoad.then(()=>{if(turn===ui.turn&&state.currentView==='studio'&&scene3d.dataset.ready==='true'&&!ui.playing)play();});}
 }catch(e){if(turn===ui.turn){by('studio-status').textContent=e.message;add('tutor',e.message);}}finally{if(turn===ui.turn){ui.request=null;ui.busy=false;by('studio-send').disabled=false;}}
}
async function submit(e){e.preventDefault();const q=by('studio-question').value.trim();if(q.length<3)return;if(by('studio-presentation').value==='pdf_reference')return submitPDFReference(q);const keepExperiment=Boolean(experimentFollowup&&q===experimentFollowup&&pendingExperiment);const snapshot=keepExperiment?pendingExperiment:null;const scope=selectedScope();if(keepExperiment&&lessonScope&&scope.document_id===lessonScope.document_id)scope.source_page=lessonScope.source_page;if(ui.busy)interrupt();stop();const turn=++ui.turn;const controller=new AbortController();ui.request=controller;narrationCache.clear();ui.busy=true;by('studio-send').disabled=true;const waiting=state.language==='ar'?'جارٍ إعداد الدرس…':say('Préparation de la leçon…','Preparing your lesson…');by('studio-status').textContent=waiting;if(!keepExperiment){hide3D();svg.replaceChildren();svg.setAttribute('viewBox','0 0 600 330');const message=document.createElementNS('http://www.w3.org/2000/svg','text');message.setAttribute('x','300');message.setAttribute('y','165');message.setAttribute('text-anchor','middle');message.setAttribute('fill','#52637a');message.setAttribute('font-size','19');message.textContent=waiting;svg.append(message);svg.setAttribute('aria-label',waiting);by('studio-title').textContent=waiting;by('studio-caption').textContent='';by('studio-formula').textContent='—';by('studio-play').disabled=true;by('studio-prev').disabled=true;by('studio-next').disabled=true;by('studio-steps').replaceChildren();}add('student',q);by('studio-question').value='';try{const result=await api('/api/studio',{method:'POST',signal:controller.signal,body:JSON.stringify({...scope,question:q,experiment_context:snapshot?JSON.stringify(snapshot.context).slice(0,14000):'',challenge_id:state.challenge?.id||null,lang:state.language,history:ui.history.slice(-8),consent_external:by('studio-consent').checked,ai_mode:state.aiMode||'hybrid',gemini_model:selectedGemini(),generative:by('studio-generative').checked,presentation:by('studio-presentation').value})});if(turn!==ui.turn)return;lessonScope={...scope};if(scope.document_id&&lessonScope.source_page===null&&result.retrieval?.requested_pages?.length)lessonScope.source_page=result.retrieval.requested_pages[0]-1;describeRetrieval(result);activeExperimentScene=snapshot?.scene||null;clearCustom3D();ui.steps=result.steps;ui.index=0;experiments.setLesson(q,result,{preserve:keepExperiment});experimentFollowup='';pendingExperiment=null;ui.lessonLang=state.language;const answer=result.steps.map(x=>x.narration).join('\n\n');add('tutor',answer);ui.history.push({role:'student',text:q},{role:'tutor',text:answer.slice(0,1600)});ui.history=ui.history.slice(-8);by('studio-mode').textContent=result.visual_mode==='custom3d'?'AI · CUSTOM 3D · '+(result.provider||'LIVE').toUpperCase():result.visual_mode==='generated3d'?'AI · 3D · '+(result.provider||'LIVE').toUpperCase():result.visual_mode==='generated'?'AI · '+(result.provider||'GENERATED').toUpperCase():result.mode==='live_ai'?'AI · '+(result.provider||'LIVE').toUpperCase()+(result.visual_mode==='text'?' · TEXT':''):say('Guide local','Local guide');by('studio-status').textContent=result.notice+(result.model?' · Model: '+result.model:'')+(snapshot?' · '+say('Modèle expérimental conservé','Existing experiment snapshot retained'):'')+(result.numerical_checks?.length?say(' · '+result.numerical_checks.length+' contrôle(s) numérique(s), pas une validation complète.',' · '+result.numerical_checks.length+' numerical check(s), not full validation.'):'');if(result.sources.length)renderSourceLinks(by('studio-sources'),result.sources);else by('studio-sources').textContent=say('Aucun extrait pertinent retrouvé.','No relevant course excerpt retrieved.');if(state.currentView==='studio')play();else render();}catch(err){if(turn!==ui.turn)return;if(ui.steps.length)render();by('studio-status').textContent=err.message;if(!by('studio-question').value)by('studio-question').value=q;add('tutor',say('Impossible de charger la leçon. Réessaie.','Unable to load the lesson. Try again.'));}finally{if(turn===ui.turn){ui.request=null;ui.busy=false;by('studio-send').disabled=false;}}}
window.addEventListener('declic:language',()=>{closeDuplex();if(ui.recognition){const r=ui.recognition;ui.recognition=null;r.abort();by('studio-mic').textContent='● Micro';}closeBarge();interrupt();narrationCache.clear();});
window.addEventListener('declic:ai-mode',()=>{if(ui.recognition){const r=ui.recognition;ui.recognition=null;r.abort();by('studio-mic').textContent='● Micro';}closeBarge();interrupt();narrationCache.clear();});
by('studio-form').addEventListener('submit',submit);
by('studio-interrupt').onclick=()=>{if(ui.recognition){const r=ui.recognition;ui.recognition=null;r.abort();by('studio-mic').textContent='● Micro';}interrupt();};
by('studio-play').onclick=()=>ui.playing?stop():play();
by('studio-prev').onclick=()=>{stop();if(ui.index>0)ui.index--;render();};
by('studio-next').onclick=()=>{stop();if(ui.index+1<ui.steps.length)ui.index++;render();};
by('studio-voice').onchange=()=>{if(ui.playing)play();};
by('studio-consent').addEventListener('change',()=>{if(!by('studio-consent').checked){narrationCache.clear();if(ui.playing)play();}});
by('studio-voice-engine').onchange=()=>{if(by('studio-voice-engine').value==='cloud'&&!by('studio-consent').checked){by('studio-voice-engine').value='local';by('studio-voice-status').textContent=say('Autorise l’IA externe pour la voix Gemini.','Enable external AI consent for Gemini speech.');return;}if(ui.playing)play();};
by('studio-clear').onclick=()=>{hide3D();lessonScope=null;by('studio-retrieval-status').textContent='';closeDuplex();interrupt();narrationCache.clear();ui.history=[];ui.steps=[];experimentFollowup='';pendingExperiment=null;activeExperimentScene=null;delete svg.dataset.snapshot;svg.setAttribute('viewBox','0 0 600 330');experiments.clear();ui.index=0;by('studio-chatlog').replaceChildren();by('studio-steps').replaceChildren();by('studio-caption').textContent=say('Pose une question pour démarrer.','Ask a question to begin.');by('studio-title').textContent='RDM2';by('studio-formula').textContent='ΣF = 0';by('studio-count').textContent='0 / 0';by('studio-sources').textContent='';by('studio-mode').textContent='Ready';['studio-prev','studio-next','studio-play'].forEach(id=>by(id).disabled=true);draw();};
document.querySelectorAll('[data-studio-prompt]').forEach(b=>b.onclick=()=>{if(settings.open)settings.close();by('studio-question').value=b.dataset.studioPrompt;requestAnimationFrame(()=>by('studio-question').focus());});
function localMic(overlap=false){
 if(ui.recognition){ui.recognition.stop();return;}
 if(overlap&&!ui.playing){by('studio-status').textContent=say('Lance la narration avant de parler.','Start narration before listening over it.');return;}
 if(!state.speech?.[state.language]){by('studio-status').textContent=say('Installe le modèle Vosk local (voir README).','Install the local Vosk model (see README).');return;}
 if(!overlap)interrupt();else closeBarge();
 let text='',failed=false,interrupted=false;
 const speech=value=>{
  if(ui.recognition!==r)return;
  by('studio-question').value=value;
  // Speech recognition, not RMS alone, determines interruption in this mode.
  if(overlap&&!interrupted&&value.trim().length>=3){
   interrupted=true;interrupt();svg.dataset.spokenInterrupt='true';
   by('studio-status').textContent=say('Interruption vocale reconnue. Continue à parler.','Spoken interruption recognized. Continue speaking.');
  }
 };
 if(overlap)svg.dataset.spokenInterrupt='false';
 const r=makeLocalSpeech({lang:state.language,token:state.token,onReady:()=>{if(ui.recognition!==r)return;by('studio-mic').textContent='■ Stop mic';by('studio-status').textContent=overlap?say('Écoute pendant la narration · casque conseillé','Listening during narration · headset recommended'):say('Écoute locale Vosk…','Local Vosk listening…');},onPartial:speech,onFinal:value=>{text=value;speech(value);},onError:message=>{failed=true;if(ui.recognition===r)by('studio-status').textContent=message;},onEnd:()=>{if(ui.recognition!==r)return;ui.recognition=null;by('studio-mic').textContent='● Micro';if(!failed&&by('studio-auto-send').checked&&state.currentView==='studio'&&text.trim().length>=3)by('studio-form').requestSubmit();}});
 ui.recognition=r;by('studio-mic').textContent='■ Stop mic';r.start();
}
let duplex=null;
function closeDuplex(){const r=duplex;duplex=null;if(r)r.abort();if(ui.recognition===r)ui.recognition=null;by('studio-duplex').textContent=t('Voix continue','Continuous voice','صوت مستمر');by('studio-duplex').setAttribute('aria-pressed','false');by('studio-duplex-status').textContent='';}
function openDuplex(){
 if(duplex){closeDuplex();return}
 if(!state.speech?.[state.language]){by('studio-duplex-status').textContent=t('Installe le modèle Vosk local.','Install the local Vosk speech model.','ثبّت نموذج Vosk المحلي.');return}
 if(ui.recognition){const old=ui.recognition;ui.recognition=null;old.abort()}closeBarge();
 const status=by('studio-duplex-status');let interrupted=false,failed=false;
 function interruptSpeech(value){if((ui.playing||ui.busy)&&!interrupted&&value.trim().split(/\s+/).length>=2){interrupted=true;interrupt();svg.dataset.spokenInterrupt='true';status.textContent=t('Interruption reconnue','Speech interruption recognized','تم التعرف على المقاطعة')}}
 const r=makeLocalSpeech({lang:state.language,token:state.token,continuous:true,onReady:()=>{if(duplex!==r)return;status.textContent=t('Micro ouvert pendant les réponses · casque conseillé','Microphone stays open during replies · headset recommended','الميكروفون يبقى مفتوحًا أثناء الردود · يوصى بسماعات');},onPartial:value=>{if(duplex!==r)return;interruptSpeech(value);if(value.trim())by('studio-question').value=value},onFinal:value=>{if(duplex!==r)return;const q=value.trim();if(q.length>=3){interruptSpeech(q);by('studio-question').value=q;by('studio-form').requestSubmit();}interrupted=false;},onError:message=>{failed=true;if(duplex===r)status.textContent=message},onEnd:()=>{if(duplex!==r)return;duplex=null;if(ui.recognition===r)ui.recognition=null;by('studio-duplex').textContent=t('Voix continue','Continuous voice','صوت مستمر');by('studio-duplex').setAttribute('aria-pressed','false');if(!failed)status.textContent=t('Session terminée · relancer pour continuer','Session ended · restart to continue','انتهت الجلسة · أعد التشغيل للمتابعة');}});
 duplex=r;ui.recognition=r;by('studio-duplex').textContent=t('Arrêter la voix continue','Stop continuous voice','أوقف الصوت المستمر');by('studio-duplex').setAttribute('aria-pressed','true');status.textContent=t('Connexion…','Connecting…','جارٍ الاتصال…');r.start();
}
by('studio-duplex').onclick=openDuplex;
by('studio-overlap').onclick=()=>{if(duplex)closeDuplex();localMic(true)};
by('studio-speech-engine').onchange=()=>{by('studio-speech-engine').dataset.manual='true';closeDuplex();if(ui.recognition){const r=ui.recognition;ui.recognition=null;r.abort();by('studio-mic').textContent='● Micro';}closeBarge();};
by('studio-mic').onclick=()=>{if(duplex){closeDuplex();return}if(state.localOnly||by('studio-speech-engine').value==='vosk'){localMic();return;}const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition;if(!Recognition){by('studio-status').textContent=say('Micro non pris en charge. Utilise le clavier.','Speech recognition unavailable. Use the keyboard.');return;}if(ui.recognition){ui.recognition.stop();return;}interrupt();let finalText='',failed=false;const r=new Recognition();r.lang=({fr:'fr-FR',en:'en-US',ar:'ar-LB'})[state.language];r.interimResults=true;r.continuous=false;ui.recognition=r;r.onstart=()=>{by('studio-mic').textContent='■ Stop mic';by('studio-status').textContent=say('Je t’écoute…','Listening…');};r.onresult=e=>{const results=Array.from(e.results);finalText=results.filter(x=>x.isFinal).map(x=>x[0].transcript).join(' ').slice(0,800);by('studio-question').value=results.map(x=>x[0].transcript).join(' ').slice(0,800);};r.onerror=()=>{failed=true;by('studio-status').textContent=say('Micro indisponible. Vérifie les permissions.','Microphone unavailable. Check permissions.');};r.onend=()=>{if(ui.recognition!==r)return;ui.recognition=null;by('studio-mic').textContent='● Micro';if(!failed&&by('studio-auto-send').checked&&state.currentView==='studio'&&finalText.trim().length>=3){by('studio-question').value=finalText;by('studio-form').requestSubmit();}};try{r.start();}catch{ui.recognition=null;}};
// Experimental acoustic barge-in: local amplitude analysis only. Speech
// recognition itself may use the browser vendor's network service.
let bargeStream=null,bargeContext=null,bargeTimer=null,bargeRevision=0;
const bargeBox=by('studio-barge'),bargeStatus=by('studio-barge-status');
function closeBarge(){
 bargeRevision++;clearInterval(bargeTimer);bargeTimer=null;
 if(bargeStream)bargeStream.getTracks().forEach(t=>t.stop());bargeStream=null;
 if(bargeContext){bargeContext.close().catch(()=>{});bargeContext=null;}
 bargeBox.checked=false;
}
bargeBox.onchange=async()=>{
 if(duplex){bargeBox.checked=false;return}
 if(!bargeBox.checked){closeBarge();bargeStatus.textContent=say('Désactivée','Disabled');return;}
 const rev=++bargeRevision;
 if(!navigator.mediaDevices?.getUserMedia||!(window.AudioContext||window.webkitAudioContext)||((state.localOnly||by('studio-speech-engine').value==='vosk')?!state.speech?.[state.language]:!(window.SpeechRecognition||window.webkitSpeechRecognition))){
  closeBarge();bargeStatus.textContent=say('Non pris en charge sur ce navigateur','Unsupported in this browser');return;
 }
 try{
  const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:false}});
  if(rev!==bargeRevision||!bargeBox.checked||state.currentView!=='studio'){stream.getTracks().forEach(t=>t.stop());return;}
  bargeStream=stream;bargeContext=new (window.AudioContext||window.webkitAudioContext)();
  const source=bargeContext.createMediaStreamSource(stream),analyser=bargeContext.createAnalyser();
  analyser.fftSize=1024;source.connect(analyser);await bargeContext.resume();
  if(rev!==bargeRevision)return;
  const samples=new Float32Array(analyser.fftSize);
  let consecutive=0,noise=.008,quietUntil=performance.now()+1200,voiceStart=0,lastVoice=null;
  bargeStatus.textContent=say('Actif · casque recommandé','Active · headset recommended');
  bargeTimer=setInterval(()=>{
   analyser.getFloatTimeDomainData(samples);let sum=0;for(const x of samples)sum+=x*x;
   const rms=Math.sqrt(sum/samples.length);
   if(!ui.playing||!voiceAudio||voiceAudio.paused){consecutive=0;lastVoice=null;if(!ui.recognition)noise=.98*noise+.02*Math.min(.04,rms);return;}
   if(lastVoice!==voiceAudio){lastVoice=voiceAudio;voiceStart=performance.now();consecutive=0;}
   if(ui.recognition||performance.now()<quietUntil||performance.now()-voiceStart<500){consecutive=0;return;}
   // Sustained acoustic energy, with a more conservative adaptive floor. This is not speech identification.
   consecutive=rms>Math.max(.05,noise*5)?consecutive+1:0;
   if(consecutive>=7){
    consecutive=0;quietUntil=performance.now()+2500;
    // Stop narration immediately; the recognizer captures the next words.
    by('studio-mic').click();
    bargeStatus.textContent=say('Interruption détectée · continue à parler','Interruption detected · continue speaking');
   }
  },60);
 }catch{closeBarge();bargeStatus.textContent=say('Micro non autorisé ou indisponible','Microphone permission denied or unavailable');}
};
document.addEventListener('visibilitychange',()=>{if(document.hidden){closeDuplex();closeBarge();if(ui.recognition){const r=ui.recognition;ui.recognition=null;r.abort();by('studio-mic').textContent='● Micro';}}});
window.addEventListener('declic:view',e=>{if(e.detail==='studio'){refreshStudioDocuments();reloadDocuments().catch(()=>{});refreshReferences();}if(e.detail!=='studio'){experiments.pause();closeDuplex();closeBarge();interrupt();if(ui.recognition){const r=ui.recognition;ui.recognition=null;r.abort();by('studio-mic').textContent='● Micro';}}});
window.addEventListener('pagehide',closeBarge);window.addEventListener('pagehide',closeDuplex);
document.querySelectorAll('[data-view],[data-goto]').forEach(b=>b.addEventListener('click',()=>{if((b.dataset.view||b.dataset.goto)!=='studio'){interrupt();if(ui.recognition){const r=ui.recognition;ui.recognition=null;r.abort();by('studio-mic').textContent='● Micro';}}}));
window.addEventListener('pagehide',interrupt);draw();
})();