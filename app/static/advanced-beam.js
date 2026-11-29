/* Independent educational FEM workspace; no generated executable code. */
(()=>{'use strict';
const host=document.createElement('section');host.className='panel';host.style.padding='20px';host.style.marginTop='18px';
document.getElementById('mechanics-workspace').append(host);
const add=(tag,txt,parent=host)=>{const x=document.createElement(tag);if(txt)x.textContent=txt;parent.append(x);return x};
add('h2','Advanced beam lab / Laboratoire avancé');
add('p','Educational linear FEM · multiple loads, supports, self-weight, stress, strain and deflection. Not for structural design.');
const presets={
 'Simply supported':{length:8,young_gpa:200,area:.02,inertia:.0001,depth:.2,density:0,udl:0,supports:[{x:0,kind:'pin'},{x:8,kind:'roller'}],loads:[{x:4,vertical:12}]},
 'Cantilever':{length:4,young_gpa:200,area:.02,inertia:.0001,depth:.2,density:0,udl:0,supports:[{x:0,kind:'fixed'}],loads:[{x:4,vertical:10,horizontal:2,couple:0}]},
 'Overhang / multiple loads':{length:8,young_gpa:200,area:.02,inertia:.0001,depth:.2,density:7850,udl:2,supports:[{x:1,kind:'pin'},{x:6,kind:'roller'}],loads:[{x:0,vertical:4},{x:3,vertical:8,couple:3},{x:8,vertical:6}]}};
const picker=add('select');picker.setAttribute('aria-label','Beam preset');Object.keys(presets).forEach(k=>picker.add(new Option(k,k)));
const settings=add('div');settings.style.display='grid';settings.style.gridTemplateColumns='repeat(auto-fit,minmax(145px,1fr))';settings.style.gap='10px';
const supportBox=add('div');const loadBox=add('div');
const preview=document.createElementNS('http://www.w3.org/2000/svg','svg');preview.setAttribute('viewBox','0 0 600 210');preview.setAttribute('role','img');preview.setAttribute('aria-label','Beam model preview');preview.style.width='100%';host.append(preview);
const details=add('details');add('summary','Advanced model JSON',details);
const label=add('label','Model parameters (JSON; downward kN, counterclockwise kN·m, horizontal rightward kN)',details);label.htmlFor='advanced-beam-input';
const input=add('textarea',null,details);input.id='advanced-beam-input';input.rows=15;input.style.width='100%';input.style.fontFamily='monospace';
let model=JSON.parse(JSON.stringify(presets[picker.value]));
function sync(){input.value=JSON.stringify(model,null,2);drawModel();output.replaceChildren();status.textContent='Model changed — calculate to update results.'}
function field(parent,name,value,change,min,max,step='any'){
 const label=add('label',name,parent);label.style.display='block';const n=add('input',null,label);n.type='number';n.step=step;n.value=value;if(min!==undefined)n.min=min;if(max!==undefined)n.max=max;n.style.width='100%';n.addEventListener('change',()=>{if(n.value.trim()&&Number.isFinite(Number(n.value)))change(Number(n.value));else n.value=value});return n
}
function modelButton(parent,name,fn){const b=add('button',name,parent);b.type='button';b.className='secondary-btn';b.onclick=fn;return b}
function drawModel(){
 preview.replaceChildren();if(!(model.length>0))return;const ns='http://www.w3.org/2000/svg',X=x=>40+520*x/model.length;
 const draw=(tag,attrs,txt)=>{const e=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,v));if(txt)e.textContent=txt;preview.append(e);return e};
 const line=(x1,y1,x2,y2,color='#556779',width=2)=>draw('line',{x1,y1,x2,y2,stroke:color,'stroke-width':width});
 const text=(x,y,txt)=>draw('text',{x,y,fill:'currentColor','text-anchor':'middle','font-size':11},txt);
 line(40,112,560,112,'#6358dc',7);text(300,203,model.length+' m');
 for(const s of model.supports){if(s.x<0||s.x>model.length)continue;const x=X(s.x);if(s.kind==='fixed'){line(x,85,x,142);for(let i=90;i<140;i+=10)line(x-10,i+5,x,i)}else{draw('polygon',{points:x+',118 '+(x-13)+',143 '+(x+13)+',143',fill:'#9ca8b6'});if(s.kind==='roller'){draw('circle',{cx:x-7,cy:149,r:4,fill:'#9ca8b6'});draw('circle',{cx:x+7,cy:149,r:4,fill:'#9ca8b6'})}}text(x,169,s.kind+' @ '+s.x+' m')}
 for(const p of model.loads){if(p.x<0||p.x>model.length)continue;const x=X(p.x);if(p.vertical){const top=p.vertical>0?55:108,end=p.vertical>0?108:55;line(x,top,x,end,'#ce5b50');draw('polygon',{points:x+','+end+' '+(x-5)+','+(end+(p.vertical>0?-9:9))+' '+(x+5)+','+(end+(p.vertical>0?-9:9)),fill:'#ce5b50'});text(x,49,p.vertical+' kN')}if(p.horizontal){line(x+(p.horizontal>0?-24:24),95,x,95,'#197d8d');draw('polygon',{points:x+',95 '+(x+(p.horizontal>0?-8:8))+',90 '+(x+(p.horizontal>0?-8:8))+',100',fill:'#197d8d'});text(x,83,p.horizontal+' kN H')}if(p.couple)text(x,25,'M '+p.couple+' kN·m')}
 if(model.udl||model.density){line(40,20,560,20,'#197d8d');for(let i=0;i<13;i++){const x=40+i*520/12;line(x,20,x,39,'#197d8d',1);draw('polygon',{points:x+',41 '+(x-3)+',36 '+(x+3)+',36',fill:'#197d8d'})}}
}
function renderEditor(){
 settings.replaceChildren();supportBox.replaceChildren();loadBox.replaceChildren();
 for(const [key,name,min,max] of [['length','Length (m)',.1,100],['young_gpa','Young modulus (GPa)',.001,1000],['area','Area (m²)',.000001,100],['inertia','Second moment I (m⁴)',.000000001,100],['depth','Depth (m)',.001,10],['density','Density (kg/m³)',0,30000],['udl','Uniform load (kN/m)',-10000,10000]]){const n=field(settings,name,model[key]??0,v=>{model[key]=v;sync()},min,max);n.id='advanced-'+key}
 add('h3','Supports / Appuis',supportBox);
 model.supports.forEach((item,i)=>{const r=add('div',null,supportBox);r.style.display='flex';r.style.gap='8px';r.style.alignItems='end';field(r,'Position '+(i+1)+' (m)',item.x,v=>{item.x=v;sync()},0,model.length);const lbl=add('label','Type',r),sel=add('select',null,lbl);['pin','roller','fixed'].forEach(k=>sel.add(new Option(k,k)));sel.value=item.kind;sel.onchange=()=>{item.kind=sel.value;sync()};modelButton(r,'Remove support '+(i+1),()=>{model.supports.splice(i,1);renderEditor();sync()})});
 const as=modelButton(supportBox,'Add support',()=>{if(model.supports.length>=8)return;model.supports.push({x:model.length/2,kind:'roller'});renderEditor();sync()});as.disabled=model.supports.length>=8;
 add('h3','Loads / Charges',loadBox);
 model.loads.forEach((item,i)=>{const r=add('div',null,loadBox);r.style.display='grid';r.style.gridTemplateColumns='repeat(auto-fit,minmax(100px,1fr))';r.style.gap='8px';for(const [k,n] of [['x','Position (m)'],['vertical','Downward (kN)'],['horizontal','Rightward (kN)'],['couple','CCW moment (kN·m)']])field(r,n+' '+(i+1),item[k]??0,v=>{item[k]=v;sync()},k==='x'?0:-100000,k==='x'?model.length:100000);modelButton(r,'Remove load '+(i+1),()=>{model.loads.splice(i,1);renderEditor();sync()})});
 const al=modelButton(loadBox,'Add load',()=>{if(model.loads.length>=12)return;model.loads.push({x:model.length/2,vertical:5,horizontal:0,couple:0});renderEditor();sync()});al.disabled=model.loads.length>=12;
 drawModel();
}
input.addEventListener('change',()=>{try{const v=JSON.parse(input.value);if(!Array.isArray(v.supports)||!Array.isArray(v.loads)||!Number.isFinite(v.length))throw Error('Invalid model');model=v;renderEditor();sync()}catch(e){status.textContent='Invalid model JSON: '+e.message}});
const run=add('button','Calculate / Calculer');run.className='primary-btn';const status=add('p');status.setAttribute('role','status');const output=add('div');
picker.onchange=()=>{model=JSON.parse(JSON.stringify(presets[picker.value]));renderEditor();sync();};renderEditor();sync();
run.onclick=async()=>{run.disabled=true;status.textContent='Calculating…';output.replaceChildren();try{
 const model=JSON.parse(input.value),r=await api('/api/lab/advanced-beam',{method:'POST',body:JSON.stringify(model)});
 for(const s of r.reactions)add('p','Support '+s.x+' m: Rx '+s.horizontal_kn.toFixed(3)+' kN · Ry '+s.vertical_kn.toFixed(3)+' kN · M '+s.moment_knm.toFixed(3)+' kN·m',output);
 for(const [key,name] of [['shear_kn','Shear (kN)'],['moment_knm','Moment (kN·m)'],['deflection_mm','Deflection (mm)'],['extreme_normal_stress_mpa','Extreme normal stress (MPa)'],['extreme_normal_strain','Extreme normal strain']]){
  const ys=r.samples.map(p=>p[key]);const max=Math.max(1e-12,...ys.map(Math.abs));add('h4',name+' · max |value| '+max.toPrecision(4),output);
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 600 140');svg.setAttribute('role','img');svg.setAttribute('aria-label',name);svg.style.width='100%';
  const draw=(tag,attrs)=>{const x=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>x.setAttribute(k,v));svg.append(x)};
  draw('line',{x1:20,x2:580,y1:70,y2:70,stroke:'#8493a5'});draw('polyline',{points:r.samples.map(p=>(20+560*p.x/model.length)+','+(70-58*p[key]/max)).join(' '),fill:'none',stroke:'#6358dc','stroke-width':2});output.append(svg);
 }
 status.textContent=r.assumptions;
 }catch(e){status.textContent=String(e.message||e);}finally{run.disabled=false;}};
})();
