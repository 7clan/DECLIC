// Declarative assembly inside the existing isolated worker. The schema is not
// a scientific correctness oracle. AABB diagnostics are advisory only.
import {spatialTools} from './studio3d-spatial.mjs';
import {compileFragment} from './scene-compatibility.mjs';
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
 const constructors={box:()=>new T.BoxGeometry(...s.size),sphere:()=>new T.SphereGeometry(s.radius,32,24),cylinder:()=>new T.CylinderGeometry(s.radius,s.radius,s.height,32),cone:()=>new T.ConeGeometry(s.radius,s.height,32),torus:()=>new T.TorusGeometry(s.radius,s.tube_radius,16,48),ellipsoid:()=>new T.SphereGeometry(1,32,24),taperedCylinder:()=>new T.CylinderGeometry(s.top_radius,s.bottom_radius,s.height,48),capsule:()=>new T.CapsuleGeometry(s.radius,s.length,8,24)};
 let o;
 if(s.kind==='hollowCylinder')o=helpers.hollowCylinder([0,-s.height/2,0],[0,s.height/2,0],s.radius,s.inner_radius,material,{attach:false});
 else if(s.kind==='revolvedProfile')o=helpers.revolve(s.profile,material,{attach:false});
 else if(s.kind==='extrudedProfile')o=helpers.extrude(s.profile,s.depth,material,{holes:s.holes,attach:false});
 else if(s.kind==='variableSweep')o=helpers.variableSweep(s.points,s.radii,material,{caps:s.caps,subdivisions:s.subdivisions,radialSegments:16,attach:false});
 else if(s.kind==='indexedSurface')o=helpers.indexedMesh(s.vertices,s.triangles,material,{attach:false});
 else if(constructors[s.kind])o=new T.Mesh(constructors[s.kind](),material);
 else throw Error('Unsupported typed geometry '+s.kind);
 if(s.kind==='ellipsoid')o.scale.set(...s.radii);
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
 const geometryCapabilities=[],compatibilityReceipts=[],attachmentReceipts=[];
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
  for(const name of ['ellipticLoft','ellipticLoftSmooth','revolve','sweep','variableSweep','extrude','indexedMesh','alignY','segment','expose','cutaway']){
   const original=helpers[name];if(typeof original!=='function')continue;
   helpers[name]=(...args)=>{try{const result=original(...args);counts[name]=(counts[name]||0)+1;return result;}catch(error){throw new Error('Geometry component '+p.id+' helper '+name+': '+String(error?.message||error).slice(0,300));}};
  }
  geometryCapabilities.push({id:p.id,calls:counts});
  const local=Object.freeze(helpers);
  for(const s of p.shapes)visual.add(mesh(T,s,local));
  if(p.module_code.trim()){
   let result;try{
    const compiled=compileFragment(p.module_code,['THREE','group','api','Math']);
    compatibilityReceipts.push({component_id:p.id,form:compiled.form});
    result=compiled.fn(T,visual,local,componentMath(p.id));
   }catch(error){throw new Error('Geometry component '+p.id+' module: '+String(error?.message||error).slice(0,500));}
   if(result?.isObject3D&&!result.parent)visual.add(result);
   for(const o of owned)if(!o.parent)visual.add(o);
  }
  if(p.physical&&bounds(T,visual).isEmpty())throw Error('Geometry component '+p.id+' module: No geometry constructed for '+p.id);
  parts[p.id]=group;visuals[p.id]=visual;
  if(p.attachment){
   const target=parts[p.attachment.target_id],targetVisual=visuals[p.attachment.target_id];
   if(!target||target===group)throw Error('Unknown attachment target');
   // A direct parent offset that exactly repeats an explicit nonzero parent
   // anchor is redundant placement, not a second displacement. Only collapse
   // this unambiguous zero-gap case; preserve intentional offsets otherwise.
   const a=p.attachment,off=p.local_offset;
   const explicitDuplicate=a.target_id===p.parent_id&&a.face!=='anchor'&&(a.gap??0)===0&&
     Array.isArray(a.child_anchor)&&a.child_anchor.every(x=>x===0)&&Array.isArray(a.target_anchor)&&
     off.some(x=>x!==0)&&off.every((x,i)=>x===a.target_anchor[i]);
   if(explicitDuplicate){
    snap(T,group,visual,target,targetVisual,{...a,face:'anchor'});
    attachmentReceipts.push({id:p.id,target_id:a.target_id,mode:'redundant_parent_offset_collapsed_to_anchor',original_face:a.face,offset:off});
   }else{
    snap(T,group,visual,target,targetVisual,a);
    group.position.add(new T.Vector3(...off));
   }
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
 let motion=null,motionForm=null;
 if(!behavior){try{const compiled=compileFragment(data.motion_code,['THREE','parts','api','p']);motion=compiled.fn;motionForm=compiled.form;}catch(error){throw Error('Motion compile: '+String(error?.message||error).slice(0,400));}}
 const hybrid=data.motion_mode==='ai_authored_transform_only';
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
  // Read-only Map-style lookup compatibility on disposable transform groups.
  const methods={get:id=>proxy[id],has:id=>Object.prototype.hasOwnProperty.call(proxy,id),keys:()=>Object.keys(proxy).values(),values:()=>Object.values(proxy).values(),entries:()=>Object.entries(proxy).values()};
  for(const [key,fn] of Object.entries(methods))if(!Object.prototype.hasOwnProperty.call(proxy,key))Object.defineProperty(proxy,key,{value:fn,enumerable:false});
  try{motion(T,Object.freeze(proxy),Object.freeze({}),p);}catch(error){throw Error('Motion execution at '+p+': '+String(error?.message||error).slice(0,350));}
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
  if(behavior)behaviorFrame=behavior.update(p);else if(hybrid)applyHybrid(p);else motion(T,parts,api,p);
  model.updateMatrixWorld(true);
 };
 let motionPreflight=null;
 // Only explicit declared physical constraints are measured as invariants.
 // No assumed contacts, no proxy-based rejection of custom geometry.
 if(data.motion_preflight){
  const declared=data.motion_preflight.invariants||[],checks=[];
  const vec=x=>new T.Vector3(...x);
  const point=a=>parts[a.component_id].localToWorld(vec(a.local_point));
  const extent=id=>{
   const b=rest_frames.find(f=>f.id===id)?.local_bounds;
   return b?Math.max(1e-7,vec(b.max).distanceTo(vec(b.min))):1;
  };
  const rest=new Map(rest_frames.map(f=>[f.id,new T.Matrix4().fromArray(f.matrix_world)]));
  for(const c of declared){
   let tol,reference;
   if(c.kind==='fixed_pose'){
    if(!rest.has(c.component_id))throw Error('Unknown invariant component');
    tol=Math.max(1e-7,extent(c.component_id)*1e-6);
    reference=rest.get(c.component_id).toArray();
   }else{
    if(!rest.has(c.a.component_id)||!rest.has(c.b.component_id))throw Error('Unknown invariant anchor owner');
    tol=Math.max(1e-7,Math.min(extent(c.a.component_id),extent(c.b.component_id))*1e-6);
    reference=c.kind==='constant_anchor_distance'?vec(c.a.local_point).applyMatrix4(rest.get(c.a.component_id)).distanceTo(vec(c.b.local_point).applyMatrix4(rest.get(c.b.component_id))):0;
   }
   checks.push({kind:c.kind,component_id:c.component_id??null,anchor_a:c.a?.id??null,anchor_b:c.b?.id??null,evidence:c.evidence,tolerance:tol,reference,observations:0,violations:0,max_error:0,first_violation_phase:null});
  }
  let phases=0;const invalid=[],visibility=new Set(),collapsed=new Set();
  for(let i=0;i<=80;i++){
   const p=i/80;update(p);phases++;
   for(const [id,o] of Object.entries(parts)){
    if(!o.matrixWorld.elements.every(Number.isFinite))invalid.push({id,phase:p});
    if(!o.visible)visibility.add(id);
    if(Math.abs(o.matrixWorld.determinant())<1e-15)collapsed.add(id);
   }
   for(let j=0;j<checks.length;j++){
    const c=declared[j],r=checks[j];let error,bad;
    if(c.kind==='fixed_pose'){
     const m=parts[c.component_id].matrixWorld.elements,ref=r.reference;
     const translation=Math.hypot(m[12]-ref[12],m[13]-ref[13],m[14]-ref[14]);
     const linear=Math.max(...[0,1,2,4,5,6,8,9,10].map(k=>Math.abs(m[k]-ref[k])));
     error=translation;bad=translation>r.tolerance||linear>1e-6||!Number.isFinite(linear);
     r.max_linear_error=Math.max(r.max_linear_error||0,linear);
    }else{
     error=Math.abs(point(c.a).distanceTo(point(c.b))-r.reference);
     bad=error>r.tolerance;
    }
    r.observations++;
    if(Number.isFinite(error))r.max_error=Math.max(r.max_error,error);
    if(bad||!Number.isFinite(error)){r.violations++;if(r.first_violation_phase===null)r.first_violation_phase=p;}
   }
  }
  update(0);
  motionPreflight={status:invalid.length||checks.some(c=>c.violations)?'violated':checks.length?'measured_declared_checks_pass':'measured_no_source_invariants',phases,checks,nonfinite_transforms:invalid.slice(0,64),nonfinite_count:invalid.length,visibility_review:[...visibility],collapsed_transform_review:[...collapsed],scientific_certification:false};
 }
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
  return {inventory,parts:info,rest_frames,attachment_receipts:attachmentReceipts,...(motionPreflight?{motion_preflight:motionPreflight}:{}),compatibility:{geometry:compatibilityReceipts,motion_form:motionForm},geometry_capabilities:geometryCapabilities.map(r=>({id:r.id,calls:{...r.calls}})),...(causal&&behavior?{causal_audit:behavior.causalAudit(currentProgress)}:{}),...(hybrid?{motion_mode:'ai_authored_transform_only'}:{}),...(behavior||hybrid?{behavior:behaviorFrame,transforms:Object.entries(parts).map(([id,o])=>({id,position:o.getWorldPosition(new T.Vector3()).toArray(),quaternion:o.getWorldQuaternion(new T.Quaternion()).toArray(),scale:o.getWorldScale(new T.Vector3()).toArray(),visible:o.visible}))}:{}),sum_aabb_volume:sum,overall_aabb_volume:overall,isolated_ids:info.filter(x=>!x.overlaps.length).map(x=>x.id),note:'AABB overlaps and volumes are not mesh occupancy or proof of missing parts.'};
 }
 return {update,inspect,parts,visuals,inspectionMeshes,inspectionShells:shells};
}
