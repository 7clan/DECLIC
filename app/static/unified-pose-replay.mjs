// Opt-in sampled kinematics replay. No source code execution, interpolation,
// dynamics, or claims about the unsampled intervals. World pose observations
// come from Three.js, not a copy of the server's residual fields.
const own=(o,k)=>Object.hasOwn(o,k);
const vec=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(Number.isFinite);
const dist=(a,b)=>Math.hypot(...a.map((x,i)=>x-b[i]));
const qdist=(a,b)=>Math.min(dist(a,b),dist(a,b.map(x=>-x)));
export function buildUnifiedPoseReplay(T,parts,report){
 if(!['sympy+scipy+mujoco_fk','sympy_equation_visual'].includes(report.backend)||report.coordinate_unit!=='scene_length'||report.phase_count!==81||report.frames?.length!==81)throw Error('Invalid unified replay envelope');
 const meta=report.runtime_metadata;
 if(!meta||!Array.isArray(meta.pose_ids)||!Array.isArray(meta.anchors)||!Array.isArray(meta.joints))throw Error('Missing measured replay metadata');
 const ids=meta.pose_ids,owned=new Set(ids);
 if(owned.size!==ids.length||ids.some(id=>!own(parts,id)))throw Error('Invalid replay body identity');
 const depth=o=>{let d=0;for(let p=o.parent;p;p=p.parent)d++;return d;};
 const ordered=[...ids].sort((a,b)=>depth(parts[a])-depth(parts[b])||a.localeCompare(b));
 const anchors=new Map();
 for(const a of meta.anchors){
  if(anchors.has(a.id)||!own(parts,a.component_id)||!vec(a.local_point,3))throw Error('Invalid replay anchor');
  anchors.set(a.id,a);
 }
 for(const j of meta.joints)if(!anchors.has(j.anchor_a_id)||!anchors.has(j.anchor_b_id))throw Error('Unbound replay joint');
 for(let i=0;i<81;i++){
  const f=report.frames[i];
  if(Math.abs(f.progress-i/80)>1e-12||!Number.isFinite(f.progress)||!f.components||!f.anchor_positions)throw Error('Invalid replay phase');
  for(const id of ids){
   const q=f.components[id];
   if(!q||!vec(q.position,3)||!vec(q.quaternion,4)||Math.abs(Math.hypot(...q.quaternion)-1)>1e-8||!vec(q.scale,3)||q.scale.some(x=>Math.abs(x-1)>1e-8))throw Error('Invalid rigid world pose '+id);
  }
  for(const j of meta.joints)for(const key of ['anchor_a_id','anchor_b_id'])if(!vec(f.anchor_positions[j[key]],3))throw Error('Missing solver anchor observation');
 }
 function frameAt(p){return report.frames[Math.round(Math.min(1,Math.max(0,p))*80)];}
 function apply(f){
  for(const id of ordered){
   const o=parts[id],q=f.components[id],m=new T.Matrix4().compose(new T.Vector3(...q.position),new T.Quaternion(...q.quaternion),new T.Vector3(1,1,1));
   if(o.parent){o.parent.updateWorldMatrix(true,false);m.premultiply(o.parent.matrixWorld.clone().invert());}
   m.decompose(o.position,o.quaternion,o.scale);
   o.updateWorldMatrix(true,true);
  }
 }
 function observe(f,requested){
  let maxPosition=0,maxQuaternion=0,maxAnchor=0,maxJoint=0;
  const observed=Object.create(null),jointMeasurements=Object.create(null),components=Object.create(null);
  for(const id of ordered){
   const o=parts[id];o.updateWorldMatrix(true,false);
   const position=o.getWorldPosition(new T.Vector3()).toArray(),quaternion=o.getWorldQuaternion(new T.Quaternion()).toArray(),scale=o.getWorldScale(new T.Vector3()).toArray();
   maxPosition=Math.max(maxPosition,dist(position,f.components[id].position));
   maxQuaternion=Math.max(maxQuaternion,qdist(quaternion,f.components[id].quaternion));
   if(dist(scale,[1,1,1])>1e-8)throw Error('Rigid replay world scale changed '+id);
   components[id]={position,quaternion,scale,visible:o.visible};
  }
  for(const j of meta.joints){
   for(const key of ['anchor_a_id','anchor_b_id']){
    const id=j[key],a=anchors.get(id),o=parts[a.component_id];o.updateWorldMatrix(true,false);
    observed[id]=o.localToWorld(new T.Vector3(...a.local_point)).toArray();
    maxAnchor=Math.max(maxAnchor,dist(observed[id],f.anchor_positions[id]));
   }
   const gap=dist(observed[j.anchor_a_id],observed[j.anchor_b_id]);maxJoint=Math.max(maxJoint,gap);
   jointMeasurements[j.id]={joint_separation:gap};
  }
  const cards=[];
  for(const e of f.equation_results||[])if(e.status!=='evaluated')cards.push({kind:'equation',id:e.id,status:e.status,expression:e.expression,detail:e.reason||'Equation not numerically verified'});
  for(const [i,a] of (report.equation_annotations||[]).entries())cards.push({kind:'annotation',id:a.id||'annotation_'+i,status:'unverified',detail:a});
  for(const r of report.runtime_visual_diagnostics||[])if(r.status!=='compiled')cards.push({kind:'visual_relationship',...r});
  if(report.mathematics_status==='no_scalar_equations')cards.push({kind:'mathematics',id:'no_scalar_equations',status:'unverified',detail:'No executable scalar equations in this declaration'});
  return {requested_progress:requested,solver_progress:f.progress,mode:'nearest_of_81_replay_samples',
   components,anchor_positions:observed,joint_measurements:jointMeasurements,
   max_position_error:maxPosition,max_quaternion_error:maxQuaternion,max_anchor_error:maxAnchor,
   max_joint_gap_scene_length:maxJoint,solver_max_joint_gap_scene_length:f.max_joint_gap_scene_length,
   accepted:!!f.accepted&&Math.max(maxPosition,maxQuaternion,maxAnchor,maxJoint)<=1e-8,
   debug_cards:cards,scientific_verification:'not_performed',pixel_render_verified:false};
 }
 return {owned,frameAt,apply,observe};
}
