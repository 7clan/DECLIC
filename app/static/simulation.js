/* Reusable clock and direct-manipulation controller for data-only models. */
(()=>{'use strict';
function mount({board,host,getPlan,getValues,update,language,prefix}){
 const tr=(en,fr,ar)=>({en,fr,ar}[language()]||en);
 const bar=document.createElement('div');bar.className='simulation-toolbar';host.append(bar);
 const btn=(id,fn)=>{const b=document.createElement('button');b.type='button';b.id=prefix+id;b.className='secondary-btn';b.onclick=fn;bar.append(b);return b};
 let running=false,raf=0,last=0,drag=null,disposed=false;
 const clock=()=>{const p=getPlan();return p?.variables?.find(v=>v.id===p.clock)};
 const play=btn('-play',()=>{if(running)pause();else start()});
 const reset=btn('-restart',()=>{pause();const c=clock();if(c)update(c.id,c.min);sync()});
 const read=document.createElement('output');read.id=prefix+'-clock';bar.append(read);
 const hint=document.createElement('p');hint.className='muted mini';host.append(hint);
 function sync(){const c=clock(),p=getPlan(),v=getValues(),hasDrag=p?.objects?.some(o=>o.drag);bar.hidden=!c;hint.hidden=!hasDrag&&!c;play.textContent=running?tr('Pause','Pause','إيقاف مؤقت'):tr('Play simulation','Lancer la simulation','شغّل المحاكاة');reset.textContent=tr('Restart from edited positions','Repartir des positions modifiées','أعد التشغيل من المواضع المعدلة');read.textContent=c?Number(v[c.id]||0).toFixed(2)+' s':'';hint.textContent=hasDrag?tr('Drag highlighted objects to change their initial conditions; then press Play. Editing initial conditions rewinds time.','Déplace les objets pour modifier les conditions initiales, puis lance la simulation. Toute modification rembobine le temps.','اسحب الأجسام لتعديل شروط البداية ثم شغّل المحاكاة. تعديل البداية يعيد الزمن للصفر.'):c?tr('Play or pause; edit initial conditions and replay.','Lance ou mets en pause ; modifie les conditions et relance.','شغّل أو أوقف المحاكاة وعدّل الشروط ثم أعد التشغيل.'):''}
 function pause(){running=false;cancelAnimationFrame(raf);raf=0;sync()}
 function tick(now){if(!running||disposed||!board.isConnected||!board.getClientRects().length){pause();return}const c=clock();if(!c){pause();return}const v=Math.min(c.max,getValues()[c.id]+Math.min(.12,(now-last)/1000));last=now;update(c.id,v);sync();if(v>=c.max)pause();else raf=requestAnimationFrame(tick)}
 function start(){const c=clock();if(!c||disposed)return;if(getValues()[c.id]>=c.max)update(c.id,c.min);running=true;last=performance.now();sync();raf=requestAnimationFrame(tick)}
 function edit(id,value){pause();const c=clock();if(c&&id!==c.id)update(c.id,c.min);update(id,value);sync()}
 function position(e){const m=board.getScreenCTM();if(!m)return null;const p=board.createSVGPoint();p.x=e.clientX;p.y=e.clientY;return p.matrixTransform(m.inverse())}
 function move(e){if(!drag||drag.pointer!==e.pointerId)return;const p=position(e);if(!p)return;const x=drag.axis==='y'?p.y:p.x,v=getPlan()?.variables.find(v=>v.id===drag.variable);if(!v)return;const ratio=Math.max(0,Math.min(1,(x-drag.from)/(drag.to-drag.from))),raw=v.min+ratio*(v.max-v.min),value=Math.max(v.min,Math.min(v.max,v.min+Math.round((raw-v.min)/v.step)*v.step));update(v.id,Number(value.toPrecision(10)));sync()}
 board.style.touchAction='none';
 board.addEventListener('pointerdown',e=>{const el=e.target.closest('[data-sim-drag]');if(!el)return;const o=getPlan()?.objects[Number(el.dataset.simDrag)];if(!o?.drag)return;e.preventDefault();pause();const c=clock();if(c)update(c.id,c.min);drag={...o.drag,pointer:e.pointerId};board.setPointerCapture(e.pointerId);move(e)});
 board.addEventListener('pointermove',move);const end=e=>{if(drag?.pointer===e.pointerId){drag=null;if(board.hasPointerCapture(e.pointerId))board.releasePointerCapture(e.pointerId)}};board.addEventListener('pointerup',end);board.addEventListener('pointercancel',end);board.addEventListener('lostpointercapture',()=>drag=null);
 sync();return {sync,pause,edit,dispose(){pause();disposed=true},mark(node,o,i){if(o.drag){node.dataset.simDrag=String(i);node.style.cursor='grab';node.setAttribute('stroke-width','3');node.setAttribute('stroke-dasharray','4 2');node.setAttribute('stroke','#24314b')}}}
}
window.DeclicSimulation={mount};
})();