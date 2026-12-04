// Declarative assembly inside the existing isolated worker. The schema is not
// a scientific correctness oracle. AABB diagnostics are advisory only.
import {spatialTools} from './studio3d-spatial.mjs';
import {buildBehavior} from './physical-behavior-runtime.mjs';
import {physicalMeshBounds,detectInspectionShells} from './studio3d-inspection.mjs';
export function bounds(T,root){
 root.updateWorldMatrix(true,true);
 const box=new T.Box3();
 root.traverseVisible(o=>{
  if(!(o.isMesh||o.isLine||o.isPoints)||!o.geometry)return;
  if(!o.geometry.boundingBox)o.geometry.computeBoundingBox();
  if(o.geometry.boundingBox&&!o.geometry.boundingBox.isEmpty())box.union(o.geometry.boundingBox.clone().applyMatrix4(o.matrixWorld));
 });
 return box;
}
export function snap(T,child,childVisual,target,targetVisual,attachment){
 const {face,gap=0}=attachment;let delta;
 child.updateWorldMatrix(true,true);target.updateWorldMatrix(true,true);
 if(face==='anchor'){
  const a=child.localToWorld(new T.Vector3(...attachment.child_anchor));
  const b=target.localToWorld(new T.Vector3(...attachment.target_anchor));
  delta=b.sub(a);
 }else{
  const a=bounds(T,childVisual),b=bounds(T,targetVisual);
  if(a.isEmpty()||b.isEmpty())throw Error('Attachment requires geometry; use anchor for empty assembly groups');
  delta=b.getCenter(new T.Vector3()).sub(a.getCenter(new T.Vector3()));
  const map={top:['y',1],bottom:['y',-1],right:['x',1],left:['x',-1],front:['z',1],back:['z',-1]};
  if(face!=='center'){
   const [axis,sign]=map[face];
   delta[axis]=sign>0?b.max[axis]+gap-a.min[axis]:b.min[axis]-gap-a.max[axis];
  }
 }
 const world=child.getWorldPosition(new T.Vector3()).add(delta);
 child.position.copy(child.parent?child.parent.worldToLocal(world):world);
}
function mesh(T,s,helpers){
 const material=new T.MeshStandardMaterial({color:s.color,transparent:s.opacity<1,opacity:s.opacity,side:T.DoubleSide});
 const constructors={box:()=>new T.BoxGeometry(...s.size),sphere:()=>new T.SphereGeometry(s.radius,32,24),cylinder:()=>new T.CylinderGeometry(s.radius,s.radius,s.height,32),cone:()=>new T.ConeGeometry(s.radius,s.height,32),torus:()=>new T.TorusGeometry(s.radius,s.tube_radius,16,48)};
 const o=s.kind==='hollowCylinder'?helpers.hollowCylinder([0,-s.height/2,0],[0,s.height/2,0],s.radius,s.inner_radius,material,{attach:false}):new T.Mesh(constructors[s.kind](),material);
 o.position.set(...s.offset);o.rotation.set(...s.rotation);return o;
}
// Versioned, component-local PRNG: the same component gets the same layout
// in separate workers, independent of assembly order and unrelated random calls.
// This shadows only Math inside authored geometry modules; the host Math and
// Three.js internals retain their normal behavior. Not a scientific RNG.
function componentMath(id){
 let state=2166136261;
 for(const ch of 'structural-geometry-v1:'+id){
  state=Math.imul(state^ch.codePointAt(0),16777619)>>>0;
 }
 const scoped=Object.create(Math);
 Object.defineProperty(scoped,'random',{value:()=>{
  state=(state+0x6D2B79F5)>>>0;
  let t=state;
  t=Math.imul(t^(t>>>15),t|1);
  t^=t+Math.imul(t^(t>>>7),t|61);
  return ((t^(t>>>14))>>>0)/4294967296;
 }});
 return Object.freeze(scoped);
}
export function assembleGraph(T,scene,api,data){
 const parts=Object.create(null),visuals=Object.create(null);
 const geometryCapabilities=[];
 const model=new T.Group();model.name='structural-model';scene.add(model);
 for(const p of data.parts){
  const group=new T.Group(),visual=new T.Group(),owned=new Set();
  group.name=p.id;visual.name='geometry';group.add(visual);
  const parent=p.parent_id?parts[p.parent_id]:model;
  if(!parent||parts[p.id])throw Error('Invalid graph order or duplicate component');
  parent.add(group);group.rotation.set(...p.rotation);
  if(!p.attachment)group.position.set(...p.local_offset);
  const helpers={...api,...spatialTools(T,{onCreate:o=>owned.add(o)}),expose:api.expose,cutaway:api.cutaway};
  // Trusted runtime receipts report successful helper invocations, not mesh correctness.
  const counts=Object.create(null);
  for(const name of ['revolve','sweep','extrude','indexedMesh','alignY','segment','expose','cutaway']){
   const original=helpers[name];if(typeof original!=='function')continue;
   helpers[name]=(...args)=>{try{const result=original(...args);counts[name]=(counts[name]||0)+1;return result;}catch(error){throw new Error('Geometry component '+p.id+' helper '+name+': '+String(error?.message||error).slice(0,300));}};
  }
  geometryCapabilities.push({id:p.id,calls:counts});
  const local=Object.freeze(helpers);
  for(const s of p.shapes)visual.add(mesh(T,s,local));
  if(p.module_code.trim()){
   const fn=new Function('THREE','group','api','Math','"use strict";\n'+p.module_code);
   let result;try{result=fn(T,visual,local,componentMath(p.id));}catch(error){throw new Error('Geometry component '+p.id+' module: '+String(error?.message||error).slice(0,500));}
   if(result?.isObject3D&&!result.parent)visual.add(result);
   for(const o of owned)if(!o.parent)visual.add(o);
  }
  if(p.physical&&bounds(T,visual).isEmpty())throw Error('Geometry component '+p.id+' module: No geometry constructed for '+p.id);
  parts[p.id]=group;visuals[p.id]=visual;
  if(p.attachment){
   const target=parts[p.attachment.target_id],targetVisual=visuals[p.attachment.target_id];
   if(!target||target===group)throw Error('Unknown attachment target');
   snap(T,group,visual,target,targetVisual,p.attachment);
   group.position.add(new T.Vector3(...p.local_offset));
  }
  // An AI-supplied enclosure hint is not an authored clipping operation.
  // Keep it for optional inspection candidate discovery, never mutate the
  // component's materials or register a camera-facing clipping plane here.
  // Explicit api.expose/cutaway calls inside authored modules remain distinct.
  if(p.label||p.physical){
   const fallback=!p.label;
   // Stable ID text is a fallback, not an invented translation.
   const text=p.label||p.id.replace(/_/g," ");
   let depth=0;for(let q=parent;q&&q!==model;q=q.parent)depth++;
   api.label(text,group,[0,.5,0],visual,{priority:(p.physical?100:0)-depth*5,fallback});
  }
 }
 Object.freeze(parts);
 // Capture the real assembled rest pose, including attachment snapping and
 // nested transforms. Bounds refer only to each component's own visual tree.
 model.updateMatrixWorld(true);
 const rest_frames=Object.entries(parts).map(([id,o])=>{
  const inverse=o.matrixWorld.clone().invert(),box=new T.Box3();
  visuals[id].traverse(n=>{
   if(!(n.isMesh||n.isLine||n.isPoints)||!n.geometry)return;
   if(!n.geometry.boundingBox)n.geometry.computeBoundingBox();
   if(n.geometry.boundingBox&&!n.geometry.boundingBox.isEmpty())
    box.union(n.geometry.boundingBox.clone().applyMatrix4(inverse.clone().multiply(n.matrixWorld)));
  });
  return {id,matrix_world:o.matrixWorld.toArray(),local_bounds:box.isEmpty()?null:{min:box.min.toArray(),max:box.max.toArray()}};
 });
 const saved=[];model.traverse(o=>saved.push([o,o.position.clone(),o.quaternion.clone(),o.scale.clone(),o.visible]));
 const behavior=data.behavior?buildBehavior(T,parts,data.behavior):null;
 const motion=behavior?null:new Function('THREE','parts','api','p','"use strict";\n'+data.motion_code);
 const hybrid=data.motion_mode==='ai_authored_transform_only';
 const solved=data.motion_mode==='declarative_rigid_pose_tracks';
 const tracks=data.declarative_pose_tracks;
 if(solved){
  if(behavior||data.motion_code||!tracks||typeof tracks!=='object'||Array.isArray(tracks)||!Object.keys(tracks).length||Object.keys(tracks).length>64)throw Error('Invalid solved pose mode');
  for(const [id,rows] of Object.entries(tracks)){
   if(!parts[id]||!Array.isArray(rows)||rows.length!==81||rows.some(r=>!Array.isArray(r)||r.length!==7||!r.every(Number.isFinite)||Math.abs(Math.hypot(...r.slice(3))-1)>1e-6))throw Error('Invalid rigid body track '+id);
  }
 }else if(tracks!==undefined)throw Error('Pose tracks require explicit solved mode');
 function applySolved(p){
  const at=Math.max(0,Math.min(80,p*80)),i=Math.min(79,Math.floor(at)),t=at-i;
  for(const [id,rows] of Object.entries(tracks)){
   const a=rows[i],b=rows[i+1],o=parts[id];
   o.position.set(...a.slice(0,3).map((v,k)=>v+(b[k]-v)*t));
   o.quaternion.set(...a.slice(3)).normalize().slerp(new T.Quaternion(...b.slice(3)).normalize(),t);
  }
 }
 if(hybrid&&behavior)throw Error('Hybrid must not contain compiled library motion');
 // Only poses cross the boundary from disposable transform hierarchy to
 // actual model. Generated animation never receives the real mesh objects.
 function applyHybrid(p){
  const proxyRoot=new T.Group(),proxy=Object.create(null);
  model.updateMatrixWorld(true);model.matrixWorld.decompose(proxyRoot.position,proxyRoot.quaternion,proxyRoot.scale);
  for(const spec of data.parts){
   const o=parts[spec.id],q=new T.Group();
   q.name=spec.id;q.position.copy(o.position);q.rotation.order=o.rotation.order;q.quaternion.copy(o.quaternion);q.scale.copy(o.scale);q.visible=o.visible;
   (spec.parent_id?proxy[spec.parent_id]:proxyRoot).add(q);proxy[spec.id]=q;
  }
  proxyRoot.updateMatrixWorld(true);
  // Compatibility with read-only Map-style lookup, without altering enumeration
  // or exposing real meshes. Real component IDs always take precedence.
  const entries=()=>Object.entries(proxy);
  const methods={get:id=>proxy[id],has:id=>Object.prototype.hasOwnProperty.call(proxy,id),keys:()=>Object.keys(proxy).values(),values:()=>Object.values(proxy).values(),entries:()=>entries().values()};
  for(const [key,fn] of Object.entries(methods))if(!Object.prototype.hasOwnProperty.call(proxy,key))Object.defineProperty(proxy,key,{value:fn,enumerable:false});
  motion(T,Object.freeze(proxy),Object.freeze({}),p);
  for(const spec of data.parts){
   const o=parts[spec.id],q=proxy[spec.id],parent=spec.parent_id?proxy[spec.parent_id]:proxyRoot;
   if(q.parent!==parent)throw Error('AI motion must preserve transform hierarchy: '+spec.id);
   const nums=[...q.position.toArray(),...q.quaternion.toArray(),...q.scale.toArray()];
   if(!nums.every(Number.isFinite)||q.quaternion.lengthSq()<1e-20)throw Error('Nonfinite or invalid AI pose: '+spec.id);
   o.position.copy(q.position);o.quaternion.copy(q.quaternion);o.scale.copy(q.scale);o.visible=Boolean(q.visible);
  }
 }
 let behaviorFrame=null,currentProgress=0;
 const update=p=>{
  currentProgress=p;
  for(const [o,pos,q,scale,visible] of saved){o.position.copy(pos);o.quaternion.copy(q);o.scale.copy(scale);o.visible=visible;}
  if(solved)applySolved(p);else if(behavior)behaviorFrame=behavior.update(p);else if(hybrid)applyHybrid(p);else motion(T,parts,api,p);
  model.updateMatrixWorld(true);
 };
 const full=new T.Box3();
 const physical=data.parts.filter(p=>p.physical);
 const records=physical.map(p=>({id:p.id,boxes:[],matrices:[]}));
 // Fit sampled physical meshes, not labels or transform-only helpers.
 for(let i=0;i<=12;i++){
  update(i/12);
  for(const rec of records){const b=physicalMeshBounds(T,visuals[rec.id]);rec.boxes.push(b);rec.matrices.push(parts[rec.id].matrixWorld.toArray());full.union(b);}
 }
 update(0);
 if(full.isEmpty())full.union(bounds(T,model));
 const shells=detectInspectionShells(T,records,new Set(physical.filter(p=>p.expose).map(p=>p.id)),new Set((data.behavior?.constraints||[]).map(c=>c.target_component_id)));
 const inspectionMeshes=[];for(const item of shells)visuals[item.id].traverse(o=>{if(o.isMesh)inspectionMeshes.push(o);});
 if(!full.isEmpty()){const sphere=full.getBoundingSphere(new T.Sphere());api.bounds(sphere.center.toArray(),Math.max(.01,sphere.radius),[full.min.toArray(),full.max.toArray()]);}
 function inspect(causal=false){
  const inventory=Object.entries(visuals).map(([id,o])=>{
   let meshes=0,geometryObjects=0;
   o.traverse(n=>{
    if(n.geometry&&(n.isMesh||n.isLine||n.isPoints)){geometryObjects++;if(n.isMesh)meshes++;}
   });
   return {id,meshes,geometry_objects:geometryObjects};
  });
  const entries=Object.entries(visuals).map(([id,o])=>[id,bounds(T,o)]);
  const boxes=entries.filter(([,b])=>!b.isEmpty());
  const union=new T.Box3();let sum=0;
  const info=boxes.map(([id,b])=>{
   union.union(b);const size=b.getSize(new T.Vector3());sum+=size.x*size.y*size.z;
   const overlaps=boxes.filter(([other,q])=>other!==id&&b.intersectsBox(q)).map(([other])=>other);
   return {id,min:b.min.toArray(),max:b.max.toArray(),overlaps};
  });
  const size=union.isEmpty()?new T.Vector3():union.getSize(new T.Vector3());
  const overall=size.x*size.y*size.z;
  const measured_spans=[];
  for(const [id,visual] of Object.entries(visuals)){
   const inverse=parts[id].matrixWorld.clone().invert();
   visual.traverse(o=>{if(o.isMesh&&o.geometry?.type==='CylinderGeometry'){
    const h=o.geometry.parameters.height,m=inverse.clone().multiply(o.matrixWorld);
    if(Number.isFinite(h)&&h>0)measured_spans.push({id,a:new T.Vector3(0,-h/2,0).applyMatrix4(m).toArray(),b:new T.Vector3(0,h/2,0).applyMatrix4(m).toArray()});
   }});
  }
  return {inventory,parts:info,rest_frames,measured_spans,geometry_capabilities:geometryCapabilities.map(r=>({id:r.id,calls:{...r.calls}})),...(causal&&behavior?{causal_audit:behavior.causalAudit(currentProgress)}:{}),...(hybrid||solved?{motion_mode:data.motion_mode}:{}),...(behavior||hybrid||solved?{behavior:behaviorFrame,transforms:Object.entries(parts).map(([id,o])=>({id,position:o.getWorldPosition(new T.Vector3()).toArray(),quaternion:o.getWorldQuaternion(new T.Quaternion()).toArray(),scale:o.getWorldScale(new T.Vector3()).toArray(),visible:o.visible}))}:{}),sum_aabb_volume:sum,overall_aabb_volume:overall,isolated_ids:info.filter(x=>!x.overlaps.length).map(x=>x.id),note:'AABB overlaps and volumes are not mesh occupancy or proof of missing parts.'};
 }
 return {update,inspect,parts,inspectionMeshes,inspectionShells:shells};
}
