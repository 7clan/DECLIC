/* Course Lab: one selected PDF, private experiment notebook and server-calculated trials. */
(()=>{'use strict';
const host=document.getElementById('course-lab-host'),mechanics=document.getElementById('mechanics-workspace');
const math=window.DeclicExperimentMath;
const tr=(en,fr,ar)=>t(fr,en,ar);
const E=(tag,parent,txt,id)=>{const e=document.createElement(tag);if(txt!=null)e.textContent=txt;if(id)e.id=id;parent.append(e);return e};
const button=(parent,txt,id,fn,cls='secondary-btn')=>{const b=E('button',parent,txt,id);b.type='button';b.className=cls;b.onclick=fn;return b};
const option=(s,label,value)=>s.add(new Option(label,value));
let selected='',index=null,current=null,values={},revision=0,request=null,mode='course',dirty=false,scope='',topicText='',error='',motion=null,template=null,physics=null;
function cancel(){revision++;request?.abort();request=null}
function confirmLeave(){return !dirty||window.confirm(tr('Discard unsaved notebook edits?','Abandonner les notes non enregistrées ?','هل تريد تجاهل الملاحظات غير المحفوظة؟'))}
function showMode(next){if(mode!==next&&!confirmLeave())return;dirty=false;mode=next;mechanics.hidden=next!=='mechanics';render()}
async function choose(id){
 if(id===selected&&index)return;
 if(!confirmLeave())return;
 cancel();const rev=revision;selected=id;index=null;current=null;dirty=false;scope='';topicText='';error='';template=null;render();
 if(!id)return;
 try{const data=await api('/api/course-labs/'+encodeURIComponent(id)+'/index');if(rev!==revision)return;index=data;render()}catch(e){if(rev===revision){error=e.message;render()}}
}
async function refresh(id=selected){
 try{await reloadDocuments();if(id&&!state.documents.some(d=>d.id===id)){cancel();selected='';index=null;current=null;dirty=false}
 if(id&&state.documents.some(d=>d.id===id)){if(id!==selected||!index){await choose(id);return}}
 render()}catch(e){error=e.message;render()}
}
async function loadLab(id){if(!confirmLeave())return;cancel();const rev=revision;try{const x=await api('/api/course-labs/'+encodeURIComponent(id));if(rev!==revision)return;current=x;values=DeclicSimulation.initialValues(x.plan);dirty=false;error='';render();document.getElementById('course-lab-workbench')?.scrollIntoView({block:'start'})}catch(e){if(rev===revision){error=e.message;render()}}}
function note(parent,txt){const p=E('p',parent,txt);p.className='muted mini';return p}
function field(parent,label,id,tag='textarea'){const l=E('label',parent,label);l.htmlFor=id;const e=E(tag,parent,null,id);if(tag==='textarea')e.rows=3;return e}
function showErrorHere(msg){error=msg;const e=document.getElementById('course-lab-status');if(e)e.textContent=msg}
function render(){
 motion?.dispose();motion=null;physics?.dispose();physics=null;host.replaceChildren();
 const head=E('div',host);head.className='page-heading';E('div',head,tr('YOUR VIRTUAL LABORATORY','TON LABORATOIRE VIRTUEL','مختبرك الافتراضي')).className='eyebrow';E('h1',head,tr('Course Lab','Laboratoire de cours','مختبر الدروس'));E('p',head,tr('Turn your course material into an investigation: predict, change variables, record results and draw a conclusion.','Transforme tes cours en investigations : hypothèse, variables, mesures et conclusion.','حوّل دروسك إلى تجارب: ضع فرضية، غيّر المتغيرات، سجّل النتائج واستنتج.'));
 const tabs=E('div',host);tabs.className='course-lab-tabs';
 button(tabs,tr('My course laboratories','Mes laboratoires de cours','مختبرات دروسي'),'course-lab-courses',()=>showMode('course'),mode==='course'?'primary-btn':'secondary-btn');
 button(tabs,tr('Mechanics tools','Outils de mécanique','أدوات الميكانيكا'),'course-lab-mechanics',()=>showMode('mechanics'),mode==='mechanics'?'primary-btn':'secondary-btn');
 button(tabs,tr('Physics sandbox','Bac à sable physique','مختبر الفيزياء'),'course-lab-physics',()=>showMode('physics'),mode==='physics'?'primary-btn':'secondary-btn');if(mode==='physics'){physics=DeclicPhysics.mount(host,()=>state.language,'course-physics');return}if(mode!=='course')return;
 const panel=E('section',host);panel.className='panel course-lab-panel';
 E('h2',panel,tr('1. Select a course','1. Choisir un cours','١. اختر درسًا'));
 const doc=field(panel,tr('PDF from your library','PDF de ta bibliothèque','ملف PDF من مكتبتك'),'course-lab-document','select');
 option(doc,tr('Choose one document','Choisir un document','اختر مستندًا'),'');
 for(const d of state.documents||[])option(doc,d.title,d.id);
 doc.value=selected;doc.onchange=()=>{const id=doc.value;if(!confirmLeave()){doc.value=selected;return}dirty=false;choose(id)};
 note(panel,tr('Each PDF has its own labs. No unrelated document is sent to AI.','Chaque PDF garde ses propres laboratoires. Aucun autre document ne sera transmis.','لكل ملف مختبراته الخاصة. لا تُرسل المستندات الأخرى إلى الذكاء الاصطناعي.'));
 const status=E('p',panel,error,'course-lab-status');status.setAttribute('role','status');
 if(!selected){button(panel,tr('Open library','Ouvrir la bibliothèque','افتح المكتبة'),'course-lab-library',()=>switchView('library'));return}
 if(!index){note(panel,tr('Loading course…','Chargement…','جارٍ التحميل…'));return}
 E('h3',panel,tr('2. Design an investigation','2. Créer une investigation','٢. صمّم تجربة'));button(panel,tr('Discover experiments throughout this PDF','Découvrir les expériences dans ce PDF','اكتشف التجارب في هذا الملف'),'course-lab-discover',()=>window.DeclicCurriculum.openDiscovery(selected));
 const page=field(panel,tr('Source scope','Source','نطاق المصدر'),'course-lab-page','select');
 option(page,tr('Sample the whole document','Échantillon du document','عينة من المستند كله'),'');
 for(const p of index.pages)if(p.indexed)option(page,tr('Page ','Page ','صفحة ')+(p.page+1)+' — '+p.preview,p.page);
 page.value=scope;page.onchange=()=>{scope=page.value;template=null};
 const topic=field(panel,tr('Topic or research question (optional)','Sujet ou question (facultatif)','الموضوع أو السؤال (اختياري)'),'course-lab-topic','input');topic.type='text';topic.maxLength=400;topic.value=topicText;topic.oninput=()=>{topicText=topic.value;template=null};
 const suggested=E('details',panel);E('summary',suggested,tr('Discover investigations by page','Découvrir des investigations par page','اكتشف تجارب حسب الصفحة'));for(const s of index.suggestions||[]){const row=E('div',suggested);note(row,tr('Page ','Page ','صفحة ')+(s.page+1)+' · '+s.topic);button(row,tr('Explore this page','Explorer cette page','استكشف هذه الصفحة'),null,()=>{scope=String(s.page);page.value=scope;topicText=s.topic;topic.value=topicText;template=null});if(s.template==='falling_objects')button(row,tr('Try draggable falling objects (local model)','Tester la chute avec objets déplaçables','جرّب سقوط الأجسام القابلة للسحب'), 'course-lab-fall-template-'+s.page,()=>{scope=String(s.page);page.value=scope;template=s.template;topicText=tr('Pen and feather: falling objects','Stylo et plume : chute','سقوط القلم والريشة');topic.value=topicText;create.click()});}
 const consentLabel=E('label',panel);consentLabel.className='course-lab-consent';const consent=E('input',consentLabel,null,'course-lab-consent');consent.type='checkbox';consent.disabled=state.localOnly;E('span',consentLabel,tr('Allow external AI to receive excerpts from this selected PDF.','Autoriser l’envoi des extraits de ce PDF à l’IA externe.','السماح بإرسال مقتطفات هذا الملف إلى الذكاء الاصطناعي الخارجي.'));
 const vis=field(panel,tr('Visual processing','Traitement visuel','المعالجة البصرية'),'course-lab-visual-mode','select');for(const [id,label] of [['auto','Automatic — Hybrid'],['local','Local computer vision'],['cloud','AI Vision']])vis.add(new Option(label,id));
 const imageLabel=E('label',panel);const imageConsent=E('input',imageLabel,null,'course-lab-image-consent');imageConsent.type='checkbox';imageConsent.disabled=state.localOnly;E('span',imageLabel,tr('Allow external page image analysis','Autoriser l’analyse externe de la page','السماح بتحليل صورة الصفحة خارجيًا'));
 const create=button(panel,tr('Generate investigation','Créer une investigation','إنشاء تجربة'),'course-lab-generate',async()=>{
  if(!confirmLeave())return;
  cancel();const rev=revision,docId=selected,controller=new AbortController();request=controller;create.disabled=true;doc.disabled=true;status.textContent=tr('Designing your lab…','Création du laboratoire…','جارٍ تصميم المختبر…');
  try{const x=await api('/api/course-labs',{method:'POST',signal:controller.signal,body:JSON.stringify({document_id:docId,page:scope===''?null:Number(scope),topic:topicText,lang:state.language,ai_mode:state.aiMode||'hybrid',consent_external:consent.checked,visual_mode:vis.value,page_images:imageConsent.checked,template})});
   if(rev!==revision)return;
   const fresh=await api('/api/course-labs/'+encodeURIComponent(docId)+'/index');if(rev!==revision)return;index=fresh;current=x;template=null;values=DeclicSimulation.initialValues(x.plan);dirty=false;error='';render();document.getElementById('course-lab-workbench')?.scrollIntoView({block:'start'});
  }catch(e){if(rev===revision&&e.name!=='AbortError')showErrorHere(e.message)}
  finally{if(rev===revision){request=null;create.disabled=false;doc.disabled=false}}
 },'primary-btn');
 E('h3',panel,tr('Saved investigations','Investigations enregistrées','التجارب المحفوظة'));
 const list=E('div',panel,null,'course-lab-saved');list.className='course-lab-saved';
 if(!index.labs.length)note(list,tr('No saved investigations yet.','Aucune investigation enregistrée.','لا توجد تجارب محفوظة بعد.'));
 for(const x of index.labs){const row=E('div',list);row.className='course-lab-saved-row';button(row,x.plan.title,null,()=>loadLab(x.id));button(row,tr('Delete','Supprimer','حذف'),null,async()=>{if(!confirm(tr('Delete this laboratory and its trials?','Supprimer ce laboratoire et ses essais ?','حذف المختبر وتجربته؟')))return;try{await api('/api/course-labs/'+x.id,{method:'DELETE'});if(current?.id===x.id){current=null;dirty=false}index.labs=index.labs.filter(l=>l.id!==x.id);render()}catch(e){showErrorHere(e.message)}})}
 if(!current)return;
 const w=E('section',host,null,'course-lab-workbench');w.className='panel course-lab-panel';
 E('div',w,tr('3. INVESTIGATE','3. EXPÉRIMENTER','٣. نفّذ التجربة')).className='eyebrow';E('h2',w,current.plan.title,'course-lab-title');note(w,current.template?tr('Built-in illustrative physics model','Modèle physique illustratif intégré','نموذج فيزيائي توضيحي مدمج')+' · '+current.model:tr('AI-generated illustrative model · not independently verified','Modèle illustratif IA · non vérifié indépendamment','نموذج توضيحي مولّد بالذكاء الاصطناعي · غير متحقق منه مستقلًا')+' · '+current.provider+' / '+current.model);
 E('p',w,current.plan.assumptions);if(current.plan.warnings?.length)note(w,tr('Partial model · review omitted or adjusted elements: ','Modèle partiel · vérifier les éléments omis ou ajustés : ','نموذج جزئي · راجع العناصر المحذوفة أو المعدّلة: ')+current.plan.warnings.join(' · '));
 if(current.visual){const v=current.visual;note(w,'Visual: '+v.requested_mode+' → '+v.used.join(' + ')+(v.notice?' · '+v.notice:'')+(v.local?' · '+v.local.raster_lines+' lines · OCR '+v.local.ocr_status:''));}
 const source=E('details',w);E('summary',source,tr('Course excerpts used','Extraits utilisés','مقتطفات الدرس المستخدمة'));for(const s of current.sources){const line=E('div',source);button(line,s.title+' · '+tr('Page ','Page ','صفحة ')+(s.page+1),null,()=>{if(confirmLeave()){dirty=false;openCourseSource(s).catch(showError)}});note(line,s.excerpt)}
 const hypothesis=field(w,tr('Hypothesis — what do you expect?','Hypothèse — que prévois-tu ?','الفرضية — ماذا تتوقع؟'),'course-lab-hypothesis');hypothesis.value=current.hypothesis;
 const grid=E('div',w);grid.className='course-lab-grid';const visual=E('div',grid),controls=E('div',grid);
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.id='course-lab-board';svg.setAttribute('viewBox','0 0 600 330');svg.setAttribute('role','img');svg.setAttribute('aria-label',current.plan.title);visual.append(svg);const motionHost=E('div',visual);
 const out=E('div',visual,null,'course-lab-outputs');out.className='course-lab-outputs';out.setAttribute('aria-live','polite');
 const nums={};for(const v of current.plan.variables){const l=E('label',controls,v.label+' ('+v.unit+')');l.htmlFor='lab-var-'+v.id;const value=E('output',l);nums[v.id]=value;const input=E('input',controls,null,'lab-var-'+v.id);input.type='range';input.min=v.min;input.max=v.max;input.step=v.step;input.value=values[v.id];input.oninput=()=>motion.edit(v.id,Number(input.value))}
 button(controls,tr('Reset variables','Réinitialiser','إعادة ضبط المتغيرات'),null,()=>{motion.pause();values=DeclicSimulation.initialValues(current.plan);for(const v of current.plan.variables)document.getElementById('lab-var-'+v.id).value=values[v.id];draw();motion.reset()});
 const observation=field(w,tr('Observation for this trial','Observation de cet essai','ملاحظة هذه التجربة'),'course-lab-observation');
 const conclusion=field(w,tr('Conclusion — compare the trials','Conclusion — compare les essais','الاستنتاج — قارن النتائج'),'course-lab-conclusion');conclusion.value=current.conclusion;
 for(const e of [hypothesis,conclusion,observation])e.oninput=()=>dirty=true;
 const actions=E('div',w);actions.className='course-lab-tabs';const result=E('p',w,'','course-lab-notebook-status');result.setAttribute('role','status');
 const save=async()=>api('/api/course-labs/'+current.id+'/notebook',{method:'PUT',body:JSON.stringify({hypothesis:hypothesis.value,conclusion:conclusion.value})});
 const saveBtn=button(actions,tr('Save notebook','Enregistrer le carnet','احفظ الدفتر'),'course-lab-save',async()=>{saveBtn.disabled=true;try{const id=current.id,x=await save();if(current?.id!==id||!w.isConnected)return;current=x;dirty=!!observation.value;result.textContent=tr('Notebook saved','Carnet enregistré','تم حفظ الدفتر')}catch(e){result.textContent=e.message}finally{saveBtn.disabled=false}});
 let recordBusy=false;
 const record=button(actions,tr('Record trial','Enregistrer un essai','سجّل تجربة'),'course-lab-record',async()=>{if(recordBusy)return;recordBusy=true;record.disabled=true;try{const id=current.id,x=await api('/api/course-labs/'+id+'/trials',{method:'POST',body:JSON.stringify({values:{...values},observation:observation.value})});if(current?.id!==id||!w.isConnected)return;current=x;current.hypothesis=hypothesis.value;current.conclusion=conclusion.value;observation.value='';dirty=true;drawTrials();result.textContent=tr('Trial recorded. Save notebook to keep hypothesis and conclusion.','Essai enregistré. Sauvegarde le carnet pour conserver les notes.','تم تسجيل التجربة. احفظ الدفتر لحفظ الفرضية والاستنتاج.')}catch(e){result.textContent=e.message}finally{recordBusy=false;if(w.isConnected)draw()}},'primary-btn');
 E('h3',w,tr('Experimental record','Journal expérimental','سجل التجارب'));
 const trials=E('div',w,null,'course-lab-trials');trials.className='course-lab-trials';
 function drawTrials(){trials.replaceChildren();if(!current.trials.length){note(trials,tr('Record a baseline and change one variable.','Enregistre une référence, puis modifie une variable.','سجّل الحالة الأساسية ثم غيّر متغيرًا.'));return}for(const [i,trial] of current.trials.entries()){const row=E('article',trials);E('strong',row,tr('Trial ','Essai ','تجربة ')+(i+1));note(row,current.plan.variables.map(v=>v.label+': '+trial.values[v.id]+' '+v.unit).join(' · '));E('p',row,trial.outputs.map(o=>o.label+': '+Number(o.value.toPrecision(6))+' '+o.unit).join(' · '));if(trial.observation)note(row,trial.observation)}}
 function draw(){for(const v of current.plan.variables)nums[v.id].textContent=Number(values[v.id].toPrecision(6))+' '+v.unit;
 try{const scene=DeclicSimulation.frame(current.plan,values),items=document.createDocumentFragment();for(const o of scene.outputs){const card=E('div',items);E('small',card,o.label);E('strong',card,Number(o.value.toPrecision(6))+' '+o.unit)}
 DeclicSimulation.paint(svg,scene,motion?.mark);out.replaceChildren(items);record.disabled=recordBusy;return true
 }catch(e){svg.replaceChildren();out.textContent=tr('Undefined at these values. Adjust the variables.','Modèle indéfini. Modifie les variables.','النموذج غير معرّف بهذه القيم. غيّر المتغيرات.');record.disabled=true;return false}}
 motion=DeclicSimulation.mount({board:svg,host:motionHost,getPlan:()=>current.plan,getValues:()=>values,language:()=>state.language,prefix:'course-lab-sim',update:patch=>{Object.assign(values,patch);for(const [id,value] of Object.entries(patch)){const input=document.getElementById('lab-var-'+id);if(input)input.value=value}return draw()}});
 const feedbackPanel=E('section',w);E('h3',feedbackPanel,tr('Lab instructor','Instructeur de laboratoire','مدرّب المختبر'));const feedbackConsent=E('label',feedbackPanel);feedbackConsent.className='course-lab-consent';const fc=E('input',feedbackConsent);fc.type='checkbox';fc.disabled=state.localOnly;E('span',feedbackConsent,tr('Allow external AI to receive this lab notebook and its source excerpts.','Autoriser l’IA externe à recevoir ce carnet et ses extraits.','السماح للذكاء الاصطناعي الخارجي باستلام الدفتر ومقتطفات المصدر.'));const report=E('div',feedbackPanel,null,'course-lab-feedback');const review=button(feedbackPanel,tr('Review my investigation','Analyser mon investigation','راجع تجربتي'),'course-lab-review',async()=>{motion.pause();review.disabled=true;report.textContent=tr('Reviewing…','Analyse…','جارٍ التحليل…');try{const id=current.id;const saved=await save();if(current?.id!==id||!w.isConnected)return;current=saved;dirty=!!observation.value;const feedback=await api('/api/course-labs/'+id+'/feedback',{method:'POST',body:JSON.stringify({lang:state.language,ai_mode:state.aiMode||'hybrid',consent_external:fc.checked})});if(current?.id!==id||!w.isConnected)return;report.replaceChildren();for(const [key,label] of [['explanation',tr('Explanation','Explication','الشرح')],['strengths',tr('What you did well','Points forts','نقاط القوة')],['improvements',tr('What to improve','À améliorer','ما يحتاج إلى تحسين')],['next_experiment',tr('Next challenge','Prochain défi','التحدي التالي')]]){E('strong',report,label);E('p',report,feedback[key])}note(report,tr('Advisory AI feedback, not a grade','Retour IA indicatif, sans note','ملاحظات إرشادية وليست درجة')+' · '+feedback.provider)}catch(e){report.textContent=e.message}finally{review.disabled=false}});
 motion.reset();drawTrials()
}
window.DeclicCourseLab={open(id){if(!confirmLeave())return;dirty=false;mode='course';mechanics.hidden=true;switchView('lab');refresh(id)},async openTopic(id,page,question){if(!confirmLeave())return;dirty=false;mode='course';mechanics.hidden=true;switchView('lab');await refresh(id);if(selected!==id)return;scope=String(page);topicText=question;template=null;render()},refresh};
window.addEventListener('declic:view',e=>{if(e.detail==='lab'){refresh()}else {motion?.pause();physics?.pause();if(request){cancel();render();}}});
window.addEventListener('declic:language',()=>{if(state.currentView==='lab'&&!request&&!dirty)render()});
render();
})();
