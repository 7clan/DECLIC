// Renderer-only inspection utilities. Physics and original materials stay intact.
import {fitDistance} from './studio3d-layout.mjs';
export function physicalMeshBounds(T,root){
 root.updateWorldMatrix(true,true);
 const box=new T.Box3();
 root.traverseVisible(o=>{
  if(!o.isMesh||!o.geometry||o.userData?.visualHelper)return;
  const mats=[].concat(o.material||[]);
  if(mats.length&&mats.every(m=>m.visible===false||m.opacity===0))return;
  if(!o.geometry.boundingBox)o.geometry.computeBoundingBox();
  if(o.geometry.boundingBox&&!o.geometry.boundingBox.isEmpty())box.union(o.geometry.boundingBox.clone().applyMatrix4(o.matrixWorld));
 });
 return box;
}
function equalBox(a,b,eps){
 return !a.isEmpty()&&!b.isEmpty()&&a.min.distanceTo(b.min)<=eps&&a.max.distanceTo(b.max)<=eps;
}
// AABB containment is an inspection heuristic, not evidence of hollow geometry.
export function detectInspectionShells(T,records,explicit=new Set(),driven=new Set()){
 const result=[];
 for(const outer of records){
  if(!outer.boxes.length||outer.boxes[0].isEmpty())continue;
  const b=outer.boxes[0],size=b.getSize(new T.Vector3()),eps=Math.max(1e-8,size.length()*1e-6);
  if(explicit.has(outer.id)){result.push({id:outer.id,reason:'explicit_enclosure',inner_ids:[]});continue;}
  if(driven.has(outer.id)||outer.boxes.some(q=>!equalBox(b,q,eps))||outer.matrices.some(m=>m.some((v,i)=>Math.abs(v-outer.matrices[0][i])>eps)))continue;
  const inner_ids=[];
  for(const inner of records){
   if(inner.id===outer.id||!inner.boxes.length||inner.boxes[0].isEmpty())continue;
   const moving=driven.has(inner.id)||inner.boxes.some(q=>!equalBox(inner.boxes[0],q,eps))||inner.matrices.some(m=>m.some((v,i)=>Math.abs(v-inner.matrices[0][i])>eps));
   if(!moving)continue;
   const contained=inner.boxes.filter(q=>!q.isEmpty()&&b.containsBox(q)&&q.getSize(new T.Vector3()).length()<size.length()*.95);
   if(contained.length>=2)inner_ids.push(inner.id);
  }
  if(inner_ids.length)result.push({id:outer.id,reason:'sampled_aabb_containment',inner_ids});
 }
 return result;
}
export function applyInspectionCutaway(meshes,opacity=.20){
 const saved=[],seen=new Set();
 try{
  for(const o of meshes){
   if(!o.isMesh||!o.material||seen.has(o))continue;
   seen.add(o);const original=o.material;
   const clones=[].concat(original).map(m=>{const c=m.clone();c.transparent=true;c.opacity=Math.min(m.opacity,opacity);c.depthWrite=false;c.needsUpdate=true;return c;});
   saved.push({o,original,clones});o.material=Array.isArray(original)?clones:clones[0];
  }
 }catch(e){restoreInspectionCutaway(saved);throw e;}
 return saved;
}
export function restoreInspectionCutaway(saved){
 for(const {o,original,clones} of saved){o.material=original;for(const m of clones)m.dispose();}
}
export function boxCorners(T,box){
 const out=[];for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z])out.push(new T.Vector3(x,y,z));return out;
}
export function fitPhysicalDistance(T,box,center,dir,fov,aspect,labels){
 const right=new T.Vector3(0,1,0).cross(dir).normalize(),up=dir.clone().cross(right).normalize();
 const corners=boxCorners(T,box).map(p=>{p.sub(center);return [p.dot(right)*(labels?1.55:1),p.dot(up),p.dot(dir)];});
 return fitDistance(corners,Math.tan(fov*Math.PI/360),aspect,1.12);
}
export function layoutMarginLabels(items,rect,width,height){
 const margin=8,gap=5,placed=[],groups=[[],[]],topLimit=margin+30,bottom=height-margin,maxVisible=8;
 if(!Number.isFinite(width)||!Number.isFinite(height)||width<2*margin+64||bottom-topLimit<14)return [];
 // Clip projected content to the viewport before calculating available margins.
 const left=Math.max(0,Math.min(width,rect.left)),right=Math.max(left,Math.min(width,rect.right));
 rect={left,right};
 const ranked=items.filter(x=>[x.x,x.y,x.w,x.h].every(Number.isFinite)&&x.w>0&&x.h>0).sort((a,b)=>(b.priority||0)-(a.priority||0)||a.id-b.id);
 // Allocate highest priority callouts first. Shrink width only to fit
 // available margin; never hide all just because a lower-priority label fails.
 for(const item of ranked){
  if(groups[0].length+groups[1].length>=maxVisible)break;
  const spaces=[rect.left-2*margin,width-rect.right-2*margin];
  const preferred=item.x<(rect.left+rect.right)/2?0:1;
  for(const side of [preferred,1-preferred]){
   const w=Math.min(item.w,spaces[side],width-2*margin),h=Math.max(14,item.h*w/item.w);
   const used=groups[side].reduce((n,x)=>n+x.h+gap,0);
   if(w<64||topLimit+used+h>bottom)continue;
   groups[side].push({...item,w,h});break;
  }
 }
 // On a narrow/zoomed viewport reserve a single readable edge callout;
 // this may overlap projected content but has no opaque background.
 if(!groups[0].length&&!groups[1].length&&ranked.length&&width>=88&&bottom-topLimit>=14){
  const item=ranked[0],w=Math.min(item.w,width-2*margin),h=Math.max(14,item.h*w/item.w);
  if(topLimit+h<=bottom)return [{...item,w,h,left:margin,top:topLimit,side:0,edge_fallback:true}];
 }
 for(let side=0;side<2;side++){
  const rows=groups[side].sort((a,b)=>a.y-b.y||a.id-b.id);
  let y=topLimit;
  for(let i=0;i<rows.length;i++){
   const item=rows[i],remaining=rows.slice(i+1).reduce((n,x)=>n+x.h+gap,0);
   const top=Math.max(y,Math.min(item.y-item.h/2,bottom-item.h-remaining));
   const x=side===0?rect.left-margin-item.w:rect.right+margin;
   const clamped=Math.max(margin,Math.min(width-margin-item.w,x));
   placed.push({...item,left:clamped,top,side});y=top+item.h+gap;
  }
 }
 return placed;
}

