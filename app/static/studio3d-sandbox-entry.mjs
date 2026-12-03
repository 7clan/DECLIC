// Trusted bridge. It never evaluates AI-authored code.
const canvas=document.createElement('canvas');
canvas.style.cssText='display:block;width:100vw;height:100vh;touch-action:none;';
canvas.setAttribute('aria-label','Custom procedural 3D scene');document.body.append(canvas);
const sectionButton=document.createElement('button');sectionButton.type='button';sectionButton.setAttribute('aria-pressed','false');sectionButton.hidden=true;
sectionButton.style.cssText='position:absolute;top:8px;right:8px;padding:6px 10px;background:#fff;color:#334155;border:1px solid #aab9ce;border-radius:5px;font:600 12px system-ui;cursor:pointer;';
sectionButton.textContent='Section view';document.body.append(sectionButton);
const debug=document.createElement('details');debug.hidden=true;debug.style.cssText='position:absolute;bottom:8px;left:8px;max-width:min(460px,75vw);max-height:40vh;overflow:auto;background:#fff;color:#334155;border:1px solid #aab9ce;border-radius:5px;padding:6px 9px;font:12px system-ui;';
const debugTitle=document.createElement('summary'),debugBody=document.createElement('div');debug.append(debugTitle,debugBody);document.body.append(debug);
function showDebug(cards){const rows=Array.isArray(cards)?cards.slice(0,96):[];debug.hidden=!rows.length;debugTitle.textContent='Scientific diagnostics ('+rows.length+')';debugBody.replaceChildren(...rows.map(row=>{const el=document.createElement('p');el.textContent=String(row.id||row.kind)+': '+String(typeof row.detail==='string'?row.detail:JSON.stringify(row.detail||row.status)).slice(0,700);return el;}));}
let sectionOn=false;
sectionButton.addEventListener('click',()=>{sectionOn=!sectionOn;sectionButton.setAttribute('aria-pressed',String(sectionOn));queue({section:sectionOn});});
const labelsButton=sectionButton.cloneNode(false),shellButton=sectionButton.cloneNode(false);
labelsButton.style.right='auto';labelsButton.style.left='8px';shellButton.style.right='116px';
labelsButton.textContent='Hide labels';shellButton.textContent='See inside';document.body.append(labelsButton,shellButton);
let labelsOn=true,shellOn=false,language='en';
function buttonState(){
 labelsButton.setAttribute('aria-pressed',String(labelsOn));shellButton.setAttribute('aria-pressed',String(shellOn));
 labelsButton.textContent=language==='ar'?(labelsOn?'إخفاء التسميات':'إظهار التسميات'):language==='fr'?(labelsOn?'Masquer les labels':'Afficher les labels'):(labelsOn?'Hide labels':'Show labels');
 shellButton.textContent=language==='ar'?(shellOn?'إظهار الغلاف':'رؤية الداخل'):language==='fr'?(shellOn?'Afficher la coque':'Voir intérieur'):(shellOn?'Restore shell':'See inside');
}
labelsButton.addEventListener('click',()=>{labelsOn=!labelsOn;buttonState();queue({showLabels:labelsOn});});
shellButton.addEventListener('click',()=>{shellOn=!shellOn;buttonState();queue({autoCutaway:shellOn});});
let worker=null,port=null,watch=null,busy=false,pending={},started=false,failed=false,inspectionOnly=false;
const tell=(kind,extra={})=>parent.postMessage({channel:'declic-custom3d',kind,...extra},'*');
function fail(reason,detail){
 if(failed)return;failed=true;clearTimeout(watch);worker?.terminate();worker=null;port?.close();port=null;
 debug.hidden=true;canvas.style.display='none';sectionButton.hidden=true;labelsButton.hidden=true;shellButton.hidden=true;const p=document.createElement('p');p.textContent='Custom 3D unavailable: '+reason;p.style.cssText='padding:20px;font:14px system-ui;color:#334155';document.body.append(p);
 tell('error',{message:String(reason).slice(0,240),...(detail?{behavior_error:detail}:{})});
}
function dispatch(m,transfer=[],ms=1600){
 if(failed||!worker)return;busy=true;watch=setTimeout(()=>fail('Execution time limit exceeded'),ms);
 port.postMessage(m,transfer);
}
function queue(m){if(!started||failed||(inspectionOnly&&m.inspect!==true))return;if(m.inspect===true){pending.inspect=true;if(m.causal===true)pending.causal=true;if(Array.isArray(m.camera)&&m.camera.length===3&&m.camera.every(Number.isFinite))pending.camera=m.camera;}if(typeof m.section==='boolean')pending.section=m.section;for(const k of ['showLabels','autoCutaway'])if(typeof m[k]==='boolean')pending[k]=m[k];for(const k of ['dx','dy','wheel'])if(Number.isFinite(m[k]))pending[k]=(pending[k]||0)+m[k];for(const k of ['progress','width','height'])if(Number.isFinite(m[k]))pending[k]=m[k];flush();}
function flush(){if(!busy&&Object.keys(pending).length){const m=pending;pending={};dispatch({kind:'frame',...m});}}
addEventListener('message',e=>{
 if(e.source!==parent||!e.data||e.data.channel!=='declic-custom3d')return;
 const m=e.data;
 if(m.kind==='init'&&!started){
  started=true;inspectionOnly=m.inspectionOnly===true;language=m.lang||'en';buttonState();sectionButton.textContent=m.lang==='ar'?'عرض مقطعي':m.lang==='fr'?'Vue en coupe':'Section view';if(typeof m.code!=='string'||m.code.length>24000){fail('Invalid code');return;}
  try{
   if(m.unifiedBehavior&&JSON.stringify(m.unifiedBehavior).length>4000000)throw Error('Replay data budget exceeded');
   const url=URL.createObjectURL(new Blob([__WORKER_SOURCE__],{type:'text/javascript'}));
   worker=new Worker(url);URL.revokeObjectURL(url);
   const channel=new MessageChannel();port=channel.port1;
   port.onmessage=({data:d})=>{
    if(d?.kind==='error'){fail(typeof d.message==='string'?d.message:'Execution error',d.behavior_error);return;}
    if(d?.kind!=='done'||!Array.isArray(d.camera)||d.camera.length!==3||!d.camera.every(Number.isFinite))return;
    clearTimeout(watch);busy=false;
    // Distinct messages: CPU-only results are never reported as rendered pixels.
    if(inspectionOnly){tell(d.graph?'inspected':'inspection-ready',{progress:d.progress,...(d.graph?{graph:d.graph}:{})});flush();return;}
    showDebug(d.debug_cards);sectionButton.hidden=false;labelsOn=d.showLabels!==false;shellOn=!!d.autoCutaway;labelsButton.hidden=!(d.visual?.label_count>0);shellButton.hidden=!(d.visual?.shells?.length>0);buttonState();tell('rendered',{section:!!d.section,showLabels:labelsOn,autoCutaway:shellOn,visual:d.visual,camera:d.camera,progress:Number.isFinite(d.progress)?Math.max(0,Math.min(1,d.progress)):null,...(d.graph?{graph:d.graph}:{})});flush();
   };
   worker.onerror=()=>fail('Worker or graphics initialization failed');
   const off=canvas.transferControlToOffscreen();
   busy=true;watch=setTimeout(()=>fail('Execution time limit exceeded'),6000);
   worker.postMessage({kind:'init',canvas:off,width:Math.max(1,innerWidth),height:Math.max(1,innerHeight),code:m.code,progress:m.progress,inspectionOnly,unifiedBehavior:m.unifiedBehavior},[off,channel.port2]);
  }catch(e){fail(String(e.message||e));}
 }else if(m.kind==='progress')queue({progress:m.progress});
 else if(m.kind==='inspect')queue({inspect:true,camera:m.camera,progress:m.progress,section:m.section,showLabels:m.showLabels,autoCutaway:m.autoCutaway,causal:m.causal===true});
});
let drag=null;
canvas.addEventListener('pointerdown',e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);});
canvas.addEventListener('pointermove',e=>{if(!drag)return;queue({dx:drag[0]-e.clientX,dy:e.clientY-drag[1]});drag=[e.clientX,e.clientY];});
for(const event of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(event,()=>{drag=null;});
canvas.addEventListener('wheel',e=>{e.preventDefault();queue({wheel:e.deltaY});},{passive:false});
addEventListener('resize',()=>queue({width:Math.max(1,innerWidth),height:Math.max(1,innerHeight)}));
addEventListener('pagehide',()=>worker?.terminate());
tell('loaded');
