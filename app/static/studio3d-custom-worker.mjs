import * as THREE from 'three';
import {buildScene} from './studio3d-code-runtime.mjs';
import {spatialTools} from './studio3d-spatial.mjs';
import {assembleGraph} from './studio3d-graph.mjs';
// Runs only inside an opaque-origin frame's disposable worker.
let send=()=>{},section=false;
const sectionPlane=new THREE.Plane(),exposures=[];
let graphInspector=null;
let renderer,scene,camera,update=()=>{},center=new THREE.Vector3(),radius=4,angle=.72,elevation=.42,zoom=1,progress=0;
function render(){
 const aspect=camera.aspect,half=Math.atan(Math.tan(camera.fov*Math.PI/360)*Math.min(1,aspect));
 const dist=radius*1.12/Math.sin(half)*zoom;
 camera.position.copy(center).add(new THREE.Vector3(Math.sin(angle)*Math.cos(elevation),Math.sin(elevation),Math.cos(angle)*Math.cos(elevation)).multiplyScalar(dist));
 camera.lookAt(center);camera.near=Math.max(.001,dist/1000);camera.far=Math.max(100,dist*100);camera.updateProjectionMatrix();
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
}
function label(text,object,offset=[0,0,0]){
 const c=new OffscreenCanvas(512,64),ctx=c.getContext('2d');ctx.font='bold 27px sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';ctx.direction=/[\u0600-\u06ff]/.test(String(text))?'rtl':'ltr';
 const t=String(text).slice(0,100),w=Math.min(512,ctx.measureText(t).width+24);
 ctx.fillStyle='#fff';ctx.fillRect((512-w)/2,2,w,60);ctx.fillStyle='#24344c';ctx.fillText(t,256,32,w-12);
 const texture=new THREE.CanvasTexture(c);texture.colorSpace=THREE.SRGBColorSpace;
 const sprite=new THREE.Sprite(new THREE.SpriteMaterial({map:texture,depthTest:false,depthWrite:false}));
 sprite.scale.set(2,.25,1);sprite.position.set(...offset);(object||scene).add(sprite);return sprite;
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
   renderer=new THREE.WebGLRenderer({canvas:m.canvas,antialias:true});renderer.setSize(m.width,m.height,false);renderer.localClippingEnabled=true;
   scene=new THREE.Scene();scene.background=new THREE.Color(0xf4f7fb);
   scene.add(new THREE.HemisphereLight(0xffffff,0x65748c,2.2));const key=new THREE.DirectionalLight(0xffffff,2.8);key.position.set(8,12,9);scene.add(key);
   camera=new THREE.PerspectiveCamera(42,m.width/m.height,.01,10000);
   let specified=false;
   const helperObjects=new Set();
   const api=Object.freeze({assembleGraph:data=>{const built=assembleGraph(THREE,scene,api,data);graphInspector=built.inspect;return built.update;},...spatialTools(THREE,{onCreate:o=>helperObjects.add(o),onExpose:e=>exposures.push(e)}),label,bounds:(xyz,r)=>{if(Array.isArray(xyz)&&xyz.length===3&&xyz.every(Number.isFinite)&&Number.isFinite(r)&&r>0){center.set(...xyz);radius=Math.max(.01,Math.min(1e5,r));specified=true;}}});
   const result=buildScene(m.code,THREE,scene,api);if(typeof result==='function')update=result;
   update(0);
   // Only attach previously unparented helper-created roots. Explicit parent
   // groups remain untouched; attach:false opts out for intentional detachment.
   for(const object of helperObjects)if(!object.parent)scene.add(object);
   helperObjects.clear();
   if(!specified){const box=new THREE.Box3().setFromObject(scene);if(!box.isEmpty()){const sphere=box.getBoundingSphere(new THREE.Sphere());center.copy(sphere.center);radius=Math.max(.01,sphere.radius);}}
   progress=m.progress;update(progress);render();
   send({kind:'done',camera:[angle,elevation,zoom],progress,section});
  }else if(m.kind==='frame'&&renderer){
   if(typeof m.section==='boolean')section=m.section;
   if(Number.isFinite(m.progress)){progress=Math.max(0,Math.min(1,m.progress));update(progress);}
   if(Array.isArray(m.camera)&&m.camera.length===3&&m.camera.every(Number.isFinite)){angle=m.camera[0];elevation=Math.max(-1.56,Math.min(1.56,m.camera[1]));zoom=Math.max(.3,Math.min(5,m.camera[2]));}
   if(Number.isFinite(m.dx))angle+=m.dx*.008;
   if(Number.isFinite(m.dy))elevation=Math.max(-1.48,Math.min(1.48,elevation+m.dy*.008));
   if(Number.isFinite(m.wheel))zoom=Math.max(.3,Math.min(5,zoom*Math.exp(m.wheel*.001)));
   if(m.width>0&&m.height>0){renderer.setSize(m.width,m.height,false);camera.aspect=m.width/m.height;}
   render();send({kind:'done',camera:[angle,elevation,zoom],progress,section,...(m.inspect&&graphInspector?{graph:graphInspector(m.causal===true)}: {})});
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
