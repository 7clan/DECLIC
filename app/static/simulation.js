/* Shared simulation lifecycle: one clock, atomic frames, explicit completion, no generated code. */
(function(root){'use strict';
const math=typeof module==='object'&&module.exports?require('./experiment-math.js'):root.DeclicExperimentMath;
function clockOf(plan){return plan?.variables?.find(v=>v.id===plan.clock)||null}
function endpoint(plan,values){
 const c=clockOf(plan);if(!c)return null;
 let requested=c.max,explicit=false;
 if(plan.duration!==undefined){try{const v=math.evaluate(plan.duration,{...values,[c.id]:c.min});if(v>=c.min){requested=v;explicit=true}}catch{}}
 return {time:Math.min(c.max,requested),limited:requested>c.max,explicit};
}
function initialValues(plan){const v=Object.fromEntries(plan.variables.map(x=>[x.id,x.value]));const c=clockOf(plan);if(c)v[c.id]=c.min;return v}
function editPatch(plan,id,value){const c=clockOf(plan);return c&&id!==c.id?{[c.id]:c.min,[id]:value}:{[id]:value}}
function nextTime(current,elapsed,rate,end){return Math.min(end,current+Math.max(0,elapsed)*rate)}
// Complete all expression evaluation before publishing a scene. Every object and
// output uses the same immutable input snapshot. Undefined frames are explicit.
function labelValue(text,values){
 return String(text).replace(/\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)(?:\$)?|\{\{([A-Za-z_][A-Za-z0-9_]*)\}\}/g,(all,a,b,c)=>{
  const id=a||b||c;return Object.prototype.hasOwnProperty.call(values,id)&&Number.isFinite(values[id])?Number(values[id].toPrecision(5)).toString():'—';
 });
}
function dynamicLabel(o,values){
 if(!o.text_parts)return labelValue(o.text,values);
 return o.text_parts.map(p=>{if(typeof p==='string')return labelValue(p,values);if(p.expr===undefined)return '—';try{return Number(math.evaluate(p.expr,values).toPrecision(5)).toString();}catch{return '—';}}).join('');
}
function rawFrame(plan,values){
 const snapshot={...values};
 const outputs=plan.outputs.map(o=>({...o,value:math.evaluate(o.expr,snapshot)}));
 const derived={...snapshot};
 for(const o of outputs){if(o.id&&!Object.hasOwn(derived,o.id))derived[o.id]=o.value;}
 const val=e=>math.evaluate(e,derived),coord=e=>val(e);
 const objects=[];
 for(const [i,o] of plan.objects.entries()){
  if(o.visible!==undefined&&val(o.visible)<=0)continue;
  const color=math.palette[o.color]||math.palette.ink;let a={};
  if(o.kind==='line'||o.kind==='arrow')a={x1:coord(o.x1,600),x2:coord(o.x2,600),y1:coord(o.y1,330),y2:coord(o.y2,330),stroke:color,'stroke-width':4,'stroke-linecap':'round'};
  else if(o.kind==='circle')a={cx:coord(o.x,600),cy:coord(o.y,330),r:Math.abs(coord(o.r)),stroke:color,'stroke-width':2,fill:color,'fill-opacity':.65};
  else if(o.kind==='ellipse')a={cx:coord(o.x),cy:coord(o.y),rx:Math.abs(coord(o.rx)),ry:Math.abs(coord(o.ry)),stroke:color,'stroke-width':2,fill:color,'fill-opacity':.3};
  else if(o.kind==='polygon'||o.kind==='polyline')a={points:o.points.map(p=>p.map(coord).join(',')).join(' '),stroke:color,'stroke-width':2,fill:o.kind==='polygon'?color:'none','fill-opacity':.16};
  else if(o.kind==='rect')a={x:coord(o.x,600),y:coord(o.y,330),width:Math.abs(coord(o.w)),height:Math.abs(coord(o.h)),rx:2,fill:color,'fill-opacity':.7};
  else if(o.kind==='text')a={x:coord(o.x,600),y:coord(o.y,330),fill:color,'font-size':16,'text-anchor':'middle'};
  else throw Error('Unknown object');
  objects.push({i,o:o.kind==='text'?{...o,text:dynamicLabel(o,derived)}:o,attrs:a});
 }
 // Expand the viewport around the whole scene instead of clipping individual
 // coordinates. Keep the original coordinate system for dragging and physics.
 let left=0,top=0,right=600,bottom=330;
 const include=(x,y,r=0,ry=r)=>{left=Math.min(left,x-r-8);right=Math.max(right,x+r+8);top=Math.min(top,y-ry-8);bottom=Math.max(bottom,y+ry+8);};
 for(const {o,attrs:a} of objects){
  if(o.kind==='line'||o.kind==='arrow'){include(a.x1,a.y1,5);include(a.x2,a.y2,o.kind==='arrow'?12:5);}
  else if(o.kind==='circle')include(a.cx,a.cy,a.r*(o.symbol?1.5:1));
  else if(o.kind==='ellipse')include(a.cx,a.cy,a.rx,a.ry);
  else if(o.kind==='rect'){include(a.x,a.y);include(a.x+a.width,a.y+a.height);}
  else if(o.kind==='polygon'||o.kind==='polyline'){for(const p of a.points.split(' ')){const [x,y]=p.split(',').map(Number);include(x,y);}}
  else if(o.kind==='text')include(a.x,a.y,Math.min(230,o.text.length*4.3),19);
 }
 return {objects,outputs,viewBox:[left,top,right-left,bottom-top]};
}
// Stable camera across edits: cover baseline and one-at-a-time extrema once.
// Unexpected combinations can expand the envelope, but never shrink mid-play.
const cameraBounds=new WeakMap();
function mergeBounds(a,b){
 const x=Math.min(a[0],b[0]),y=Math.min(a[1],b[1]);
 return [x,y,Math.max(a[0]+a[2],b[0]+b[2])-x,Math.max(a[1]+a[3],b[1]+b[3])-y];
}
function frame(plan,values){
 const scene=rawFrame(plan,values);
 let envelope=cameraBounds.get(plan);
 if(!envelope){
  envelope=[0,0,600,330];const base=initialValues(plan);
  for(const sample of [base,...plan.variables.flatMap(v=>[v.min,v.max].filter(Number.isFinite).map(value=>({...base,[v.id]:value})))]){
   try{envelope=mergeBounds(envelope,rawFrame(plan,sample).viewBox);}catch{}
  }
 }
 envelope=mergeBounds(envelope,scene.viewBox);cameraBounds.set(plan,envelope);scene.viewBox=envelope;
 return scene;
}
function paint(board,scene,mark){
 const frag=document.createDocumentFragment();
 board.setAttribute('viewBox',(scene.viewBox||[0,0,600,330]).join(' '));
 board.setAttribute('preserveAspectRatio','xMidYMid meet');
 for(const {i,o,attrs} of scene.objects){
  const n=document.createElementNS('http://www.w3.org/2000/svg',o.kind==='arrow'?'line':o.kind);
  for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));
  if(o.kind==='text'){n.textContent=o.text;if(o.text.includes('—')&&o.text_parts?.some(p=>p.unresolved)){const note=document.createElementNS('http://www.w3.org/2000/svg','title');note.textContent='The generated model supplied an unresolved label; see calculated results.';n.append(note);}}
  mark?.(n,o,i);frag.append(n);
  if(o.kind==='arrow'){const {x1,y1,x2,y2,stroke}=attrs,d=Math.hypot(x2-x1,y2-y1);if(d>1){const angle=Math.atan2(y2-y1,x2-x1),h=Math.min(12,d*.5);const tip=document.createElementNS('http://www.w3.org/2000/svg','polyline');tip.setAttribute('points',[[x2-h*Math.cos(angle-.48),y2-h*Math.sin(angle-.48)],[x2,y2],[x2-h*Math.cos(angle+.48),y2-h*Math.sin(angle+.48)]].map(p=>p.join(',')).join(' '));tip.setAttribute('stroke',stroke);tip.setAttribute('stroke-width','3');tip.setAttribute('stroke-linecap','round');tip.setAttribute('fill','none');frag.append(tip);}}
  if(o.kind==='circle'&&o.symbol){const g=document.createElementNS('http://www.w3.org/2000/svg','g');g.setAttribute('transform','translate('+attrs.cx+' '+attrs.cy+') scale('+Math.max(.5,attrs.r/12)+')');g.setAttribute('pointer-events','none');const shapes={pen:'M-3 13 L-3 -11 L3 -11 L3 9 L0 15 Z M-3 -8 L3 -8',feather:'M-9 12 Q-15 -4 10 -15 Q13 2 -4 9 L-9 12 M-12 16 L8 -11 M-5 6 L3 1 M-2 0 L6 -5',ball:'M-9 -5 Q0 -10 9 -5 M-9 5 Q0 10 9 5 M0 -12 Q-7 0 0 12',person:'M0 -9 A3 3 0 1 0 0 -15 A3 3 0 1 0 0 -9 M0 -8 L0 3 L-8 14 M0 3 L8 14 M-8 -2 L0 -6 L8 -2',bicycle:'M-11 4 A5 5 0 1 0 -11 14 A5 5 0 1 0 -11 4 M11 4 A5 5 0 1 0 11 14 A5 5 0 1 0 11 4 M-11 9 L-3 -2 L6 9 Z M6 9 L3 -5 L10 -5',particle:'M-6 0 H6 M0 -6 V6',planet:'M-12 3 C-21 -6 21 -9 12 3 C3 10 -14 10 -12 3',cell:'M-5 -2 A5 5 0 1 0 5 -2 A5 5 0 1 0 -5 -2 M-8 7 L-4 5 M5 6 L8 3'};if(shapes[o.symbol]){const path=document.createElementNS('http://www.w3.org/2000/svg','path');path.setAttribute('d',shapes[o.symbol]);path.setAttribute('stroke','#24314b');path.setAttribute('stroke-width','1.6');path.setAttribute('fill','none');path.setAttribute('stroke-linecap','round');g.append(path);frag.append(g)}}
 }
 board.replaceChildren(frag);
}
function mount({board,host,getPlan,getValues,update,language,prefix}){
 const tr=(en,fr,ar)=>({en,fr,ar}[language()]||en);
 const bar=document.createElement('div');bar.className='simulation-toolbar';host.append(bar);
 const btn=(id,fn)=>{const b=document.createElement('button');b.type='button';b.id=prefix+id;b.className='secondary-btn';b.onclick=fn;bar.append(b);return b};
 let phase='ready',raf=0,last=0,drag=null,disposed=false,rate=1;
 const clock=()=>clockOf(getPlan()),end=()=>endpoint(getPlan(),getValues());
 const play=btn('-play',()=>phase==='running'?pause():start());
 const reset=btn('-restart',()=>{halt('ready');const c=clock();if(c)apply({[c.id]:c.min});sync()});
 const rateSelect=document.createElement('select');rateSelect.id=prefix+'-speed';bar.append(rateSelect);
 for(const r of [.25,.5,1,2])rateSelect.add(new Option(r+'×',String(r)));
 rateSelect.value='1';rateSelect.onchange=()=>{rate=Number(rateSelect.value);last=performance.now();sync()};
 const read=document.createElement('output');read.id=prefix+'-clock';bar.append(read);
 const state=document.createElement('span');state.id=prefix+'-state';state.setAttribute('role','status');bar.append(state);
 const hint=document.createElement('p');hint.className='muted mini';host.append(hint);
 function sync(){
  const c=clock(),p=getPlan(),v=getValues(),hasDrag=p?.objects?.some(o=>o.drag),finish=end();
  bar.hidden=!c;hint.hidden=!hasDrag&&!c;
  play.textContent=phase==='running'?tr('Pause','Pause','إيقاف مؤقت'):['completed','limited','window'].includes(phase)?tr('Replay','Rejouer','إعادة التشغيل'):phase==='paused'?tr('Resume simulation','Reprendre','استأنف المحاكاة'):tr('Play simulation','Lancer la simulation','شغّل المحاكاة');
  play.disabled=phase==='error'||Boolean(drag);
  reset.textContent=tr('Restart from edited positions','Repartir des positions modifiées','أعد التشغيل من المواضع المعدلة');
  rateSelect.setAttribute('aria-label',tr('Playback speed','Vitesse de lecture','سرعة التشغيل'));
  read.textContent=c?Number(v[c.id]??c.min).toFixed(2)+' s / '+finish.time.toFixed(2)+' s':'';
  state.dataset.phase=phase;
  const labels={ready:tr('Ready','Prêt','جاهز'),running:tr('Running — all objects','En cours — tous les objets','قيد التشغيل — كل الأجسام'),paused:tr('Paused','En pause','متوقف مؤقتًا'),completed:tr('Complete','Terminé','اكتمل'),limited:tr('Time limit reached','Limite de temps atteinte','بلغ الحد الزمني'),window:tr('Observation window ended','Fin de la fenêtre d’observation','انتهت فترة المراقبة'),error:tr('Undefined model — edit inputs','Modèle indéfini — modifier les entrées','نموذج غير معرّف — عدّل المدخلات')};
  state.textContent=labels[phase];
  board.dataset.simulationState=phase;
  hint.textContent=hasDrag?tr('Drag an object to edit its initial conditions. Play advances all objects together. Editing initial conditions rewinds the whole simulation.','Déplace un objet pour modifier les conditions initiales. Tous les objets avancent ensemble. Modifier les conditions remet le temps à zéro.','اسحب جسمًا لتعديل شروط البداية. تتحرك كل الأجسام معًا. تعديل الشروط يعيد المحاكاة إلى البداية.'):c?tr('All time-dependent objects share one clock. Slow down, pause or replay.','Tous les objets partagent une horloge. Ralentis, mets en pause ou relance.','تشترك الأجسام في ساعة واحدة. أبطئ أو أوقف أو أعد التشغيل.'):'';
 }
 function finalPhase(finish){return finish.limited?'limited':finish.explicit?'completed':'window'}
 function halt(next){cancelAnimationFrame(raf);raf=0;phase=next}
 function apply(patch){try{if(update(patch)===false){halt('error');sync();return false}return true}catch{halt('error');sync();return false}}
 function pause(){if(phase==='running')halt('paused');sync()}
 function tick(now){
  if(phase!=='running'||disposed)return;
  if(!board.isConnected||!board.getClientRects().length||document.hidden){pause();return}
  const c=clock(),finish=end();if(!c||!finish){halt('ready');sync();return}
  // Use elapsed monotonic time, not a per-frame capped increment. A dropped
  // rendering frame cannot change the relationship between any two objects.
  const t=nextTime(getValues()[c.id],(now-last)/1000,rate,finish.time);last=now;
  if(!apply({[c.id]:t}))return;
  if(t>=finish.time)halt(finalPhase(finish));
  sync();if(phase==='running')raf=requestAnimationFrame(tick);
 }
 function start(){
  const c=clock(),finish=end();if(!c||disposed||drag||phase==='error')return;
  if(['completed','limited','window'].includes(phase)||getValues()[c.id]>=finish.time){if(!apply({[c.id]:c.min}))return}
  phase='running';last=performance.now();sync();raf=requestAnimationFrame(tick);
 }
 function edit(id,value){halt('ready');const c=clock(),finish=end();if(c&&id===c.id)value=Math.min(value,finish.time);if(apply(editPatch(getPlan(),id,value))&&c&&id===c.id&&value>c.min)halt(value>=finish.time?finalPhase(finish):'paused');sync()}
 function position(e){const m=board.getScreenCTM();if(!m)return null;const p=board.createSVGPoint();p.x=e.clientX;p.y=e.clientY;return p.matrixTransform(m.inverse())}
 function move(e){
  if(!drag||drag.pointer!==e.pointerId)return;
  const p=position(e);if(!p)return;const x=(drag.axis==='y'?p.y:p.x)-drag.offset,v=getPlan()?.variables.find(v=>v.id===drag.variable);if(!v)return;
  const ratio=Math.max(0,Math.min(1,(x-drag.from)/(drag.to-drag.from))),raw=v.min+ratio*(v.max-v.min),value=Math.max(v.min,Math.min(v.max,v.min+Math.round((raw-v.min)/v.step)*v.step));
  apply(editPatch(getPlan(),v.id,Number(value.toPrecision(10))));sync();
 }
 board.style.touchAction='none';
 board.addEventListener('pointerdown',e=>{
  const el=e.target.closest('[data-sim-drag]');if(!el||drag)return;const o=getPlan()?.objects[Number(el.dataset.simDrag)];if(!o?.drag)return;
  const p=position(e);if(!p)return;e.preventDefault();halt('ready');
  const axis=o.drag.axis,attr=o.kind==='circle'?(axis==='x'?'cx':'cy'):axis;
  const offset=(axis==='y'?p.y:p.x)-Number(el.getAttribute(attr));
  drag={...o.drag,offset,pointer:e.pointerId};board.setPointerCapture(e.pointerId);
  // A drag is a single edit transaction, not a separate time-reset frame.
  const c=clock();if(c)apply({[c.id]:c.min});sync()
 });
 board.addEventListener('pointermove',move);
 const release=e=>{if(drag?.pointer===e.pointerId){drag=null;if(board.hasPointerCapture(e.pointerId))board.releasePointerCapture(e.pointerId);sync()}};
 board.addEventListener('pointerup',release);board.addEventListener('pointercancel',release);board.addEventListener('lostpointercapture',()=>{drag=null;sync()});
 const visibility=()=>{if(document.hidden)pause()};document.addEventListener('visibilitychange',visibility);
 sync();return {sync,pause,edit,reset(){halt('ready');if(getPlan())apply({});sync()},dispose(){halt('ready');disposed=true;document.removeEventListener('visibilitychange',visibility)},mark(node,o,i){if(o.drag){node.dataset.simDrag=String(i);node.style.cursor='grab';node.setAttribute('stroke-width','3');node.setAttribute('stroke-dasharray','4 2');node.setAttribute('stroke','#24314b')}}}
}
const api={mount,frame,paint,clockOf,endpoint,initialValues,editPatch,nextTime};
if(typeof module==='object'&&module.exports)module.exports=api;else root.DeclicSimulation=api;
})(globalThis);
