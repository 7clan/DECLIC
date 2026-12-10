import * as T from 'three';
import {processScene} from './studio3d-process-scene.mjs';
import {biologicalEffects} from './studio3d-biological-effects.mjs';
import {sourceVisual} from './studio3d-source-visual.mjs';
import {componentLabels} from './studio3d-reference-labels.mjs';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';

// Trusted data-only viewer. No authored JavaScript, remote URLs or model callbacks.
export async function createReference(host,buffer,track,descriptor,progress,isCurrent){
 const gltf=await new GLTFLoader().parseAsync(buffer,'');
 const root=gltf.scene;
 function free(){root.traverse(o=>{o.geometry?.dispose();for(const m of [].concat(o.material||[])){m.dispose();}});}
 if(!isCurrent()){free();return null;}
 let renderer,controls,observer,visual,annotation,bio,process;
 try{
 const phases=track.phases;
 if(!Array.isArray(phases)||![1,81].includes(phases.length))throw Error('Unexpected reference phase count');
 const nodes=new Map();
 if(phases.length>1||(descriptor.external_static===true&&phases.length===1)){
  for(const [id] of Object.entries(track.meshes)){
   const o=root.children.find(o=>o.name===id);
   if(!o?.isMesh)throw Error('Source mesh instance not found: '+id);
   o.matrixAutoUpdate=false;if(track.scalar_field)o.material=o.material.clone();nodes.set(id,o);
  }
  if(nodes.size!==root.children.length)throw Error('Unexpected source scene hierarchy');
 }
 // MuJoCo source coordinates are Z-up; atlas packages also use source Z-up.
 // Apply one proper rotation to the whole model, never to individual anatomy.
 const basis=new T.Group();basis.rotation.x=-Math.PI/2;basis.add(root);
 if(track.biological_effects===true&&descriptor.external_static===true)bio=biologicalEffects(nodes,basis,track);
 const scene=new T.Scene();scene.background=new T.Color(0xf4f7fb);scene.add(basis);
 if(track.visual_scene){visual=sourceVisual(track.visual_scene,basis);root.visible=false;}else{
 scene.add(new T.HemisphereLight(0xffffff,0x73819a,2.0));
 const key=new T.DirectionalLight(0xffffff,3);key.position.set(2,4,3);scene.add(key);
 const fill=new T.DirectionalLight(0xffffff,1.3);fill.position.set(-3,1,-2);scene.add(fill);}

 renderer=new T.WebGLRenderer({antialias:true});renderer.localClippingEnabled=true;if(visual){renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;}renderer.setPixelRatio(Math.min(1.5,devicePixelRatio||1));
 renderer.domElement.setAttribute('aria-label','Interactive DÉCLIC reference model');
 renderer.domElement.style.cssText='width:100%;height:100%;display:block;touch-action:none';
 const camera=new T.PerspectiveCamera(40,1,.001,10000);
 controls=new OrbitControls(camera,renderer.domElement);controls.enableZoom=true;controls.enableRotate=true;controls.enablePan=true;
 const bounds=new T.Box3(),box=new T.Box3(),mat=new T.Matrix4();
 const layout=track.process_scene?.reference_layout,comparison=layout==='comparison',hybrid=layout==='overlay';
 const independent=track.process_scene?.representation==='schematic'&&!comparison;let showReference=false;
 const sourceLocal=new T.Box3(),schematicLocal=new T.Box3(),layoutOffset=new T.Vector3();
 const actorSizes=new Map((track.process_scene?.actors||[]).map(a=>[a.id,Math.max(...a.size)]));
 if(comparison){
  for(const [id,o] of nodes){o.geometry.computeBoundingBox();sourceLocal.union(o.geometry.boundingBox.clone().applyMatrix4(new T.Matrix4().set(...phases[0].world_transforms[id].flat())));}
  for(const phase of phases)for(const item of phase.process_instances||[])if(item.visible){const p=new T.Vector3(...item.position),r=(actorSizes.get(item.actor)||0)*item.scale;schematicLocal.expandByPoint(p.clone().addScalar(r));schematicLocal.expandByPoint(p.clone().addScalar(-r));}
  for(const r of track.process_scene.regions||[])if(r.style!=='hidden'){const p=new T.Vector3(...r.center),e=new T.Vector3(...r.extent).multiplyScalar(.5);schematicLocal.expandByPoint(p.clone().add(e));schematicLocal.expandByPoint(p.clone().sub(e));}
  for(const c of track.process_scene.conduits||[])for(const p of c.points){schematicLocal.expandByPoint(new T.Vector3(...p).addScalar(c.radius+.005));schematicLocal.expandByPoint(new T.Vector3(...p).addScalar(-c.radius-.005));}
  if(sourceLocal.isEmpty()||schematicLocal.isEmpty())throw Error('Comparison requires both visible reference and schematic bounds');
  layoutOffset.x=sourceLocal.max.x-schematicLocal.min.x+.18;
  layoutOffset.y=sourceLocal.getCenter(new T.Vector3()).y-schematicLocal.getCenter(new T.Vector3()).y;
  layoutOffset.z=sourceLocal.getCenter(new T.Vector3()).z-schematicLocal.getCenter(new T.Vector3()).z;
 }
 const schematicWorld=(p)=>p.add(layoutOffset).applyMatrix4(basisMatrix);
 basis.updateMatrixWorld(true);
 const basisMatrix=basis.matrixWorld.clone(),inverseBasis=basisMatrix.clone().invert();
 function pose(k){
  const r=phases[k];
  for(const [id,o] of nodes){
   const m=r.world_transforms[id];
   if(!Array.isArray(m)||m.length!==4||!m.every(v=>Array.isArray(v)&&v.length===4&&v.every(Number.isFinite)))throw Error('Invalid source transform: '+id);
   o.matrix.set(...m.flat());o.matrixWorldNeedsUpdate=true;
  }
  if(track.scalar_field){const f=track.scalar_field;for(const [id,o] of nodes){const v=r.field_values[id];if(!Number.isFinite(v))throw Error('Missing scalar field value');const t=Math.max(0,Math.min(1,(v-f.min)/(f.max-f.min)));o.material.color.setHSL((1-t)*.67,.86,.48);}}
  bio?.pose(k);process?.pose(k);visual?.pose(k);scene.updateMatrixWorld(true);
 }
 if(independent){root.visible=false;}else if(nodes.size){
  for(const [id,o] of nodes){
   o.geometry.computeBoundingBox();
   for(const phase of phases){
    const row=phase.world_transforms[id];mat.set(...row.flat()).premultiply(basisMatrix);
    box.copy(o.geometry.boundingBox).applyMatrix4(mat);bounds.union(box);
   }
  }
 }else bounds.setFromObject(root);
 if(bio)bounds.expandByScalar(.13);
 if(track.process_scene)for(const phase of phases)for(const item of phase.process_instances||[])if(item.visible)bounds.expandByPoint(schematicWorld(new T.Vector3(...item.position)));
 if(track.process_scene)for(const region of track.process_scene.regions||[])if(region.style!=='hidden')for(const x of [-1,1])for(const y of [-1,1])for(const z of [-1,1])bounds.expandByPoint(schematicWorld(new T.Vector3(...region.center).add(new T.Vector3(x*region.extent[0]/2,y*region.extent[1]/2,z*region.extent[2]/2))));
 if(independent||comparison||hybrid)for(const c of track.process_scene.conduits||[])for(const p of c.points){const v=schematicWorld(new T.Vector3(...p));bounds.expandByPoint(v.clone().addScalar(c.radius));bounds.expandByPoint(v.clone().addScalar(-c.radius));}
 if(bounds.isEmpty()||!Number.isFinite(bounds.min.lengthSq()+bounds.max.lengthSq()))throw Error('Invalid reference bounds');
 const center=bounds.getCenter(new T.Vector3()),size=bounds.getSize(new T.Vector3());
 const radius=Math.max(size.length()/2,1e-6);
 controls.target.copy(center);
 const direction=(comparison?new T.Vector3(.15,.35,1.4):new T.Vector3(1,.65,1.4)).normalize();
 const scrub=document.createElement('input');scrub.type='range';scrub.min='0';scrub.max=String(phases.length-1);scrub.step='1';scrub.id='studio-reference-phase';scrub.setAttribute('aria-label','Reference animation phase');scrub.disabled=phases.length===1;
 scrub.style.cssText='position:absolute;bottom:8px;left:12px;width:calc(100% - 24px);z-index:2;';
 const tag=document.createElement('div');tag.style.cssText='position:absolute;top:8px;left:8px;max-width:90%;padding:4px 7px;background:#ffffffdd;border-radius:4px;color:#334155;font:600 11px system-ui;pointer-events:none';

 const referenceTag=()=>comparison?(showReference?'Original retrieved reference · static':'Original reference + separate functional schematic · not anatomically registered'):hybrid?(showReference?'Original retrieved reference · static':'Original reference + illustrative overlay · not verified lumen'):independent?(showReference?'Original retrieved reference · static':'Independent functional schematic · no physical solver'):track.process_scene?'Schematic process scene · no physical solver':track.illustrative_motion===true?'Illustrative motion · no physical solver':descriptor.external_static?'Reference geometry · static':descriptor.native_authored?'AI-authored native MuJoCo':descriptor.generated?'AI-authored solver · experimental':phases.length>1?'Reference geometry · solver test':'Reference geometry · static';
 tag.textContent=referenceTag();
 host.style.position='relative';host.replaceChildren(renderer.domElement,tag,scrub);
 if(track.process_scene&&descriptor.external_static===true)process=processScene(nodes,basis,track,host,{offset:layoutOffset,sourceLabel:comparison?sourceLocal.getCenter(new T.Vector3()).add(new T.Vector3(0,0,sourceLocal.getSize(new T.Vector3()).z/2+.05)):null});
 const representationButton=document.createElement('button');representationButton.type='button';representationButton.textContent='Show original reference';representationButton.style.cssText='position:absolute;top:8px;right:8px;z-index:4;padding:5px 9px';if(independent||comparison||hybrid){host.append(representationButton);representationButton.onclick=()=>{showReference=!showReference;root.visible=independent?showReference:true;process.setLayerVisibility(!showReference);tag.textContent=referenceTag();representationButton.textContent=showReference?'Show functional schematic':'Show original reference';render();};}
 const bioLegend=document.createElement('div');bioLegend.style.cssText='position:absolute;bottom:30px;left:12px;right:12px;font:600 12px system-ui;background:#ffffffdd;color:#075985;padding:5px;pointer-events:none';bioLegend.hidden=true;if(bio)host.append(bioLegend);
 const legend=document.createElement('div');if(track.scalar_field){const f=track.scalar_field;legend.style.cssText='position:absolute;right:12px;bottom:30px;background:white;padding:6px;color:#334155;font:12px system-ui;';legend.textContent=f.min.toFixed(2)+' – '+f.max.toFixed(2)+' '+f.unit;const bar=document.createElement('div');bar.style.cssText='height:9px;width:130px;background:linear-gradient(to right,blue,cyan,lime,yellow,red)';legend.append(bar);host.append(legend);}
 let index=0,frames=0,first=true,followSource=!!visual;
 let workspaceMode='restore',workspaceIds=[],sectionIsolated=false,sectionPlane=null,sectionView=null,splitGap=0,transitionRAF=0,transitioning=false,transitionCount=0;
 function cancelTransition(){cancelAnimationFrame(transitionRAF);transitionRAF=0;transitioning=false;}
 controls.addEventListener('start',()=>{cancelTransition();followSource=false;});
 const splitRoot=new T.Group();basis.add(splitRoot);const splitNodes=new Map();
 const originalMaterials=new Map([...nodes].map(([id,o])=>[id,o.material])),translucent=new Map(),sectionMaterials=new Map();
 const follow=document.createElement('button');follow.type='button';follow.textContent='Source camera';follow.style.cssText='position:absolute;top:8px;right:8px;z-index:3;';if(visual){host.append(follow);follow.onclick=()=>{cancelTransition();followSource=true;visual.applyCamera(index,camera,controls,basisMatrix);render();};controls.addEventListener('start',()=>{followSource=false;});}
 annotation=componentLabels(host,nodes,track.labels||[],inverseBasis,{lesson:!!descriptor.native_pdf});
 function render(){bio?.syncVisibility();if(bio){const state=bio.snapshot();bioLegend.hidden=!state.visibleSignals;bioLegend.textContent=state.activeSignals.map(s=>s.label+' — '+(track.meshes[s.component].source_mesh_name||s.component)).join(' | ')+' · Schematic activity, not a measured flow path';}renderer.render(scene,camera);process?.renderLabels(camera);if(!independent||showReference)annotation.render(camera);}
 function fit(){
  const w=Math.max(1,host.clientWidth),h=Math.max(1,host.clientHeight);
  renderer.setSize(w,h,false);camera.aspect=w/h;
  if(first){const half=Math.atan(Math.tan(camera.fov*Math.PI/360)*Math.min(1,camera.aspect));const distance=radius*1.08/Math.sin(half);
   camera.position.copy(center).addScaledVector(direction,distance);camera.near=Math.max(radius/2000,1e-8);camera.far=Math.max(distance*30,radius*100);controls.minDistance=radius*.05;controls.maxDistance=radius*50;first=false;controls.update();}
  if(followSource)visual.applyCamera(index,camera,controls,basisMatrix);camera.updateProjectionMatrix();render();
 }
 function view(action){
  cancelTransition();followSource=false;
  if(action==='fit'){
   const half=Math.atan(Math.tan(camera.fov*Math.PI/360)*Math.min(1,camera.aspect));
   const distance=radius*1.04/Math.max(.01,Math.sin(half));
   const dir=camera.position.clone().sub(controls.target).normalize();if(dir.lengthSq()<1e-9)dir.copy(direction);
   controls.target.copy(center);camera.position.copy(center).addScaledVector(dir,distance);camera.near=Math.max(radius/3000,1e-8);camera.far=Math.max(distance*50,radius*100);camera.updateProjectionMatrix();
  }else{
   const offset=camera.position.clone().sub(controls.target);
   if(action==='in'||action==='out')offset.setLength(T.MathUtils.clamp(offset.length()*(action==='in'?.8:1.25),controls.minDistance,controls.maxDistance));
   else if(action==='left'||action==='right')offset.applyAxisAngle(camera.up.clone().normalize(),action==='left'?Math.PI/12:-Math.PI/12);
   else return;
   camera.position.copy(controls.target).add(offset);
  }
  controls.update();render();
 }
 function clearSplit(){
  for(const pair of splitNodes.values())for(const mesh of pair){splitRoot.remove(mesh);for(const m of [].concat(mesh.material))m.dispose();}
  splitNodes.clear();
 }
 function splitPlanes(){
  const delta=sectionPlane.normal.clone().multiplyScalar(splitGap/2);
  return [sectionPlane.clone().translate(delta),sectionPlane.clone().negate().translate(delta.clone().negate())];
 }
 function updateSplit(){
  if(!splitNodes.size)return;
  const delta=sectionPlane.normal.clone().multiplyScalar(splitGap/2).applyMatrix4(inverseBasis).sub(new T.Vector3().applyMatrix4(inverseBasis));
  const planes=splitPlanes();
  for(const [id,pair] of splitNodes){const src=nodes.get(id);pair.forEach((m,i)=>{m.matrix.copy(src.matrix);m.matrix.elements[12]+=delta.x*(i===0?1:-1);m.matrix.elements[13]+=delta.y*(i===0?1:-1);m.matrix.elements[14]+=delta.z*(i===0?1:-1);m.matrixWorldNeedsUpdate=true;for(const mat of [].concat(m.material))mat.clippingPlanes=[planes[i]];});}
 }
 function workspace(action,ids=[],options={}){
  cancelTransition();const oldPosition=camera.position.clone(),oldTarget=controls.target.clone();
  const allowed=new Set(['focus','isolate','transparent','section','restore','explain']);
  if(!allowed.has(action)||!Array.isArray(ids)||ids.some(id=>!nodes.has(id)))throw Error('Invalid source-bound workspace command');
  const selected=new Set(ids),mode=action==='restore'?'restore':action;
  if(['focus','isolate','transparent','section'].includes(mode)&&!ids.length)throw Error('Select existing components');
  if(action==='explain'){annotation.setActive(ids.length?ids:null);render();return snapshot();}
  workspaceMode=mode;workspaceIds=[...selected];sectionIsolated=mode==='section'&&(options.isolateSection===true||options.isolateView===true);
  const isolate=mode==='isolate'||sectionIsolated||options.isolateView===true;
  clearSplit();sectionView=null;splitGap=0;sectionPlane=null;renderer.clippingPlanes=[];
  for(const [id,o] of nodes){
   o.visible=!isolate||selected.has(id);
   const original=originalMaterials.get(id);
   if(mode==='transparent'&&selected.has(id)){
    if(!translucent.has(id)){const materials=[].concat(original).map(m=>{const clone=m.clone();clone.opacity=Math.min(m.opacity,.22);clone.transparent=true;clone.depthWrite=false;return clone;});translucent.set(id,Array.isArray(original)?materials:materials[0]);}
    o.material=translucent.get(id);
   }else o.material=original;
  }
  visual?.setPresentation(mode,ids.map(id=>track.meshes[id].geom_index),null,isolate);
  if(mode==='restore'){annotation.setActive(null);followSource=!!visual;if(followSource)visual.applyCamera(index,camera,controls,basisMatrix);else view('fit');}
  else{
   annotation.setActive(ids);
   if(mode==='focus'||mode==='isolate'||mode==='section'||(mode==='transparent'&&options.smooth)){
    scene.updateMatrixWorld(true);const b=new T.Box3();
    // Frame the selected components across this teaching interval.
    const range=options.phaseRange;
    if(Array.isArray(range)&&range.length===2&&range.every(Number.isFinite)){
     const lo=Math.max(0,Math.floor(range[0]*(phases.length-1))),hi=Math.min(phases.length-1,Math.ceil(range[1]*(phases.length-1)));
     for(const id of ids)for(let k=lo;k<=hi;k++){
      const matrix=new T.Matrix4().set(...phases[k].world_transforms[id].flat()).premultiply(basisMatrix);
      b.union(new T.Box3().copy(nodes.get(id).geometry.boundingBox).applyMatrix4(matrix));
     }
    }else for(const id of ids)b.union(new T.Box3().copy(nodes.get(id).geometry.boundingBox).applyMatrix4(nodes.get(id).matrixWorld));
    if(b.isEmpty())throw Error('Selected geometry has no bounds');
    const target=b.getCenter(new T.Vector3()),r=Math.max(b.getSize(new T.Vector3()).length()/2,1e-5);
    const dir=camera.position.clone().sub(controls.target).normalize(),half=Math.atan(Math.tan(camera.fov*Math.PI/360)*Math.min(1,camera.aspect));
    followSource=false;controls.target.copy(target);camera.position.copy(target).addScaledVector(dir,1.35*r/Math.max(.01,Math.sin(half)));camera.near=Math.max(1e-6,r/3000);camera.far=Math.max(radius*100,r*100);controls.minDistance=Math.max(1e-6,r*.05);controls.maxDistance=radius*50;
    if(mode==='section'){
     const v=options.sectionView||{},axis=['x','y','z'].includes(v.axis)?v.axis:'camera',position=Number.isFinite(v.position)?T.MathUtils.clamp(v.position,.05,.95):.5,side=['negative','both'].includes(v.side)?v.side:'positive',transparent=v.transparent===true;
     const normal=axis==='camera'?dir.clone().negate():new T.Vector3(axis==='x'?1:0,axis==='y'?1:0,axis==='z'?1:0).transformDirection(basisMatrix);
     const extent=b.getSize(new T.Vector3()),width=Math.abs(normal.x)*extent.x+Math.abs(normal.y)*extent.y+Math.abs(normal.z)*extent.z;
     sectionView={axis,position,side,transparent};
     sectionPlane=new T.Plane().setFromNormalAndCoplanarPoint(normal,target.clone().addScaledVector(normal,(position-.5)*width));
     if(side==='negative')sectionPlane.negate();
     if(side==='both'){
      splitGap=Math.max(r*.25,1e-5);
      camera.position.copy(target).addScaledVector(dir,1.65*r/Math.max(.01,Math.sin(half)));
      if(!visual){
       for(const id of ids){const o=nodes.get(id);o.visible=false;const pair=[0,1].map(()=>{const m=o.clone(false);m.visible=true;m.matrixAutoUpdate=false;m.material=Array.isArray(o.material)?o.material.map(x=>x.clone()):o.material.clone();for(const mat of [].concat(m.material)){mat.clipShadows=true;if(transparent){mat.transparent=true;mat.opacity=Math.min(mat.opacity,.22);mat.depthWrite=false;}}splitRoot.add(m);return m;});splitNodes.set(id,pair);}
       updateSplit();
      }
      // Original label anchors no longer coincide with shifted visual copies.
      annotation.setActive([]);
     }else for(const id of ids){const original=originalMaterials.get(id);if(!sectionMaterials.has(id)){const cloned=[].concat(original).map(m=>m.clone());sectionMaterials.set(id,Array.isArray(original)?cloned:cloned[0]);}const m=sectionMaterials.get(id);[].concat(m).forEach((material,i)=>{const src=[].concat(original)[i];material.clippingPlanes=[sectionPlane];material.clipShadows=true;material.transparent=transparent||src.transparent;material.opacity=transparent?Math.min(src.opacity,.22):src.opacity;material.depthWrite=transparent?false:src.depthWrite;});nodes.get(id).material=m;}
     visual?.setPresentation(mode,ids.map(id=>track.meshes[id].geom_index),sectionPlane,isolate,{...sectionView,gap:splitGap});
    }
    camera.updateProjectionMatrix();controls.update();
   }
  }
  tag.textContent=mode==='section'?(sectionView?.side==='both'?'Separated clipped views · not solid cut':'Section view · existing geometry only'):mode==='isolate'?'Isolated source components':mode==='transparent'?'Translucent source components':mode==='focus'?'Focused source components':referenceTag();
  const goalPosition=camera.position.clone(),goalTarget=controls.target.clone(),resumeSource=followSource;
  if(options.smooth&&!window.matchMedia('(prefers-reduced-motion: reduce)').matches&&oldPosition.distanceTo(goalPosition)+oldTarget.distanceTo(goalTarget)>1e-7){
   followSource=false;transitioning=true;transitionCount++;const start=performance.now();
   camera.position.copy(oldPosition);controls.target.copy(oldTarget);
   const tick=now=>{
    if(!transitioning)return;
    const t=Math.min(1,(now-start)/700),u=t*t*(3-2*t);
    camera.position.lerpVectors(oldPosition,goalPosition,u);controls.target.lerpVectors(oldTarget,goalTarget,u);camera.lookAt(controls.target);render();
    if(t<1)transitionRAF=requestAnimationFrame(tick);
    else{transitioning=false;transitionRAF=0;followSource=resumeSource;controls.update();render();}
   };transitionRAF=requestAnimationFrame(tick);
  }
  render();return snapshot();
 }
 function update(p){
  index=Math.max(0,Math.min(phases.length-1,Math.round(p*(phases.length-1))));
  pose(index);updateSplit();if(followSource)visual.applyCamera(index,camera,controls,basisMatrix);scrub.value=String(index);render();
  if(track.scalar_field)tag.textContent='AI-authored diffusion · t = '+phases[index].time.toFixed(3)+' · max '+Math.max(...Object.values(phases[index].field_values)).toFixed(3)+' '+track.scalar_field.unit;
  host.dataset.progress=String(phases.length===1?0:index/(phases.length-1));
  host.dataset.referencePhase=String(index);host.dataset.referenceFrames=String(++frames);
  host.dataset.referenceTriangles=String(renderer.info.render.triangles);
 }
 function snapshot(){
  scene.updateMatrixWorld(true);const source={};
  for(const [id,o] of nodes){const e=o.matrixWorld.clone().premultiply(inverseBasis).elements;source[id]=Array.from({length:4},(_,i)=>Array.from({length:4},(_,j)=>e[4*j+i]));}
  return {processScene:process?.snapshot()||null,biologicalEffects:bio?.snapshot()||null,phase:index,sectionIsolated,sectionView,splitGap,splitCopies:visual?.summary().splitCopies??splitNodes.size*2,cameraTransitioning:transitioning,cameraTransitionCount:transitionCount,clippingPlanes:sectionPlane?[{normal:sectionPlane.normal.toArray(),constant:sectionPlane.constant}]:[],workspaceMode,workspaceIds:[...workspaceIds],referenceVisible:root.visible&&[...nodes.values()].some(o=>o.visible),referenceLayout:layout||null,sourceTransforms:source,meshInstances:root.children.length,drawTriangles:renderer.info.render.triangles,camera:camera.position.toArray(),cameraTarget:controls.target.toArray(),cameraDistance:camera.position.distanceTo(controls.target),sourceVisual:visual?.summary()||null,staticVisual:descriptor.external_static===true?{visibleSourceObjects:[...nodes.values()].filter(o=>o.visible).length,sectionedSourceObjects:sectionPlane?workspaceIds.length:0,translucentSourceObjects:workspaceMode==='transparent'||sectionView?.transparent?workspaceIds.length:0,visibleIds:[...nodes].filter(([id,o])=>o.visible).map(([id])=>id)}:null,labels:annotation?.summary()||[]};
 }
 controls.addEventListener('change',render);observer=new ResizeObserver(fit);observer.observe(host);
 scrub.addEventListener('input',()=>update(Number(scrub.value)/Math.max(1,phases.length-1)));
 pose(0);visual?.configureShadows(radius);fit();update(progress);
 host.dataset.ready='true';host.dataset.referenceModel=descriptor.id;
 return {update,snapshot,view,workspace,setProcessActorVisibility(show){process?.setActorVisibility(show);render();},setProcessReferenceVisibility(show){if(!comparison&&!hybrid)return;root.visible=!!show;render();},setAnnotations(labels,reset=false,distinguish=false){annotation.setEntries(labels,reset,distinguish);render();},setLabels(ids){annotation.setActive(ids);render();},dispose(){cancelTransition();clearSplit();observer.disconnect();controls.dispose();annotation?.dispose();visual?.dispose();bio?.dispose();process?.dispose();for(const m of [...translucent.values(),...sectionMaterials.values()])for(const mat of [].concat(m))mat.dispose();for(const [id,o] of nodes)o.material=originalMaterials.get(id);free();renderer.dispose();renderer.domElement.remove();tag.remove();representationButton.remove();scrub.remove();follow.remove();legend.remove();bioLegend.remove();for(const k of ['ready','referenceModel','referencePhase','referenceFrames','referenceTriangles','progress'])delete host.dataset[k];}};
 }catch(error){observer?.disconnect();controls?.dispose();annotation?.dispose();visual?.dispose();bio?.dispose();process?.dispose();renderer?.dispose();free();throw error;}
}
