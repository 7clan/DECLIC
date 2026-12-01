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
 const corners=boxCorners(T,box).map(p=>{p.sub(center);return [p.dot(right)*(labels?1.85:1),p.dot(up),p.dot(dir)];});
 return fitDistance(corners,Math.tan(fov*Math.PI/360),aspect,1.12);
}
export function layoutMarginLabels(items,rect,width,height){
 const margin=8,gap=5,placed=[],groups=[[],[]];
 for(const item of items){
  const left=rect.left-margin,right=width-margin-rect.right;
  let side=item.x<(rect.left+rect.right)/2?0:1;
  if((side===0?left:right)<item.w+margin)side=1-side;
  if((side===0?left:right)<item.w+margin)continue;
  groups[side].push(item);
 }
 for(let side=0;side<2;side++){
  const rows=groups[side].sort((a,b)=>a.y-b.y||a.id-b.id);
  let y=margin+30;
  for(let i=0;i<rows.length;i++){
   const item=rows[i],remaining=rows.slice(i+1).reduce((n,x)=>n+x.h+gap,0);
   if(y+item.h>height-margin)break;
   const top=Math.max(y,Math.min(item.y-item.h/2,height-margin-item.h-remaining));
   if(top+item.h>height-margin)continue;
   const x=side===0?Math.max(margin,rect.left-margin-item.w):rect.right+margin;
   if(x<margin||x+item.w>width-margin)continue;
   placed.push({...item,left:x,top,side});y=top+item.h+gap;
  }
 }
 return placed;
}
