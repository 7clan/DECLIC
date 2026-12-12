import * as T from 'three';
// Render only validated, bounded scene data. No AI-authored executable code.
export function processScene(nodes,basis,track,host){
 const spec=track.process_scene,phases=track.phases,actors=new Map(),materials=new Map(),regions=[];
 const panel=document.createElement('div');
 panel.style.cssText='position:absolute;bottom:30px;left:10px;right:10px;padding:8px;background:#ffffffed;color:#15334b;font:600 13px system-ui;pointer-events:none;z-index:3';
 host.append(panel);
 for(const [id,r] of Object.entries(spec.reveal)){
  const node=nodes.get(id);if(!node?.isMesh)throw Error('Missing reference for reveal');
  const original=node.material;
  const list=[].concat(original).map(m=>m.clone());
  if(r.mode==='transparent'){
   list.forEach(m=>{m.transparent=true;m.opacity=r.opacity;m.depthWrite=false;});
  }else{
   node.geometry.computeBoundingBox();const b=node.geometry.boundingBox;
   const axis=new T.Vector3(r.axis==='x'?1:0,r.axis==='y'?1:0,r.axis==='z'?1:0);
   const point=b.getCenter(new T.Vector3());point[r.axis]=T.MathUtils.lerp(b.min[r.axis],b.max[r.axis],r.position);
   const matrix=new T.Matrix4().set(...phases[0].world_transforms[id].flat());
   basis.updateMatrixWorld(true);matrix.premultiply(basis.matrixWorld);
   const plane=new T.Plane().setFromNormalAndCoplanarPoint(axis,point).applyMatrix4(matrix);
   list.forEach(m=>{m.clippingPlanes=[plane];m.clipShadows=true;});
  }
  node.material=Array.isArray(original)?list:list[0];
  materials.set(id,{original,list});
 }
 for(const region of spec.regions||[]){
  if(region.style==='hidden')continue;
  const geometry=region.style==='ellipsoid'?new T.SphereGeometry(.5,16,10):new T.BoxGeometry(1,1,1);
  const edges=new T.EdgesGeometry(geometry,20);geometry.dispose();
  const material=new T.LineBasicMaterial({color:0x708da5,transparent:true,opacity:.45});
  const o=new T.LineSegments(edges,material);o.position.fromArray(region.center);o.scale.fromArray(region.extent);basis.add(o);
  regions.push(o);
 }
 for(const a of spec.actors){
  let geometry;
  if(a.shape==='box')geometry=new T.BoxGeometry(1,1,1);
  else if(a.shape==='capsule')geometry=new T.CapsuleGeometry(.5,1,4,8);
  else geometry=new T.SphereGeometry(.5,16,12);
  const material=new T.MeshStandardMaterial({color:a.color,roughness:.65});
  const items=[];
  for(let i=0;i<a.count;i++){const o=new T.Mesh(geometry,material);o.visible=false;basis.add(o);items.push(o);}
  actors.set(a.id,{a,geometry,material,items});
 }
 let current=0,showActors=true;
 function pose(k){
  current=k;const phase=phases[k];
  for(const item of phase.process_instances||[]){
   const rec=actors.get(item.actor),i=Number(item.id.split(':').pop()),o=rec.items[i];
   o.position.fromArray(item.position);o.scale.fromArray(rec.a.size).multiplyScalar(item.scale);
   o.visible=showActors&&item.visible&&(nodes.get(rec.a.anchor)?.visible??true);
  }
  const stage=spec.stages[phase.process_stage];
  panel.textContent=(phase.process_stage+1)+'/'+spec.stages.length+' · '+stage.label+' | Constructed actors and paths are schematic, not verified internal routes';
 }
 function snapshot(){
  return {stage:phases[current].process_stage,actors:[...actors.values()].flatMap(r=>r.items.map((o,i)=>({id:r.a.id+':'+i,position:o.position.toArray(),scale:o.scale.toArray(),visible:o.visible}))),reveal:Object.keys(spec.reveal)};
 }
 function dispose(){
  for(const [id,r] of materials){nodes.get(id).material=r.original;r.list.forEach(m=>m.dispose());}
  for(const r of actors.values()){r.items.forEach(o=>basis.remove(o));r.geometry.dispose();r.material.dispose();}
  for(const o of regions){basis.remove(o);o.geometry.dispose();o.material.dispose();}
  panel.remove();
 }
 return {pose,snapshot,dispose,setActorVisibility(show){showActors=!!show;pose(current);}};
}
