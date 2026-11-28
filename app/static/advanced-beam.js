/* Independent educational FEM workspace; no generated executable code. */
(()=>{'use strict';
const host=document.createElement('section');host.className='panel';host.style.padding='20px';host.style.marginTop='18px';
document.getElementById('view-lab').append(host);
const add=(tag,txt,parent=host)=>{const x=document.createElement(tag);if(txt)x.textContent=txt;parent.append(x);return x};
add('h2','Advanced beam lab / Laboratoire avancé');
add('p','Educational linear FEM · multiple loads, supports, self-weight, stress, strain and deflection. Not for structural design.');
const presets={
 'Simply supported':{length:8,young_gpa:200,area:.02,inertia:.0001,depth:.2,density:0,udl:0,supports:[{x:0,kind:'pin'},{x:8,kind:'roller'}],loads:[{x:4,vertical:12}]},
 'Cantilever':{length:4,young_gpa:200,area:.02,inertia:.0001,depth:.2,density:0,udl:0,supports:[{x:0,kind:'fixed'}],loads:[{x:4,vertical:10,horizontal:2,couple:0}]},
 'Overhang / multiple loads':{length:8,young_gpa:200,area:.02,inertia:.0001,depth:.2,density:7850,udl:2,supports:[{x:1,kind:'pin'},{x:6,kind:'roller'}],loads:[{x:0,vertical:4},{x:3,vertical:8,couple:3},{x:8,vertical:6}]}};
const picker=add('select');picker.setAttribute('aria-label','Beam preset');Object.keys(presets).forEach(k=>picker.add(new Option(k,k)));
const label=add('label','Model parameters (JSON; downward kN, counterclockwise kN·m, horizontal rightward kN)');label.htmlFor='advanced-beam-input';
const input=add('textarea');input.id='advanced-beam-input';input.rows=15;input.style.width='100%';input.style.fontFamily='monospace';input.value=JSON.stringify(presets[picker.value],null,2);
const run=add('button','Calculate / Calculer');run.className='primary-btn';const status=add('p');status.setAttribute('role','status');const output=add('div');
picker.onchange=()=>{input.value=JSON.stringify(presets[picker.value],null,2);output.replaceChildren();status.textContent='';};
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
