import * as T from 'three';
// Labels are presentation only. Anchor to compiled geometry nodes; no pose changes.
export function componentLabels(host,nodes,items,basisInverse,{lesson=false}={}){
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),toggle=document.createElement('button');
 svg.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:2;overflow:hidden';
 svg.setAttribute('aria-label','Source-grounded component labels');svg.classList.add('studio3d-leaders');
 toggle.type='button';toggle.textContent='Hide labels';toggle.id='studio-reference-label-toggle';
 toggle.style.cssText='position:absolute;top:36px;right:8px;z-index:4;font:12px system-ui';
 let enabled=true,latest=[],active=null;
 const entries=items.filter(r=>nodes.has(r.geom)&&typeof r.label==='string');const original=entries.map(r=>({...r}));let compare=false;
 function make(tag,attrs={}){const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));return e;}
 if(entries.length){host.append(svg,toggle);}
 toggle.onclick=()=>{enabled=!enabled;svg.style.display=enabled?'':'none';toggle.textContent=enabled?'Hide labels':'Show labels';};
 function render(camera){
  if(!entries.length)return;
  const w=host.clientWidth,h=host.clientHeight;svg.setAttribute('viewBox','0 0 '+w+' '+h);svg.replaceChildren();
  camera.updateMatrixWorld();const rows=[];
  for(const r of entries){const p=nodes.get(r.geom).getWorldPosition(new T.Vector3()),s=p.clone().project(camera);
   rows.push({r,source:p.clone().applyMatrix4(basisInverse).toArray(),x:(s.x+1)*w/2,y:(1-s.y)*h/2,visible:s.z>=-1&&s.z<=1&&Math.abs(s.x)<=1&&Math.abs(s.y)<=1});
  }
  const drawn=new Set(),usedGroups=new Set();
  const groupKey=a=>compare?(a.r.display_group||'')+'|'+a.r.label.trim().toLocaleLowerCase():(a.r.display_name||a.r.label).trim().toLocaleLowerCase();
  const display=a=>lesson?(a.r.display_name||a.r.label):a.r.label;
  const eligible=lesson?rows.filter(a=>a.visible&&(!active||active.has(a.r.geom))).filter(a=>{const k=groupKey(a);if(usedGroups.has(k))return false;usedGroups.add(k);return true;}):rows.filter(a=>a.visible);
  for(const side of [0,1]){
   const candidates=eligible.filter(a=>(a.x<w/2?0:1)===side);
   const top=65,bottom=Math.max(top,h-35),gap=lesson?34:20;
   // Limit only simultaneous visible callouts to the available screen space.
   // All labels and anchors remain in the track and component guide.
   const capacity=h<100?0:Math.min(lesson?3:Infinity,Math.floor((bottom-top)/gap)+1);
   const group=(lesson?candidates.slice(0,capacity):candidates.length<=capacity?candidates:capacity===0?[]:capacity===1?[candidates[Math.floor(candidates.length/2)]]:Array.from({length:capacity},(_,i)=>candidates[Math.round(i*(candidates.length-1)/(capacity-1))])).sort((a,b)=>a.y-b.y);
   for(const a of group)drawn.add(a.r.geom);
   let prev=top-gap;
   for(const a of group){a.ly=Math.max(top,a.y,prev+gap);prev=a.ly;}
   for(let i=group.length-1;i>=0;i--){group[i].ly=Math.min(group[i].ly,bottom-(group.length-1-i)*gap);}
   for(const a of group){
    const tx=side?w-10:10,anchor=side?'end':'start',tw=Math.min(w*.40,Math.max(40,display(a).length*6.2+12)),edge=side?tx-tw:tx+tw;
    const g=make('g',{'data-label-geom':a.r.geom});const tooltip=make('title');tooltip.textContent=a.r.explanation+(a.r.page?' · p. '+a.r.page:'');g.append(tooltip);
    g.append(make('path',{d:'M'+a.x+' '+a.y+' L'+edge+' '+(a.ly-4),stroke:'#64748b','stroke-width':1.2,fill:'none'}));
    g.append(make('circle',{cx:a.x,cy:a.y,r:2.6,fill:'#334155',stroke:'#fff','stroke-width':.8}));
    g.append(make('rect',{x:side?tx-tw:tx-3,y:a.ly-15,width:tw+3,height:19,rx:3,fill:'#ffffff',opacity:.92}));
    const t=make('text',{x:tx,y:a.ly-2,'text-anchor':anchor,'font-family':'system-ui, sans-serif','font-size':11,'font-weight':600,fill:'#172b46'});t.textContent=display(a);g.append(t);svg.append(g);const measured=t.getComputedTextLength();if(measured>tw-8){t.setAttribute('textLength',String(tw-8));t.setAttribute('lengthAdjust','spacingAndGlyphs');}
   }
  }
  latest=rows.map(a=>({geom:a.r.geom,label:a.r.label,displayGroup:groupKey(a),displayName:display(a),sourceAnchor:a.source,visible:enabled&&drawn.has(a.r.geom),inFrustum:a.visible,screen:[a.x,a.y]}));
 }
 return {render,setEntries(labels,reset=false,distinguish=false){compare=distinguish;if(reset){entries.splice(0,entries.length,...original);}for(const r of labels||[]){if(!nodes.has(r.geom)||typeof r.label!=='string')continue;const i=entries.findIndex(x=>x.geom===r.geom);if(i<0)entries.push(r);else entries[i]=r;}if(entries.length&&!svg.isConnected)host.append(svg,toggle);},setActive(ids){active=Array.isArray(ids)?new Set(ids):null;},summary:()=>latest,dispose(){svg.remove();toggle.remove();}};
}
