import * as THREE from 'three';
import {buildScene} from './studio3d-code-runtime.mjs';
import {spatialTools,normalizeLabelArguments} from './studio3d-spatial.mjs';
import {assembleGraph} from './studio3d-graph.mjs';
import {componentVisibility} from './component-visibility-probe.mjs';
import {physicalMeshBounds,applyInspectionCutaway,restoreInspectionCutaway,boxCorners,fitPhysicalDistance,stableMarginLabels,motionPixelFraction,selectMotionView,disjointProjectionOverlap} from './studio3d-inspection.mjs';
// Runs only inside an opaque-origin frame's disposable worker.
let send=()=>{},section=false;
const sectionPlane=new THREE.Plane(),exposures=[];
let graphTargets=null,visualTargets=null,unclassifiedVisualIds=[];
let graphInspector=null,inspectionMeshes=[],inspectionShells=[],autoCutaway=false,showLabels=true,physicalBox=null,labelGroup=null;
const callouts=[],legacyLabels=[];let visibleLabels=0,frameDiagnostics={},labelLayout=null,labelScreenPositions=[];
let inspectionOnly=false,motionFraming=null,normalPresentation=null;
let renderer,scene,camera,update=()=>{},center=new THREE.Vector3(),radius=4,angle=.72,elevation=.42,zoom=1,progress=0;
function render(probe=false){
 const aspect=camera.aspect,half=Math.atan(Math.tan(camera.fov*Math.PI/360)*Math.min(1,aspect));
 const dir=new THREE.Vector3(Math.sin(angle)*Math.cos(elevation),Math.sin(elevation),Math.cos(angle)*Math.cos(elevation));
 const dist=(physicalBox?fitPhysicalDistance(THREE,physicalBox,center,dir,camera.fov,aspect,showLabels&&callouts.length>0):radius*1.12/Math.sin(half))*zoom;
 camera.position.copy(center).addScaledVector(dir,dist);
 camera.lookAt(center);camera.near=Math.max(.001,dist/1000);camera.far=Math.max(100,dist*100);camera.updateProjectionMatrix();camera.updateMatrixWorld(true);
 if(probe){labelGroup.visible=false;for(const o of legacyLabels)o.visible=false;}
 else layoutLabels();
 frameDiagnostics={camera_distance:dist,physical_radius:radius,physical_bounds:physicalBox?{min:physicalBox.min.toArray(),max:physicalBox.max.toArray()}:null,label_count:callouts.length+legacyLabels.length,visible_labels:visibleLabels,label_screen_positions:labelScreenPositions,fallback_label_count:callouts.filter(r=>r.fallback).length,shells:inspectionShells,automatic_cutaway:autoCutaway,inspection_policy:'manual_opt_in',temporary_faded_mesh_count:0,motion_framing:motionFraming};
 // Record actual per-mesh local clipping independently of temporary shell
 // opacity and visibility flags. A component may be visible yet fully clipped.
 let localClippedMeshes=0;
 scene.traverse(o=>{if(o.isMesh&&[].concat(o.material||[]).some(m=>m?.clippingPlanes?.length))localClippedMeshes++;});
 frameDiagnostics.local_clipped_mesh_count=localClippedMeshes;
 frameDiagnostics.camera_facing_exposure_count=exposures.length;
 const saved=autoCutaway?applyInspectionCutaway(inspectionMeshes):[];
 frameDiagnostics.temporary_faded_mesh_count=saved.length;
 try{
 // Only explicitly registered enclosing structures follow the viewing angle.
 for(const {plane,anchor} of exposures){const n=anchor.clone().sub(camera.position);if(n.lengthSq()>1e-12)plane.setFromNormalAndCoplanarPoint(n.normalize(),anchor);}
 // Reversible inspection mode, independent of generated animation.
 if(section){
  const n=center.clone().sub(camera.position).normalize();
  sectionPlane.setFromNormalAndCoplanarPoint(n,center);renderer.clippingPlanes=[sectionPlane];
  // After clipping away front faces, the surviving interior-facing surfaces
  // can be back faces. Draw both sides during inspection only.
  const changed=new Map();
  scene.traverse(o=>{
   if(!o.isMesh||!o.material)return;
   for(const m of Array.isArray(o.material)?o.material:[o.material]){
    if(m&&m.side!==THREE.DoubleSide&&!changed.has(m)){
     changed.set(m,m.side);m.side=THREE.DoubleSide;m.needsUpdate=true;
    }
   }
  });
  try{renderer.render(scene,camera);}
  finally{for(const [m,side] of changed){m.side=side;m.needsUpdate=true;}}
 }else{renderer.clippingPlanes=[];renderer.render(scene,camera);}
 }finally{restoreInspectionCutaway(saved);}
}
function chooseFixedMotionCamera(){
 // Only deterministic declarative graphs: legacy executable animations may
 // depend on playback history. Keep explicit inspection views and user orbit.
 if(!graphInspector||!physicalBox)return;
 const start=performance.now(),original=[angle,elevation,zoom],views=[];
 let triangles=0;scene.traverse(o=>{if(o.isMesh)triangles+=Math.floor((o.geometry?.index?.count??o.geometry?.attributes?.position?.count??0)/3);});
 const targets=autoCutaway?visualTargets:graphTargets;
 const targetCount=Object.keys(targets||{}).length;
 const coverageEnabled=targetCount>1&&targetCount<=12&&triangles<=100000;
 const phases=[.05,.27,.52,.78,.95];
 const poses=[original,[0,.22,1],[Math.PI/2,.22,1],[-.72,.42,1]];
 const width=160,height=Math.max(48,Math.min(240,Math.round(width/camera.aspect)));
 const previous=renderer.getRenderTarget();
 let target=null,error=null;
 try{
  target=new THREE.WebGLRenderTarget(width,height);
  renderer.setRenderTarget(target);
  for(const pose of poses){
   if(performance.now()-start>1800)break;
   [angle,elevation,zoom]=pose;
   let prior=null;const differences=[],coverages=[];
   for(const p of phases){
    update(p);render(true);
    if(coverageEnabled){
     const savedInspection=autoCutaway?applyInspectionCutaway(inspectionMeshes):[];
     let c;try{c=componentVisibility(THREE,scene,camera,targets,{sampleLimit:12}).components;}finally{restoreInspectionCutaway(savedInspection);}
     const fractions=c.map(r=>r.tested>0&&Number.isFinite(r.visible_fraction)?r.visible_fraction:0);
     const projection=autoCutaway?disjointProjectionOverlap(THREE,Object.fromEntries(Object.entries(visualTargets).map(([id,root])=>[id,physicalMeshBounds(THREE,root)])),camera):null;
     coverages.push({phase:p,projected_disjoint_overlap:projection,visible_count:fractions.filter(v=>v>=.1).length,minimum_fraction:Math.min(...fractions),fractions:c.map((r,i)=>({id:r.id,fraction:fractions[i]}))});
    }
    const pixels=new Uint8Array(width*height*4);
    renderer.readRenderTargetPixels(target,0,0,width,height,pixels);
    if(prior)differences.push(motionPixelFraction(prior,pixels));
    prior=pixels;
    if(performance.now()-start>1800)break;
   }
   if(differences.length===phases.length-1)views.push({camera:pose,differences,coverages});
  }
 }catch(e){error=String(e?.message||e).slice(0,160);}
 finally{
  renderer.setRenderTarget(previous);if(target)target.dispose();
  // Motion-pixel change alone can reward a view that hides a moving body.
  // Compare visibility over all probed phases first; preserve the existing
  // motion ranking among views with equivalent coverage. No mesh is hidden.
  let candidates=views,coverageSelection=false;
  if(coverageEnabled){
   const full=views.filter(v=>v.coverages.length===phases.length);
   if(full.length){
    for(const v of full){
     v.min_visible_count=Math.min(...v.coverages.map(c=>c.visible_count));
     v.mean_visible_count=v.coverages.reduce((a,c)=>a+c.visible_count,0)/phases.length;
     v.min_component_fraction=Math.min(...v.coverages.map(c=>c.minimum_fraction));
    }
    const bestMin=Math.max(...full.map(v=>v.min_visible_count));
    const complete=full.filter(v=>v.min_visible_count===bestMin);
    const bestMean=Math.max(...complete.map(v=>v.mean_visible_count));
    const comparable=complete.filter(v=>v.mean_visible_count>=bestMean-.01);
    const bestFraction=Math.max(...comparable.map(v=>v.min_component_fraction));
    candidates=comparable.filter(v=>v.min_component_fraction>=bestFraction-.05);
    if(autoCutaway&&candidates.length){
     for(const v of candidates)v.mean_projection_overlap=v.coverages.reduce((n,c)=>n+(c.projected_disjoint_overlap?.max_overlap||0),0)/phases.length;
     const least=Math.min(...candidates.map(v=>v.mean_projection_overlap));
     candidates=candidates.filter(v=>v.mean_projection_overlap<=least+.025);
    }
    coverageSelection=true;
   }
  }
  const chosen=selectMotionView(candidates);
  [angle,elevation,zoom]=chosen?.camera||original;
  update(progress);
  motionFraming={method:coverageSelection?'fixed_view_component_coverage_and_motion_probe':'fixed_view_geometry_pixel_probe',coverage_enabled:coverageEnabled,coverage_target_count:targetCount,visual_target_ids:Object.keys(visualTargets||{}),unclassified_visual_ids:unclassifiedVisualIds,coverage_triangle_count:triangles,sample_phases:phases,probe_size:[width,height],views,
    selected_camera:[angle,elevation,zoom],selected_repeatable_motion:chosen?.repeatable_motion??null,
    elapsed_ms:Math.round(performance.now()-start),error,labels_excluded:true,inspection_mode:autoCutaway,
    note:'Camera selected once at initialization; no physics or materials modified; not proof of scientific accuracy.'};
 }
}
function label(text,object,offset=[0,0,0],visual=null,options={}){
 ({offset,visual,options}=normalizeLabelArguments(offset,visual,options));
 const c=new OffscreenCanvas(512,64);let ctx=c.getContext('2d');
 const t=String(text).slice(0,100),font='bold 40px sans-serif';
 ctx.font=font;
 if(visual){c.width=Math.max(96,Math.min(512,Math.ceil(ctx.measureText(t).width+20)));ctx=c.getContext('2d');}
 ctx.font=font;ctx.textAlign='center';ctx.textBaseline='middle';ctx.direction=/[\u0600-\u06ff]/.test(t)?'rtl':'ltr';
 const w=Math.min(c.width-12,ctx.measureText(t).width);
 ctx.lineWidth=4;ctx.lineJoin='round';ctx.strokeStyle='rgba(255,255,255,.95)';ctx.strokeText(t,c.width/2,32,w);ctx.fillStyle='#192b40';ctx.fillText(t,c.width/2,32,w);
 const texture=new THREE.CanvasTexture(c);texture.colorSpace=THREE.SRGBColorSpace;
 const sprite=new THREE.Sprite(new THREE.SpriteMaterial({map:texture,transparent:true,depthTest:false,depthWrite:false}));sprite.renderOrder=1001;
 if(!visual){sprite.scale.set(2,.25,1);sprite.position.set(...offset);(object||scene).add(sprite);legacyLabels.push(sprite);return sprite;}
 const line=new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(),new THREE.Vector3()]),new THREE.LineBasicMaterial({color:0x52657a,transparent:true,opacity:.8,depthTest:false,depthWrite:false}));line.frustumCulled=false;line.renderOrder=1000;
 labelGroup.add(sprite,line);callouts.push({sprite,line,object,visual,id:callouts.length,priority:options.priority||0,fallback:!!options.fallback,textureAspect:c.width/c.height});return sprite;
}
function layoutLabels(){
 labelGroup.visible=showLabels;for(const o of legacyLabels)o.visible=showLabels;
 visibleLabels=showLabels?legacyLabels.length:0;labelScreenPositions=[];
 for(const {sprite,line} of callouts){sprite.visible=false;line.visible=false;}
 if(!showLabels||!physicalBox||!callouts.length)return;
 const width=renderer.domElement.width,height=renderer.domElement.height;
 const project=p=>{const q=p.clone().project(camera);return {x:(q.x+1)*width/2,y:(1-q.y)*height/2,z:q.z};};
 const projected=boxCorners(THREE,physicalBox).map(project);
 const rect={left:Math.min(...projected.map(p=>p.x)),right:Math.max(...projected.map(p=>p.x))};
 const items=[];
 for(const r of callouts){
  let visible=true;for(let p=r.object;p;p=p.parent)if(!p.visible)visible=false;
  if(!visible)continue;
  const box=physicalMeshBounds(THREE,r.visual);if(box.isEmpty())continue;
  const anchor=box.getCenter(new THREE.Vector3()),p=project(anchor);
  if(p.z< -1||p.z>1)continue;
  const desiredHeight=26,aspect=r.textureAspect||8;
  const w=Math.min(Math.max(64,desiredHeight*aspect),Math.max(64,width*.25)),h=w/aspect;
  items.push({...r,anchor,...p,w,h});
 }
 const unproject=(x,y,z)=>new THREE.Vector3(2*x/width-1,1-2*y/height,z).unproject(camera);
 labelLayout=stableMarginLabels(items,rect,width,height,labelLayout);
 for(const item of labelLayout.items){
  const {sprite,line,anchor,z,w,h,left,top,side}=item;
  const x=left+w/2,y=top+h/2,pos=unproject(x,y,z);
  const edge=unproject(side===0?left+w:left,y,z);
  const scale=pos.distanceTo(unproject(x+1,y,z));
  sprite.position.copy(pos);sprite.scale.set(w*scale,h*scale,1);sprite.visible=true;
  const a=line.geometry.attributes.position;a.setXYZ(0,anchor.x,anchor.y,anchor.z);a.setXYZ(1,edge.x,edge.y,edge.z);a.needsUpdate=true;line.visible=true;
  visibleLabels++;labelScreenPositions.push({id:item.id,left,top,w,h,anchor_x:item.x,anchor_y:item.y});
 }
}
// Generic procedural scene measurement on explicit inspection requests.
function inspectProceduralScene(){
 scene.updateMatrixWorld(true);const transforms=[];let total=0;
 scene.traverse(o=>{if(!o.isMesh&&!o.isLine&&!o.isPoints)return;total++;if(transforms.length>=256)return;
 let visible=true;for(let q=o;q;q=q.parent)if(!q.visible)visible=false;
 transforms.push({id:o.uuid,name:o.name||o.parent?.name||'',matrix_world:o.matrixWorld.toArray(),visible,vertices:o.geometry?.attributes?.position?.count??0});});
 return {kind:'procedural_scene',geometry_objects:total,transforms,truncated:total>transforms.length,note:'Measured mesh transforms; not proof of physical or source accuracy.'};
}
function handle({data:m}){
 try{
  if(m.kind==='init'){
   // No API credentials, private state, or main-window references are sent.
   // The document CSP denies fetch/importScripts destinations. Disallow
   // ordinary nested worker constructors as additional defense in depth.
   for(const name of ['Worker','SharedWorker','BroadcastChannel','WebTransport']){
    try{Object.defineProperty(self,name,{value:undefined,writable:false,configurable:false});}catch{}
   }
   inspectionOnly=m.inspectionOnly===true;
   // Data-only inspection uses the identical scene graph and isolated worker,
   // but must not initialize WebGL or perform GPU draws for CPU measurements.
   if(!inspectionOnly){renderer=new THREE.WebGLRenderer({canvas:m.canvas,antialias:true});renderer.setSize(m.width,m.height,false);renderer.localClippingEnabled=true;}
   scene=new THREE.Scene();scene.background=new THREE.Color(0xf4f7fb);labelGroup=new THREE.Group();labelGroup.name='inspection-labels';scene.add(labelGroup);
   scene.add(new THREE.HemisphereLight(0xffffff,0x65748c,2.2));const key=new THREE.DirectionalLight(0xffffff,2.8);key.position.set(8,12,9);scene.add(key);
   camera=new THREE.PerspectiveCamera(42,m.width/m.height,.01,10000);
   let specified=false;
   const helperObjects=new Set();
   const api=Object.freeze({assembleGraph:data=>{const built=assembleGraph(THREE,scene,api,data);graphInspector=built.inspect;graphTargets=Object.fromEntries(data.parts.filter(p=>p.physical&&built.parts[p.id]).map(p=>[p.id,built.parts[p.id]]));visualTargets=Object.fromEntries(built.inspect().inventory.filter(r=>r.meshes>0&&built.visuals[r.id]).map(r=>[r.id,built.visuals[r.id]]));unclassifiedVisualIds=Object.keys(visualTargets).filter(k=>!(k in graphTargets));inspectionMeshes=built.inspectionMeshes;inspectionShells=built.inspectionShells;/* Candidate shells are suggestions, never permission to hide solids. */autoCutaway=false;return built.update;},...spatialTools(THREE,{onCreate:o=>helperObjects.add(o),onExpose:e=>exposures.push(e)}),label,bounds:(xyz,r,box)=>{if(Array.isArray(xyz)&&xyz.length===3&&xyz.every(Number.isFinite)&&Number.isFinite(r)&&r>0){center.set(...xyz);radius=Math.max(.01,Math.min(1e5,r));specified=true;if(Array.isArray(box)&&box.length===2&&box.every(v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite)))physicalBox=new THREE.Box3(new THREE.Vector3(...box[0]),new THREE.Vector3(...box[1]));}}});
   const result=buildScene(m.code,THREE,scene,api);if(typeof result==='function')update=result;
   update(0);
   // Only attach previously unparented helper-created roots. Explicit parent
   // groups remain untouched; attach:false opts out for intentional detachment.
   for(const object of helperObjects)if(!object.parent)scene.add(object);
   helperObjects.clear();
   if(!specified){const box=new THREE.Box3().setFromObject(scene);if(!box.isEmpty()){const sphere=box.getBoundingSphere(new THREE.Sphere());center.copy(sphere.center);radius=Math.max(.01,sphere.radius);}}
   progress=m.progress;update(progress);if(!inspectionOnly){chooseFixedMotionCamera();render();}
   send({kind:'done',camera:[angle,elevation,zoom],progress,section,showLabels,autoCutaway,visual:frameDiagnostics});
  }else if(m.kind==='frame'&&inspectionOnly){
   if(!m.inspect||!graphInspector)throw Error('Data-only inspection requires a declarative graph');
   if(Number.isFinite(m.progress)){progress=Math.max(0,Math.min(1,m.progress));update(progress);}
   // Rest pose and causal sampling are obtained from the same graph inspector
   // as the graphical path; no camera, labels, shader or material work here.
   const graph=graphInspector(m.causal===true);
   send({kind:'done',camera:[angle,elevation,zoom],progress,section,showLabels,autoCutaway,visual:{inspection_only:true},graph});
  }else if(m.kind==='frame'&&renderer){
   if(typeof m.section==='boolean')section=m.section;if(typeof m.showLabels==='boolean')showLabels=m.showLabels;
   const inspectionChanged=typeof m.autoCutaway==='boolean'&&autoCutaway!==(m.autoCutaway&&inspectionMeshes.length>0);
   if(inspectionChanged){
    if(m.autoCutaway){normalPresentation={camera:[angle,elevation,zoom],motionFraming};autoCutaway=true;labelLayout=null;chooseFixedMotionCamera();}
    else{autoCutaway=false;if(normalPresentation){[angle,elevation,zoom]=normalPresentation.camera;motionFraming=normalPresentation.motionFraming;}normalPresentation=null;labelLayout=null;}
   }
   if(Number.isFinite(m.progress)){progress=Math.max(0,Math.min(1,m.progress));update(progress);}
   if(Array.isArray(m.camera)&&m.camera.length===3&&m.camera.every(Number.isFinite)){angle=m.camera[0];elevation=Math.max(-1.56,Math.min(1.56,m.camera[1]));zoom=Math.max(.3,Math.min(5,m.camera[2]));}
   if(Number.isFinite(m.dx))angle+=m.dx*.008;
   if(Number.isFinite(m.dy))elevation=Math.max(-1.48,Math.min(1.48,elevation+m.dy*.008));
   if(Number.isFinite(m.wheel))zoom=Math.max(.3,Math.min(5,zoom*Math.exp(m.wheel*.001)));
   if(m.width>0&&m.height>0){renderer.setSize(m.width,m.height,false);camera.aspect=m.width/m.height;}
   render();send({kind:'done',camera:[angle,elevation,zoom],progress,section,showLabels,autoCutaway,visual:frameDiagnostics,...(m.inspect?{graph:graphInspector?graphInspector(m.causal===true):inspectProceduralScene()}: {})});
  }
 }catch(e){send({kind:'error',message:String(e?.message||e).slice(0,240),...(e?.nodeId?{behavior_error:{node_id:e.nodeId,ir_path:e.irPath??null,progress:e.progress??null,state_snapshot:e.stateSnapshot??{}}}:{})});}
}
// A private port carries trusted completion messages. Public worker messages are ignored.
self.onmessage=e=>{
 if(e.data?.kind!=='init'||!e.ports[0])return;
 const port=e.ports[0];self.onmessage=null;send=port.postMessage.bind(port);
 port.onmessage=handle;
 handle({data:e.data});
};
