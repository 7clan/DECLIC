// Standalone deterministic evaluator for server-compiled arithmetic IR.
// No raw eval, Function, timers, or accumulated frame delta.
const own=(o,k)=>Object.hasOwn(o,k);
const finite=x=>{if(typeof x!=='number'||!Number.isFinite(x))throw Error('Non-finite mathematical result');return x;};
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const math=Object.freeze({sin:Math.sin,cos:Math.cos,tan:Math.tan,asin:Math.asin,acos:Math.acos,atan:Math.atan,atan2:Math.atan2,sqrt:Math.sqrt,abs:Math.abs,exp:Math.exp,log:Math.log,min:Math.min,max:Math.max});
export function evaluateIR(ir,scope){
 const walk=(node,path,depth=0)=>{
  try{
   if(!Array.isArray(node)||depth>96)throw Error('Invalid expression node');
   const [kind,op,a,b]=node,sub=i=>walk(node[i],path+'.'+i,depth+1);
   switch(kind){
    case 'num':return finite(op);
    case 'var':return finite(op==='pi'?Math.PI:op==='e'?Math.E:own(scope,op)?scope[op]:NaN);
    case 'un':if(op==='-')return finite(-sub(2));if(op==='+')return finite(+sub(2));break;
    case 'bin':{
     const x=finite(sub(2)),y=finite(sub(3));
     if((op==='/'||op==='%')&&y===0)throw Error('Division by zero');
     switch(op){case '+':return finite(x+y);case '-':return finite(x-y);case '*':return finite(x*y);case '/':return finite(x/y);case '**':return finite(x**y);case '%':return finite(x-Math.floor(x/y)*y);}
     break;
    }
    case 'call':if(own(math,op)){
     const args=node.slice(2).map((_,i)=>sub(i+2));
     if(op==='sqrt'&&args[0]<0)throw Error('Negative square root');
     return finite(math[op](...args));
    }break;
    case 'cmp':{
     const x=finite(sub(2)),y=finite(sub(3));
     switch(op){case '<':return x<y;case '<=':return x<=y;case '>':return x>y;case '>=':return x>=y;case '==':return x===y;case '!=':return x!==y;}break;
    }
    case 'and':return node.slice(1).every((_,i)=>sub(i+1)===true);
    case 'or':return node.slice(1).some((_,i)=>sub(i+1)===true);
    case 'not':return sub(1)!==true;
   }
   throw Error('Unsupported expression operation');
  }catch(error){
   if(error.irPath!==undefined)throw error;
   error.irPath=path;error.stateSnapshot={...scope};throw error;
  }
 };
 return walk(ir,'0');
}
export function buildBehavior(T,parts,data){
 const byId=list=>Object.assign(Object.create(null),Object.fromEntries(list.map(x=>[x.id,x])));
 const states=byId(data.state_variables),derived=byId(data.derived_state_variables||[]),constraints=byId(data.constraints),events=byId(data.events),anchors=byId(data.anchors||[]);
 const initial=new Map(),materials=new Map(),fields=new Map();
 let vertexBudget=0;
 const part=id=>{if(!own(parts,id))throw Error('Unknown component '+id);return parts[id];};
 const v=a=>new T.Vector3(...a);
 const visual=o=>o.children.find(x=>x.name==='geometry')||o;
 const mats=(o,fn)=>visual(o).traverse(n=>{for(const m of n.material?(Array.isArray(n.material)?n.material:[n.material]):[])fn(m);});
 for(const o of Object.values(parts)){
  initial.set(o,{pos:o.position.clone(),quat:o.quaternion.clone(),scale:o.scale.clone(),visible:o.visible});
  mats(o,m=>{if(!materials.has(m))materials.set(m,{color:m.color?.clone(),emissive:m.emissive?.clone(),intensity:m.emissiveIntensity});});
 }
 const usedMeshes=new Set();
 for(const c of data.constraints.filter(x=>x.type==='spatial_expression')){
  const p=c.params,meshes=[];let localCount=0;
  visual(part(c.target_component_id)).traverse(o=>{
   if(!o.isMesh||o.isInstancedMesh||o.isSkinnedMesh||!o.geometry?.attributes.position)return;
   const attr=o.geometry.attributes.position;
   if(attr.itemSize!==3||attr.isInterleavedBufferAttribute||usedMeshes.has(o))throw Error('Unsupported or overlapping spatial position buffer');
   vertexBudget+=attr.count;localCount+=attr.count;
   if(vertexBudget>50000||localCount>p.max_vertices)throw Error('Spatial vertex budget exceeded');
   usedMeshes.add(o);o.geometry=o.geometry.clone();
   meshes.push({object:o,base:new Float32Array(o.geometry.attributes.position.array)});
  });
  if(!meshes.length)throw Error('No supported spatial mesh');
  fields.set(c.id,meshes);
 }
 function anchor(id){
  if(!own(anchors,id))throw Error('Unknown anchor '+id);
  const a=anchors[id],o=part(a.component_id);o.updateWorldMatrix(true,false);
  return o.localToWorld(v(a.local_point));
 }
 function moveAnchor(o,local,wanted){
  const delta=wanted.clone().sub(o.localToWorld(v(local)));
  const world=o.getWorldPosition(new T.Vector3()).add(delta);
  o.position.copy(o.parent?o.parent.worldToLocal(world):world);
  o.updateWorldMatrix(true,true);
 }
 function setProperty(o,key,value){
  if(key==='visible'){if(typeof value!=='boolean')throw Error('Expected boolean');o.visible=value;return;}
  const [kind,axis]=key.split('.');
  if(!['position','rotation','scale'].includes(kind)||!['x','y','z'].includes(axis))throw Error('Unsupported property');
  o[kind][axis]=finite(value);
 }
 // Track only buffers actually changed by a spatial field. Active fields
 // overwrite from their immutable rest buffers each update. Inactive fields
 // and failed updates restore those buffers, preventing stale deformation.
 const dirtyFields=new Set();
 function restoreField(id){
  if(!dirtyFields.has(id))return;
  for(const {object,base} of fields.get(id)){
   const g=object.geometry;
   g.attributes.position.array.set(base);
   g.attributes.position.needsUpdate=true;
   g.computeBoundingBox();g.computeBoundingSphere();g.computeVertexNormals();
  }
  dirtyFields.delete(id);
 }
 function reset(progress=null){
  for(const id of [...dirtyFields]){
   if(progress===null||!isActive(constraints[id],progress))restoreField(id);
  }
  for(const [o,s] of initial){o.position.copy(s.pos);o.quaternion.copy(s.quat);o.scale.copy(s.scale);o.visible=s.visible;}
  for(const [m,s] of materials){if(s.color)m.color.copy(s.color);if(s.emissive)m.emissive.copy(s.emissive);if(s.intensity!==undefined)m.emissiveIntensity=s.intensity;}
  for(const o of initial.keys())o.updateWorldMatrix(true,true);
 }
 function stateAt(s,p){
  if(data.library_state_tracks&&own(data.library_state_tracks,s.id)){
   const a=data.library_state_tracks[s.id];
   if(!Array.isArray(a)||a.length!==81)throw Error('Invalid scientific state track '+s.id);
   const x=p*80,i=Math.floor(x),q=x-i;
   return finite(a[i]+(a[Math.min(i+1,80)]-a[i])*q);
  }
  const [lo,hi]=s.domain;
  if(data.clock_mode!=='physical_time')return lo+(hi-lo)*p;
  const x=(s.rate_per_second<0?hi:lo)+s.rate_per_second*(data.duration_seconds||1)*p;
  if(!s.cyclic)return clamp(x,lo,hi);
  const span=hi-lo,mod=((x-lo)%span+span)%span;
  if(p===1&&Math.abs(mod)<1e-10)return s.rate_per_second<0?lo:hi;
  return lo+mod;
 }
 function eventValue(e,values,progress){
  if(e.predicate)return {active:evaluateIR(e.predicate.ir,values)===true,fraction:1};
  const s=e.coordinate_space==="normalized_progress"?progress:values[e.state_var_id],interval=e.active_intervals.find(([a,b])=>s>=a&&s<=b);
  return {active:!!interval,fraction:interval&&interval[1]>interval[0]?clamp((s-interval[0])/(interval[1]-interval[0]),0,1):1};
 }
 function activate(o,p,e){
  if(!e)throw Error('Event dependency not resolved');
  let t=e.active?1:0;
  if(e.active&&p.easing!=='step'){t=e.fraction;if(p.easing==='smoothstep')t=t*t*(3-2*t);}
  setProperty(o,p.property,typeof p.active_value==='boolean'?(e.active?p.active_value:p.inactive_value):p.inactive_value+(p.active_value-p.inactive_value)*t);
 }
 function guideAxis(k){
  const axis=v(k.guide_axis).normalize();
  if(k.guide_space==='origin_local'){const o=part(anchors[k.guide_origin].component_id);o.updateWorldMatrix(true,false);axis.transformDirection(o.matrixWorld);}
  return axis;
 }
 // All actions share the same seekable progress/state clock. Hold outside
 // explicit key coordinates; no accumulated time, implicit wrap or mutation.
 function motionValue(k,values,p){
  const x=k.state_var_id==null?p:finite(values[k.state_var_id]),keys=k.keyframes;
  if(!Array.isArray(keys)||keys.length<2)throw Error('Missing motion keys');
  let a=keys[0],b=a;
  if(x>=keys.at(-1).at){a=b=keys.at(-1);}
  else if(x>a.at){let i=0;while(i<keys.length-2&&x>keys[i+1].at)i++;a=keys[i];b=keys[i+1];}
  let q=a===b?0:clamp((x-a.at)/(b.at-a.at),0,1);
  if(k.easing==='smoothstep')q=q*q*(3-2*q);
  const lerp=(u,v)=>finite(u+(v-u)*q);
  return Array.isArray(a.value)?a.value.map((n,i)=>lerp(n,b.value[i])):lerp(a.value,b.value);
 }
 function fixLocalPivot(o,base,pivot){
  // Rest pivot in parent coordinates; independent of parent scale/rotation.
  const a=v(pivot).multiply(base.scale).applyQuaternion(base.quat);
  const b=v(pivot).multiply(o.scale).applyQuaternion(o.quaternion);
  if(a.lengthSq()||b.lengthSq())o.position.copy(base.pos).add(a).sub(b);
 }
 function isActive(c,p){
  return c.active_windows==null||c.active_windows.some(([a,b])=>p>=a&&(p<b||(p===1&&b===1)));
 }
 // Capture only known conflicting writes. A final transform differing from
 // an earlier writer's actual post-write transform is evidence of overwrite,
 // not a judgment of which scientific instruction was correct.
 const conflictRows=data.dependency_inference?.conflicting_channel_writers||[];
 const captureIds=new Set(conflictRows.flatMap(c=>c.writers));
 function channelSnapshot(o){
  return {position:o.position.toArray(),rotation:o.quaternion.toArray(),scale:o.scale.toArray(),visible:o.visible};
 }
 function channelDelta(a,b,channel){
  const [kind,axis]=channel.split('.');
  if(kind==='visible')return Number(a.visible!==b.visible);
  if(!a[kind]||!b[kind])return null;
  // Quaternions represent orientations modulo sign.
  if(kind==='rotation')return 2*Math.acos(clamp(Math.abs(a.rotation.reduce((s,n,i)=>s+n*b.rotation[i],0)),0,1));
  if(axis)return Math.abs(a[kind]['xyz'.indexOf(axis)]-b[kind]['xyz'.indexOf(axis)]);
  return Math.hypot(...a[kind].map((n,i)=>n-b[kind][i]));
 }
 function update(progress,override=null){
  const p=clamp(finite(progress),0,1);reset(p);
  const values=Object.create(null),eventStates=Object.create(null),measurements=Object.create(null),warnings=[],written=new Map();
  const warn=(id,message)=>warnings.push({id,message});
  if(data.dependency_inference?.requires_repair)warn('dependency_inference','Unresolved physical coupling or writer ambiguity: deterministic preview only, not verified physics');
  let nodeId=null;
  try{
   for(const id of data.execution_order){
    nodeId=id;
    if(own(states,id)){values[id]=override?.kind==='state'&&override.id===id?finite(override.value):stateAt(states[id],p);continue;}
    if(own(derived,id)){
     const d=derived[id];values[id]=override?.kind==='state'&&override.id===id?finite(override.value):finite(evaluateIR(d.ir,values));
     if(d.domain&&(values[id]<d.domain[0]||values[id]>d.domain[1]))warn(id,'Derived state outside declared domain');
     continue;
    }
    if(own(events,id)){
     const e=events[id],q=override?.kind==='event'&&override.id===id?{active:override.value,fraction:override.value?.5:1}:eventValue(e,values,p),o=part(e.target_component_id),ep=e.effect_params;eventStates[id]=q;
     if(e.effect==='visibility_toggle')o.visible=q.active?ep.active:ep.inactive;
     else if(e.effect==='color_shift')mats(o,m=>m.color?.set(q.active?ep.active_color:ep.inactive_color));
     else if(e.effect==='emissive_pulse'){
      let supported=false;
      mats(o,m=>{if(m.emissive){supported=true;const s=materials.get(m);m.emissive.set(q.active?ep.color:s.emissive);m.emissiveIntensity=q.active?ep.intensity:s.intensity;}});
      if(!supported)warn(id,'No emissive material');
     }else if(e.effect==='custom_property')activate(o,ep,q);
     else if(e.effect!=='particle_flow')throw Error('Unsupported event');
     o.updateWorldMatrix(true,true);if(captureIds.has(id))written.set(id,channelSnapshot(o));continue;
    }
    if(!own(constraints,id))throw Error('Unknown execution node '+id);
    const c=constraints[id],k=c.params,o=part(c.target_component_id),base=initial.get(o);
    if(!isActive(c,p)){measurements[id]={constraint_active:false};continue;}
    switch(c.type){
     case 'driven_rotation':{
      const unit=(states[k.state_var_id]||derived[k.state_var_id]).unit;
      if(!['rad','deg'].includes(unit))warn(id,'Rotation driver interpreted as radians');
      const angle=values[k.state_var_id]*(unit==='deg'?Math.PI/180:1)*k.ratio+k.offset;
      o.quaternion.copy(base.quat).multiply(new T.Quaternion().setFromAxisAngle(v(k.axis).normalize(),finite(angle)));
      measurements[id]={commanded_angle_rad:angle};break;
     }
     case 'guided_translation':{
      const origin=anchor(k.guide_origin),axis=guideAxis(k);let d;
      if(k.driver_anchor_id!=null){
       const delta=anchor(k.driver_anchor_id).sub(origin),projection=delta.dot(axis);
       const perpSq=Math.max(0,delta.lengthSq()-projection*projection),disc=k.link_length*k.link_length-perpSq;
       if(disc<-1e-10){warn(id,'No real guide/link intersection');break;}
       d=projection+k.branch*Math.sqrt(Math.max(0,disc));
      }else d=values[k.state_var_id]*k.amplitude+k.offset;
      moveAnchor(o,anchors[k.target_anchor_id].local_point,origin.addScaledVector(axis,finite(d)));break;
     }
     case 'two_anchor_connection':{
      const a=anchor(k.anchor_a_id),b=anchor(k.anchor_b_id);
      const aP=o.parent?o.parent.worldToLocal(a.clone()):a.clone(),bP=o.parent?o.parent.worldToLocal(b.clone()):b.clone();
      const current=v(k.local_endpoint_b).sub(v(k.local_endpoint_a)).multiply(base.scale).applyQuaternion(base.quat);
      const desired=bP.sub(aP);
      if(current.lengthSq()<1e-10||desired.lengthSq()<1e-10){warn(id,'Degenerate bridge endpoints');break;}
      o.scale.copy(base.scale);
      if(k.stretch_mode==='elastic')o.scale.multiplyScalar(desired.length()/current.length());
      const q=new T.Quaternion().setFromUnitVectors(current.normalize(),desired.normalize());
      o.quaternion.copy(q.multiply(base.quat));
      moveAnchor(o,k.local_endpoint_a,a);break;
     }
     case 'fixed_distance':{
      if(k.mode==='move_target'){
       if(anchors[k.anchor_b_id].component_id!==c.target_component_id){warn(id,'Target must own anchor B');break;}
       const a=anchor(k.anchor_a_id),d=anchor(k.anchor_b_id).sub(a);
       if(d.lengthSq()<1e-10){warn(id,'Coincident anchors: undefined movement direction');break;}
       moveAnchor(o,anchors[k.anchor_b_id].local_point,a.addScaledVector(d.normalize(),k.distance));
      }break;
     }
     case 'state_dependent_activation':activate(o,k,eventStates[k.event_id]);break;
     case 'custom_expression':setProperty(o,k.target_property,finite(evaluateIR(k.ir,values)));break;
     case 'directed_transport':{
      const points=k.waypoint_anchor_ids.map(anchor),lengths=points.slice(1).map((x,i)=>x.distanceTo(points[i])),total=lengths.reduce((a,b)=>a+b,0);
      const gates=[k.gate_event_id,...data.events.filter(e=>e.effect==='particle_flow'&&e.effect_params.transport_id===id).map(e=>e.id)].filter(Boolean);
      o.visible=base.visible&&gates.every(g=>eventStates[g]?.active===true);
      if(total<1e-10){warn(id,'Zero-length transport path');break;}
      if(!['cycles_per_state_unit','world_units_per_state_unit'].includes(k.rate_unit)){warn(id,'Unsupported visual transport rate unit');break;}
      const state=states[k.state_var_id]||derived[k.state_var_id];
      const distance=(values[k.state_var_id]-(state.domain?.[0]||0))*k.flow_rate*(k.rate_unit==='cycles_per_state_unit'?total:1);
      let d=((distance%total)+total)%total,i=0;
      while(i<lengths.length-1&&d>lengths[i])d-=lengths[i++];
      moveAnchor(o,[0,0,0],points[i].clone().lerp(points[i+1],lengths[i]>0?d/lengths[i]:0));break;
     }
     case 'phase_scale':{
      const factors=motionValue(k,values,p);
      if(factors.some(x=>x<.01||x>20))throw Error('Invalid scale factors');
      o.scale.copy(base.scale).multiply(v(factors));fixLocalPivot(o,base,k.local_pivot);
      measurements[id]={scale_factors:factors,relative_volume_factor:factors.reduce((a,b)=>a*b,1)};break;
     }
     case 'phase_hinge':{
      const angle=motionValue(k,values,p);
      o.quaternion.copy(base.quat).multiply(new T.Quaternion().setFromAxisAngle(v(k.local_axis).normalize(),angle));
      fixLocalPivot(o,base,k.local_pivot);
      measurements[id]={commanded_angle_rad:angle};break;
     }
     case 'phase_translation':{
      const offset=motionValue(k,values,p);o.position.copy(base.pos).add(v(offset));
      measurements[id]={parent_local_offset:offset};break;
     }
     case 'phase_transport':{
      const fraction=clamp(motionValue(k,values,p),0,1);
      const points=k.waypoint_anchor_ids.map(anchor),lengths=points.slice(1).map((x,i)=>x.distanceTo(points[i])),total=lengths.reduce((a,b)=>a+b,0);
      if(total<1e-10){warn(id,'Zero-length motion path');break;}
      let distance=fraction*total,i=0;
      while(i<lengths.length-1&&distance>lengths[i])distance-=lengths[i++];
      const wanted=points[i].clone().lerp(points[i+1],lengths[i]>0?clamp(distance/lengths[i],0,1):0);
      moveAnchor(o,[0,0,0],wanted);
      measurements[id]={path_fraction:fraction,path_length:total,distance_along_path:fraction*total};break;
     }
     case 'spatial_expression':{
      const axis=v(k.displacement_axis).normalize();let clipped=0;
      // Evaluate into temporary buffers so an invalid expression cannot partially deform a mesh.
      const pending=[];
      for(const {object,base:positions} of fields.get(id)){
       const arr=new Float32Array(positions.length),scope=Object.assign(Object.create(null),values);
       for(let i=0;i<positions.length;i+=3){
        scope.x=positions[i];scope.y=positions[i+1];scope.z=positions[i+2];
        const raw=finite(evaluateIR(k.ir,scope)),d=clamp(raw,-k.max_displacement,k.max_displacement);
        if(raw!==d)clipped++;
        arr[i]=positions[i]+axis.x*d;arr[i+1]=positions[i+1]+axis.y*d;arr[i+2]=positions[i+2]+axis.z*d;
       }
       pending.push([object,arr]);
      }
      dirtyFields.add(id);
      for(const [o,arr] of pending){const g=o.geometry;g.attributes.position.array.set(arr);g.attributes.position.needsUpdate=true;g.computeBoundingBox();g.computeBoundingSphere();g.computeVertexNormals();}
      measurements[id]={clipped_vertices:clipped};if(clipped)warn(id,'Spatial displacement clipped');break;
     }
     default:throw Error('Unsupported constraint '+c.type);
    }
    // Update ancestors as well as descendants; no previous-frame anchor values.
    o.updateWorldMatrix(true,true);
    if(captureIds.has(id))written.set(id,channelSnapshot(o));
   }
   for(const c of data.constraints){
    if(!isActive(c,p))continue;
    const k=c.params,o=part(c.target_component_id);
    if(c.type==='two_anchor_connection'){
     const a=anchor(k.anchor_a_id),b=anchor(k.anchor_b_id),aa=o.localToWorld(v(k.local_endpoint_a)),bb=o.localToWorld(v(k.local_endpoint_b));
     const actual=aa.distanceTo(bb),required=a.distanceTo(b);
     measurements[c.id]={joint_separation_a:aa.distanceTo(a),joint_separation_b:bb.distanceTo(b),actual_link_length:actual,required_link_length:required,length_residual:required-actual};
    }else if(c.type==='guided_translation'){
     const a=anchor(k.target_anchor_id),d=a.clone().sub(anchor(k.guide_origin)),axis=guideAxis(k);
     measurements[c.id]={axis_deviation:d.clone().addScaledVector(axis,-d.dot(axis)).length(),...(k.driver_anchor_id?{link_length_error:Math.abs(a.distanceTo(anchor(k.driver_anchor_id))-k.link_length)}:{})};
    }else if(c.type==='fixed_distance'){
     const d=anchor(k.anchor_a_id).distanceTo(anchor(k.anchor_b_id));measurements[c.id]={actual_distance:d,distance_error:Math.abs(d-k.distance)};
    }
   }
   const overwrite_receipts=[];
   for(const row of conflictRows){
    if(!row.writers.every(id=>written.has(id)))continue;
    const final=channelSnapshot(part(row.component_id));
    for(let i=0;i<row.writers.length;i++){
     const id=row.writers[i],delta=channelDelta(written.get(id),final,row.channels[i]);
     if(delta!==null&&delta>1e-7)overwrite_receipts.push({writer_id:id,component_id:row.component_id,channel:row.channels[i],post_write_to_final_delta:delta,other_writers:row.writers.filter(x=>x!==id)});
    }
   }
   return {progress:p,states:values,events:eventStates,measurements,warnings,...(conflictRows.length?{overwrite_receipts}: {})};
  }catch(error){
   // Restore base transforms AND vertex positions; never leave a partial frame.
   reset();
   for(const meshes of fields.values())for(const {object,base} of meshes){const g=object.geometry;g.attributes.position.array.set(base);g.attributes.position.needsUpdate=true;g.computeBoundingBox();g.computeBoundingSphere();g.computeVertexNormals();}
   error.nodeId=nodeId;error.stateSnapshot=error.stateSnapshot||{...values};error.progress=p;throw error;
  }
 }
 function sample(count=241){
  if(!Number.isInteger(count)||count<2||count>1001)throw Error('Invalid sample count');
  const eventStats=Object.fromEntries(data.events.map(e=>[e.id,{fire_count:0,active_samples:0,active_duration_ratio:0,first_trigger_state:null}]));
  const frames=[];let previous=null;
  for(let i=0;i<count;i++){
   const r=update(i/(count-1));frames.push(r);
   for(const id of Object.keys(eventStats)){
    const s=eventStats[id],active=r.events[id].active,was=previous?.events[id].active||false;
    if(active){s.active_samples++;if(!was){s.fire_count++;if(!s.first_trigger_state)s.first_trigger_state={progress:r.progress,states:{...r.states}};}}
    if(i>0)s.active_duration_ratio+=(Number(active)+Number(was))/(2*(count-1));
   }previous=r;
  }
  update(0);
  return {sample_count:count,event_stats:eventStats,frames,note:'Sampled condition activations, not proof of effects being visible; narrow events can be missed.'};
 }

 function observe(){
  const components=Object.create(null),vertices=Object.create(null),anchor_positions=Object.create(null),guide_axes=Object.create(null);
  for(const [id,o] of Object.entries(parts)){
   o.updateWorldMatrix(true,false);
   const material=[];
   mats(o,m=>{
    if(m.color)material.push(...m.color.toArray());
    if(m.emissive)material.push(...m.emissive.toArray());
    material.push(m.emissiveIntensity??0,m.opacity??1);
   });
   components[id]={local_scale:o.scale.toArray(),position:o.getWorldPosition(new T.Vector3()).toArray(),quaternion:o.getWorldQuaternion(new T.Quaternion()).toArray(),scale:o.getWorldScale(new T.Vector3()).toArray(),visible:o.visible,...(material.length?{material}:{})};
  }
  for(const [cid,meshes] of fields){
   const id=constraints[cid].target_component_id;
   (vertices[id]??=[]).push(...meshes.map(({object})=>new Float32Array(object.geometry.attributes.position.array)));
  }
  for(const id of Object.keys(anchors))anchor_positions[id]=anchor(id).toArray();
  for(const [id,c] of Object.entries(constraints))if(c.type==="guided_translation")guide_axes[id]=guideAxis(c.params).toArray();
  return {components,vertices,anchor_positions,guide_axes};
 }
 const dist=(a,b)=>Math.hypot(...a.map((x,i)=>x-b[i]));
 const angle=(a,b)=>2*Math.acos(Math.min(1,Math.abs(a.reduce((s,x,i)=>s+x*b[i],0)/(Math.hypot(...a)*Math.hypot(...b)))));
 function vertexDelta(a,b){
  let d=0;
  for(let j=0;j<a.length;j++)for(let k=0;k<a[j].length;k+=3)d=Math.max(d,Math.hypot(a[j][k]-b[j][k],a[j][k+1]-b[j][k+1],a[j][k+2]-b[j][k+2]));
  return d;
 }
 // A bounded, rigid-motion-invariant metric: distances from sampled vertices
 // to up to four widely separated landmarks chosen on the initial local mesh.
 // No O(n^2) pair enumeration and no assumption of a closed/watertight surface.
 function shapeLandmarks(arr){
  const n=arr.length/3;if(n<2)return [];
  const picks=[0];const distance2=(i,j)=>{let q=0;for(let k=0;k<3;k++)q+=(arr[3*i+k]-arr[3*j+k])**2;return q;};
  for(let k=1;k<Math.min(4,n);k++){let best=-1,bestD=0;for(let i=0;i<n;i++){const d=Math.min(...picks.map(j=>distance2(i,j)));if(d>bestD){bestD=d;best=i;}}if(best<0)break;picks.push(best);}
  return picks;
 }
 function shapeSignature(arr,landmarks){
  const n=arr.length/3,out=[];
  // At most 64 evenly distributed indices plus landmark pairs per mesh.
  const ids=[...new Set([...landmarks,...Array.from({length:Math.min(n,64)},(_,i)=>Math.floor(i*(n-1)/Math.max(1,Math.min(n,64)-1)))])];
  for(const i of ids)for(const j of landmarks)out.push(Math.hypot(arr[3*i]-arr[3*j],arr[3*i+1]-arr[3*j+1],arr[3*i+2]-arr[3*j+2]));
  return out;
 }
 function extent(arr){
  const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
  for(let i=0;i<arr.length;i++){const k=i%3;lo[k]=Math.min(lo[k],arr[i]);hi[k]=Math.max(hi[k],arr[i]);}
  return hi.map((x,k)=>x-lo[k]);
 }
 function differences(a,b){
  const deltas=Object.create(null);
  for(const [id,x] of Object.entries(a.components)){
   const y=b.components[id],d={position:dist(x.position,y.position),rotation:angle(x.quaternion,y.quaternion),scale:dist(x.scale,y.scale),visible:Number(x.visible!==y.visible)};
   if(x.material&&y.material&&x.material.length===y.material.length)d.material=dist(x.material,y.material);
   if(a.vertices[id]&&b.vertices[id])d['geometry.position']=vertexDelta(a.vertices[id],b.vertices[id]);
   deltas[id]=d;
  }
  return deltas;
 }
 function causalAudit(returnProgress=0,count=81){
  // Explicit inspection only; normal playback is not burdened by perturbations.
  const frames=[],probes=[],errors=[];let first=null,landmarks=null;
  const available=[...Object.keys(states),...Object.keys(derived)];
  const selectedStates=available.slice(0,12),selectedEvents=Object.keys(events).slice(0,8);
  try{
   for(let i=0;i<count;i++){
    const frame=update(i/(count-1)),obs=observe();if(!first){first=obs;landmarks=Object.fromEntries(Object.entries(obs.vertices).map(([id,arrays])=>[id,arrays.map(shapeLandmarks)]));}
    for(const [id,arrays] of Object.entries(obs.vertices)){
     const component=obs.components[id];
     component.vertex_excursion=vertexDelta(first.vertices[id],arrays);
     component.local_shape_distances=arrays.flatMap((arr,j)=>shapeSignature(arr,landmarks[id][j]));
     component.local_shape_extents=arrays.map(extent);
    }
    frames.push({progress:frame.progress,states:frame.states,events:frame.events,measurements:frame.measurements,warnings:frame.warnings,components:obs.components,anchor_positions:obs.anchor_positions,guide_axes:obs.guide_axes});
   }
   function probe(id,kind,p){
    let before,after,deltaInput;
    try{
     const baseline=update(p);before=observe();let value;
     if(kind==='state'){
      const original=baseline.states[id],definition=states[id]||derived[id],domain=definition.domain;
      const step=Math.max(1e-5,domain?(domain[1]-domain[0])*.01:Math.abs(original)*.01);
      value=original+step;if(domain&&value>domain[1])value=original-step;
      if(domain)value=clamp(value,domain[0],domain[1]);deltaInput=Math.abs(value-original);
      if(deltaInput<1e-12)return;
     }else{value=!baseline.events[id].active;deltaInput=1;}
     const changed=update(p,{kind,id,value});after=observe();
     const anchor_deltas=Object.fromEntries(Object.keys(before.anchor_positions).map(k=>[k,dist(before.anchor_positions[k],after.anchor_positions[k])]));
     const state_deltas=Object.fromEntries(Object.keys(baseline.states).map(k=>[k,Math.abs(changed.states[k]-baseline.states[k])]));
     probes.push({source_id:id,source_kind:kind,progress:p,delta_input:deltaInput,deltas:differences(before,after),anchor_deltas,state_deltas,baseline_events:baseline.events});
    }catch(e){probes.push({source_id:id,source_kind:kind,progress:p,error:String(e.message||e)});}
   }
   for(const id of selectedStates)for(const p of [.25,.5,.75])probe(id,'state',p);
   for(const id of selectedEvents){
    const on=frames.find(f=>f.events[id]?.active),off=frames.find(f=>!f.events[id]?.active);
    for(const f of [on,off].filter(Boolean))probe(id,'event',f.progress);
   }
  }catch(e){errors.push(String(e.message||e));}
  finally{update(returnProgress);}
  return {frames,probes,errors,unprobed_state_ids:available.slice(12),unprobed_event_ids:Object.keys(events).slice(8),sample_target:count,note:'Bounded finite perturbations at selected phases; not a proof of causal influence for every phase.'};
 }
 return {update,sample,causalAudit};
}