// Fixed-camera, geometry-only pixel probes. Never compare two different cameras.
export function motionPixelFraction(a,b,threshold=18){
 if(a.length!==b.length||!a.length||a.length%4!==0)throw Error('Invalid RGBA motion sample');
 let changed=0;
 for(let i=0;i<a.length;i+=4){
  if(Math.max(Math.abs(a[i]-b[i]),Math.abs(a[i+1]-b[i+1]),Math.abs(a[i+2]-b[i+2]))>=threshold)changed++;
 }
 return changed/(a.length/4);
}
export function selectMotionView(views){
 const ranked=views.filter(v=>v.differences.length>=2&&v.differences.every(d=>Number.isFinite(d)&&d>=0&&d<=1)).map(v=>{
  const sorted=[...v.differences].sort((a,b)=>b-a);
  return {...v,repeatable_motion:sorted[1],mean_motion:sorted.reduce((a,b)=>a+b,0)/sorted.length};
 });
 if(!ranked.length)return null;
 // Keep the earliest (default) view on ties. Require a substantial gain
 // over the default before changing it, not merely a one-frame flash.
 let best=ranked[0];
 for(const v of ranked.slice(1))if(v.repeatable_motion>best.repeatable_motion+1e-6)best=v;
 const baseline=ranked[0];
 if(best.repeatable_motion<baseline.repeatable_motion+.001)return baseline;
 return best;
}


// Keep labels fixed during playback while leader endpoints follow geometry.
// Recompute the layout when the camera, viewport, or visible label set changes.
export function stableMarginLabels(items,rect,width,height,prior=null){
 const signature=JSON.stringify([width,height,rect.left,rect.right,items.map(x=>[x.id,x.w,x.h,x.priority||0]).sort((a,b)=>a[0]-b[0])]);
 const by=new Map(items.map(x=>[x.id,x]));
 if(prior?.signature===signature){
  return {signature,items:prior.items.filter(x=>by.has(x.id)).map(x=>({...by.get(x.id),w:x.w,h:x.h,left:x.left,top:x.top,side:x.side,edge_fallback:x.edge_fallback}))};
 }
 return {signature,items:layoutMarginLabels(items,rect,width,height)};
}


// A presentation criterion only: avoid collapsing spatially disjoint parts
// into overlapping screen rectangles. Intersecting or nested world bounds are
// intentionally excluded; they may represent necessary physical interfaces.
export function disjointProjectionOverlap(T,boxes,camera){
 const entries=Object.entries(boxes).filter(([,b])=>b&&!b.isEmpty()).map(([id,b])=>{
  const p=boxCorners(T,b).map(v=>v.project(camera));
  const r={x0:Math.min(...p.map(v=>v.x)),x1:Math.max(...p.map(v=>v.x)),y0:Math.min(...p.map(v=>v.y)),y1:Math.max(...p.map(v=>v.y))};
  return {id,b,r,area:(r.x1-r.x0)*(r.y1-r.y0)};
 });
 const rows=[];
 for(let i=0;i<entries.length;i++)for(let j=i+1;j<entries.length;j++){
  const a=entries[i],b=entries[j];
  if(a.b.intersectsBox(b.b)||Math.min(a.area,b.area)<.0004)continue;
  const intersection=Math.max(0,Math.min(a.r.x1,b.r.x1)-Math.max(a.r.x0,b.r.x0))*Math.max(0,Math.min(a.r.y1,b.r.y1)-Math.max(a.r.y0,b.r.y0));
  rows.push({a:a.id,b:b.id,fraction:Math.min(1,intersection/Math.min(a.area,b.area))});
 }
 return {max_overlap:Math.max(0,...rows.map(r=>r.fraction)),pairs:rows,scope:'Projected AABB overlap of world-disjoint components; not pixel occlusion or scientific correctness'};
}
