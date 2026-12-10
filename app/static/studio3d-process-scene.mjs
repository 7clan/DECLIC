import * as T from 'three';
// Render only validated, bounded scene data. No AI-authored executable code.
export function processScene(nodes,basis,track,host,layout={}){
 const spec=track.process_scene,phases=track.phases,actors=new Map(),materials=new Map(),regions=[],conduits=[],labels=[];
 const schematic=spec.representation==='schematic',hybrid=spec.representation==='hybrid',comparison=spec.reference_layout==='comparison',layer=new T.Group();basis.add(layer);if(layout.offset)layer.position.copy(layout.offset);
 const addLabel=(label,position,isSource=false)=>{if(!schematic&&!hybrid)return;const el=document.createElement('span');el.textContent=label;el.style.cssText='position:absolute;pointer-events:none;font:600 12px system-ui;color:#24384a;background:#ffffffeb;border-radius:4px;padding:3px 5px;transform:translate(-50%,-50%);z-index:2;';host.append(el);labels.push({el,position:new T.Vector3(...position),isSource});};
 if(comparison&&layout.sourceLabel)addLabel('Original retrieved reference',layout.sourceLabel.toArray(),true);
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
  const o=new T.LineSegments(edges,material);o.position.fromArray(region.center);o.scale.fromArray(region.extent);layer.add(o);
  regions.push(o);
  if(schematic)addLabel(region.label,new T.Vector3(...region.center).add(new T.Vector3(0,0,region.extent[2]/2+.035)).toArray());
 }
 for(const c of spec.conduits||[]){
  const pts=c.points.map(p=>new T.Vector3(...p)),lengths=pts.slice(1).map((p,i)=>p.distanceTo(pts[i])),total=lengths.reduce((a,b)=>a+b,0);
  const mat=new T.MeshStandardMaterial({color:c.color,transparent:true,opacity:.21,depthWrite:false,side:T.DoubleSide,roughness:.8});
  const rimMat=new T.MeshStandardMaterial({color:c.color,roughness:.8});
  const parts=[];let distance=0;
  for(let i=0;i<lengths.length;i++){
   const a=pts[i],b=pts[i+1],d=b.clone().sub(a),steps=Math.max(1,Math.ceil(lengths[i]/.045));
   for(let j=0;j<steps;j++){
    const length=lengths[i]/steps,mesh=new T.Mesh(new T.CylinderGeometry(c.radius,c.radius,length,12,1,true),mat);
    mesh.position.copy(a).addScaledVector(d,(j+.5)/steps);mesh.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),d.clone().normalize());
    layer.add(mesh);parts.push({mesh,at:(distance+length*(j+.5))/total,kind:'segment'});
   }
   distance+=lengths[i];
   if(i<lengths.length-1){
    const mesh=new T.Mesh(new T.SphereGeometry(c.radius,12,8),mat);mesh.position.copy(b);layer.add(mesh);parts.push({mesh,at:distance/total,kind:'joint'});
   }
  }
  for(const i of [0,pts.length-1]){
   const dir=i===0?pts[1].clone().sub(pts[0]):pts[i].clone().sub(pts[i-1]);
   const mesh=new T.Mesh(new T.TorusGeometry(c.radius,.004,8,24),rimMat);
   mesh.position.copy(pts[i]);mesh.quaternion.setFromUnitVectors(new T.Vector3(0,0,1),dir.normalize());layer.add(mesh);parts.push({mesh,at:i===0?0:1,kind:'rim'});
  }
  addLabel(c.label,pts[Math.floor(pts.length/2)].clone().add(new T.Vector3(0,0,c.radius+.04)).toArray());
  conduits.push({c,parts,mat,rimMat});
 }
 for(const a of spec.actors){
  let geometry;
  if(a.shape==='box')geometry=new T.BoxGeometry(1,1,1);
  else if(a.shape==='capsule')geometry=new T.CapsuleGeometry(.5,1,4,8);
  else geometry=new T.SphereGeometry(.5,16,12);
  const material=new T.MeshStandardMaterial({color:a.color,roughness:.65});
  const items=[];
  for(let i=0;i<a.count;i++){const o=new T.Mesh(geometry,material);o.visible=false;layer.add(o);items.push(o);}
  actors.set(a.id,{a,geometry,material,items});
 }
 let current=0,showActors=true,showLayer=true,pulsePeak=0;
 function pose(k){
  current=k;const phase=phases[k];pulsePeak=0;
  for(const {c,parts} of conduits){for(const p of parts){let s=1;const w=c.pulse;if(w&&phase.progress>w.start&&phase.progress<w.end){const u=(phase.progress-w.start)/(w.end-w.start);s=1-w.strength*Math.sin(Math.PI*u)**2*Math.exp(-.5*((p.at-u)/w.width)**2);}p.mesh.scale.set(s,p.kind==='segment'?1:s,p.kind==='rim'?1:s);pulsePeak=Math.max(pulsePeak,1-s);}}
  for(const item of phase.process_instances||[]){
   const rec=actors.get(item.actor),i=Number(item.id.split(':').pop()),o=rec.items[i];
   o.position.fromArray(item.position);o.scale.fromArray(rec.a.size).multiplyScalar(item.scale);
   o.visible=showLayer&&showActors&&item.visible&&(nodes.get(rec.a.anchor)?.visible??true);
  }
  const stage=spec.stages[phase.process_stage];
  panel.textContent=(phase.process_stage+1)+'/'+spec.stages.length+' · '+stage.label+(comparison?' | Separate schematic · not anatomically registered':hybrid?' | Illustrative overlay · not verified lumen or a solver':schematic?' | Independent functional schematic · not retrieved anatomy or a solver':' | Constructed actors and paths are schematic, not verified internal routes');
 }
 function snapshot(){
  return {stage:phases[current].process_stage,actors:[...actors.values()].flatMap(r=>r.items.map((o,i)=>({id:r.a.id+':'+i,position:o.position.toArray(),scale:o.scale.toArray(),visible:o.visible}))),reveal:Object.keys(spec.reveal),representation:spec.representation||'source',conduitCount:conduits.length,pulsePeak,layerVisible:layer.visible};
 }
 function dispose(){
  for(const [id,r] of materials){nodes.get(id).material=r.original;r.list.forEach(m=>m.dispose());}
  for(const r of actors.values()){r.items.forEach(o=>layer.remove(o));r.geometry.dispose();r.material.dispose();}
  for(const o of regions){layer.remove(o);o.geometry.dispose();o.material.dispose();}
  for(const r of conduits){for(const p of r.parts)p.mesh.geometry.dispose();r.mat.dispose();r.rimMat.dispose();}
  for(const l of labels)l.el.remove();basis.remove(layer);panel.remove();
 }
 return {pose,snapshot,dispose,setActorVisibility(show){showActors=!!show;pose(current);},setLayerVisibility(show){showLayer=!!show;layer.visible=showLayer;panel.hidden=!showLayer;if(hybrid)for(const [id,r] of materials)nodes.get(id).material=showLayer?(Array.isArray(r.original)?r.list:r.list[0]):r.original;pose(current);},renderLabels(camera){for(const l of labels){const p=l.position.clone().applyMatrix4(l.isSource?basis.matrixWorld:layer.matrixWorld).project(camera);l.el.hidden=(!showLayer&&!l.isSource)||p.z>1||Math.abs(p.x)>1||Math.abs(p.y)>1;l.el.style.left=((p.x+1)*50)+'%';l.el.style.top=((1-p.y)*50)+'%';}}};
}
