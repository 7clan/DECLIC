import * as T from 'three';
import {createReference} from './studio3d-reference.mjs';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {fitDistance,placeCallouts} from './studio3d-layout.mjs';
const colors={ink:0x24344c,blue:0x4784d6,purple:0x9063c7,green:0x32a884,orange:0xea904b,muted:0x8b9caf,red:0xd44c5f,cyan:0x21a9c4,gold:0xdab139,pink:0xe37da8,white:0xffffff};
const v=a=>new T.Vector3(...a),rad=a=>a.map(x=>x*Math.PI/180);
function make(o){
 const root=new T.Group(),color=colors[o.color]??o.color,mat=new T.MeshStandardMaterial({color,opacity:o.opacity,transparent:o.opacity<1,depthWrite:o.opacity>=1,side:T.DoubleSide,wireframe:o.wireframe});
 let g,m;
 switch(o.kind){
 case 'box':g=new T.BoxGeometry(...o.size);break;
 case 'sphere':g=new T.SphereGeometry(o.radius,32,24);break;
 case 'ellipsoid':g=new T.SphereGeometry(1,32,24);g.scale(...o.size);break;
 case 'cylinder':g=new T.CylinderGeometry(o.radius_top,o.radius,o.height,32);break;
 case 'cone':g=new T.ConeGeometry(o.radius,o.height,32);break;
 case 'torus':g=new T.TorusGeometry(o.radius,o.tube_radius,16,48);break;
 case 'capsule':g=new T.CapsuleGeometry(o.radius,o.height,8,24);break;
 case 'helix':case 'arc':{
  const n=o.kind==='helix'?Math.min(240,Math.ceil(o.turns*24)):64;
  const p=Array.from({length:n+1},(_,i)=>{const f=i/n,a=o.kind==='helix'?f*o.turns*Math.PI*2:(o.start_angle+(o.end_angle-o.start_angle)*f)*Math.PI/180;return o.kind==='helix'?new T.Vector3(o.radius*Math.cos(a),o.height*(f-.5),o.radius*Math.sin(a)):new T.Vector3(o.radius*Math.cos(a),o.radius*Math.sin(a),0)});
  g=new T.TubeGeometry(new T.CatmullRomCurve3(p),n,o.tube_radius,8,false);break;
 }
 case 'ring':g=new T.RingGeometry(o.inner_radius,o.radius,48);break;
 case 'plane':g=new T.PlaneGeometry(...o.size);break;
 case 'arrow':case 'segment':{
 const a=v(o.from),b=v(o.to),d=b.clone().sub(a),length=d.length(),dir=d.normalize();
 if(o.kind==='arrow')m=new T.ArrowHelper(dir,a,length,color,Math.min(length*.3,o.radius*6),Math.min(length*.25,o.radius*4));
 else{m=new T.Mesh(new T.CylinderGeometry(o.radius,o.radius,length,16),mat);m.position.copy(a.clone().add(b).multiplyScalar(.5));m.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),dir);}
 break;}
 case 'curve':m=new T.Line(new T.BufferGeometry().setFromPoints(o.points.map(v)),new T.LineBasicMaterial({color,opacity:o.opacity,transparent:o.opacity<1}));break;
 case 'tube':g=new T.TubeGeometry(new T.CatmullRomCurve3(o.points.map(v)),Math.min(128,o.points.length*8),o.radius,10,false);break;
 case 'extrude':g=new T.ExtrudeGeometry(new T.Shape(o.profile.map(p=>new T.Vector2(...p))),{depth:o.depth,bevelEnabled:false});g.translate(0,0,-o.depth/2);break;
 case 'lathe':g=new T.LatheGeometry(o.profile.map(p=>new T.Vector2(...p)),40);break;
 case 'mesh':g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(o.vertices.flat(),3));g.setIndex(o.faces.flat());g.computeVertexNormals();break;
 case 'points':m=new T.Points(new T.BufferGeometry().setFromPoints(o.points.map(v)),new T.PointsMaterial({color,size:o.radius*2,opacity:o.opacity,transparent:o.opacity<1}));break;
 case 'label':break;
 }
 if(g)m=new T.Mesh(g,mat);
 if(m)root.add(m);if(m?.material!==mat)mat.dispose();
 root.position.copy(v(o.position));root.rotation.set(...rad(o.rotation));root.scale.copy(v(o.scale));return root;
}
function dispose(root){root.traverse(x=>{x.geometry?.dispose();for(const m of [].concat(x.material||[])){m.map?.dispose();m.dispose();}});}
let current=null,referenceEpoch=0;
function clear(){referenceEpoch++;if(current){current.dispose();current=null}}
async function showReference(host,buffer,track,descriptor,progress){clear();const epoch=referenceEpoch;const built=await createReference(host,buffer,track,descriptor,progress,()=>epoch===referenceEpoch);if(epoch===referenceEpoch&&built)current=built;else built?.dispose();}
function show(host,objects,progress){
 clear();const scene=new T.Scene();scene.background=new T.Color(0xf4f7fb);
 const renderer=new T.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(2,devicePixelRatio||1));
 renderer.domElement.setAttribute('aria-label','Interactive 3D illustration');renderer.domElement.tabIndex=0;renderer.domElement.style.cssText='width:100%;height:100%;touch-action:none;display:block';
 host.style.position='relative';
 const layer=document.createElement('div');layer.style.cssText='position:absolute;inset:0;pointer-events:none;overflow:hidden;';
 const leaders=document.createElementNS('http://www.w3.org/2000/svg','svg');leaders.setAttribute('class','studio3d-leaders');leaders.setAttribute('aria-hidden','true');leaders.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none;';layer.append(leaders);
 const toggle=document.createElement('button');toggle.type='button';toggle.textContent='Hide labels';toggle.setAttribute('aria-pressed','true');toggle.style.cssText='position:absolute;top:8px;left:8px;z-index:2;padding:6px 10px;font:600 12px system-ui;';toggle.addEventListener('click',()=>{layer.hidden=!layer.hidden;toggle.setAttribute('aria-pressed',String(!layer.hidden));toggle.textContent=layer.hidden?'Show labels':'Hide labels';});host.replaceChildren(renderer.domElement,layer,toggle);
 const camera=new T.PerspectiveCamera(43,1,.01,10000),controls=new OrbitControls(camera,renderer.domElement);
 scene.add(new T.HemisphereLight(0xffffff,0x73819a,2));const light=new T.DirectionalLight(0xffffff,2);light.position.set(8,15,10);scene.add(light);
 const root=new T.Group();scene.add(root);const items=objects.map(o=>{
  const node=make(o);root.add(node);let label=null,anchor=null;
  const name=o.kind==='label'?o.text:o.label;
  if(name){
   label=document.createElement('span');label.textContent=name;label.style.cssText='position:absolute;white-space:nowrap;font:600 13px/1.2 system-ui,sans-serif;color:#203044;background:transparent;border:0;padding:2px 4px;text-shadow:1px 1px 2px #fff,-1px -1px 2px #fff,1px -1px 2px #fff,-1px 1px 2px #fff;visibility:hidden;';layer.append(label);
   anchor=new T.Object3D();if(o.kind!=='label')anchor.position.copy(v(o.label_offset||[0,0,0]));node.add(anchor);
  }
  return {o,node,label,anchor};
 });
 function render(){
  renderer.render(scene,camera);const w=host.clientWidth,h=host.clientHeight,labels=[];
  leaders.replaceChildren();
  for(const item of items){
   if(!item.label)continue;
   item.label.style.visibility='hidden';
   if(!item.node.visible)continue;
   const p=item.anchor.getWorldPosition(new T.Vector3()).project(camera);
   if(p.z< -1||p.z>1)continue;
   const x=(p.x+1)*w/2,y=(1-p.y)*h/2;
   labels.push({item,x,y,w:item.label.offsetWidth,h:item.label.offsetHeight,anchorX:x,anchorY:y});
  }
  const placed=placeCallouts(labels,w,h);
  for(const p of placed){
   const label=p.item.label;label.style.left=p.x+'px';label.style.top=p.y+'px';label.style.visibility='visible';
   const line=document.createElementNS('http://www.w3.org/2000/svg','line');
   for(const [k,value] of Object.entries({x1:p.anchorX,y1:p.anchorY,x2:Math.max(p.x,Math.min(p.x+p.w,p.anchorX)),y2:Math.max(p.y,Math.min(p.y+p.h,p.anchorY)),stroke:'#65758c','stroke-width':1.3}))line.setAttribute(k,String(value));
   leaders.append(line);
  }
  host.dataset.labelCount=String(labels.length);host.dataset.visibleLabels=String(placed.length);
 }
 function pose(p,all=false){for(const {o,node} of items){node.visible=all||p>=o.at;const a=o.animation||{},f=Math.max(0,Math.min(1,(p-o.at)/Math.max(.001,(a.end??1)-o.at)));node.position.copy(v(o.position)).lerp(v(a.to_position||o.position),f);node.scale.copy(v(o.scale)).lerp(v(a.to_scale||o.scale),f);const r=rad(o.rotation),target=rad(a.to_rotation||o.rotation);node.rotation.set(...r.map((x,i)=>x+(target[i]-x)*f));}}
 function update(p){pose(p);host.dataset.progress=String(p);host.dataset.visibleObjects=String(items.filter(i=>i.node.visible).length);render();}
 function fit(){
  const b=new T.Box3();for(let i=0;i<=32;i++){pose(i/32,true);b.union(new T.Box3().setFromObject(root));}
  if(b.isEmpty()){b.expandByPoint(new T.Vector3(-1,-1,-1));b.expandByPoint(new T.Vector3(1,1,1));}
  const center=b.getCenter(new T.Vector3()),dir=new T.Vector3(1,.55,1.4).normalize(),right=new T.Vector3(0,1,0).cross(dir).normalize(),up=dir.clone().cross(right).normalize(),corners=[];
  for(const x of [b.min.x,b.max.x])for(const y of [b.min.y,b.max.y])for(const z of [b.min.z,b.max.z]){const q=new T.Vector3(x,y,z).sub(center);corners.push([q.dot(right),q.dot(up),q.dot(dir)]);}
  const distance=fitDistance(corners,Math.tan(camera.fov*Math.PI/360),camera.aspect);
  controls.target.copy(center);camera.position.copy(center).addScaledVector(dir,distance);camera.near=Math.max(.001,distance/1000);camera.far=Math.max(distance*100,10);camera.updateProjectionMatrix();controls.update();
 }
 function resize(){const w=Math.max(1,host.clientWidth),h=Math.max(1,host.clientHeight);renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();render();}
 function view(action){
  if(action==='fit'){const p=Number(host.dataset.progress)||0;fit();update(p);return;}
  const offset=camera.position.clone().sub(controls.target);
  if(action==='in'||action==='out')offset.multiplyScalar(action==='in'?.8:1.25);
  else if(action==='left'||action==='right')offset.applyAxisAngle(camera.up.clone().normalize(),action==='left'?Math.PI/12:-Math.PI/12);
  else return;
  camera.position.copy(controls.target).add(offset);controls.update();render();
 }
 const observer=new ResizeObserver(resize);observer.observe(host);controls.addEventListener('change',()=>{host.dataset.camera=camera.position.toArray().map(x=>x.toFixed(4)).join(',');render()});resize();fit();update(progress);host.dataset.ready='true';host.dataset.objectCount=String(items.length);
 current={update,view,dispose(){observer.disconnect();controls.dispose();dispose(root);renderer.dispose();renderer.domElement.remove();layer.remove();toggle.remove();delete host.dataset.ready;delete host.dataset.labelCount;delete host.dataset.visibleLabels;}};
}
window.Declic3D={show,showReference,clear,progress:p=>current?.update(p),referenceSnapshot:()=>current?.snapshot?.()||null,referenceLabels:ids=>current?.setLabels?.(ids),referenceAnnotations:(labels,reset,distinguish)=>current?.setAnnotations?.(labels,reset,distinguish),referenceWorkspace:(action,ids,options)=>current?.workspace?.(action,ids,options),view:action=>current?.view?.(action)};
