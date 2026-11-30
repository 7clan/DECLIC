import * as T from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
const colors={ink:0x24344c,blue:0x4784d6,purple:0x9063c7,green:0x32a884,orange:0xea904b,muted:0x8b9caf,red:0xd44c5f,cyan:0x21a9c4,gold:0xdab139,pink:0xe37da8,white:0xffffff};
const v=a=>new T.Vector3(...a),rad=a=>a.map(x=>x*Math.PI/180);
function textSprite(text){
 const c=document.createElement('canvas');c.width=1024;c.height=128;const ctx=c.getContext('2d');
 ctx.font='bold 45px sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';
 const w=Math.min(1024,ctx.measureText(text).width+36);
 ctx.fillStyle='rgba(255,255,255,.94)';ctx.fillRect((1024-w)/2,16,w,96);ctx.fillStyle='#203044';ctx.fillText(text,512,64,w-20);
 const map=new T.CanvasTexture(c);map.colorSpace=T.SRGBColorSpace;const s=new T.Sprite(new T.SpriteMaterial({map,depthWrite:false}));s.scale.set(3.2,.4,1);return s;
}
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
 case 'label':m=textSprite(o.text);break;
 }
 if(g)m=new T.Mesh(g,mat);
 if(m)root.add(m);if(m?.material!==mat)mat.dispose();
 if(o.label){const s=textSprite(o.label);s.position.copy(v(o.label_offset));root.add(s);}
 root.position.copy(v(o.position));root.rotation.set(...rad(o.rotation));root.scale.copy(v(o.scale));return root;
}
function dispose(root){root.traverse(x=>{x.geometry?.dispose();for(const m of [].concat(x.material||[])){m.map?.dispose();m.dispose();}});}
let current=null;
function clear(){if(current){current.dispose();current=null}}
function show(host,objects,progress){
 clear();const scene=new T.Scene();scene.background=new T.Color(0xf4f7fb);
 const renderer=new T.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(2,devicePixelRatio||1));
 renderer.domElement.setAttribute('aria-label','Interactive 3D illustration');renderer.domElement.tabIndex=0;renderer.domElement.style.cssText='width:100%;height:100%;touch-action:none;display:block';
 host.replaceChildren(renderer.domElement);
 const camera=new T.PerspectiveCamera(43,1,.01,10000),controls=new OrbitControls(camera,renderer.domElement);
 scene.add(new T.HemisphereLight(0xffffff,0x73819a,2));const light=new T.DirectionalLight(0xffffff,2);light.position.set(8,15,10);scene.add(light);
 const root=new T.Group();scene.add(root);const items=objects.map(o=>{const node=make(o);root.add(node);return {o,node};});
 function pose(p,all=false){for(const {o,node} of items){node.visible=all||p>=o.at;const a=o.animation||{},f=Math.max(0,Math.min(1,(p-o.at)/Math.max(.001,(a.end??1)-o.at)));node.position.copy(v(o.position)).lerp(v(a.to_position||o.position),f);node.scale.copy(v(o.scale)).lerp(v(a.to_scale||o.scale),f);const r=rad(o.rotation),target=rad(a.to_rotation||o.rotation);node.rotation.set(...r.map((x,i)=>x+(target[i]-x)*f));}}
 function update(p){pose(p);host.dataset.progress=String(p);host.dataset.visibleObjects=String(items.filter(i=>i.node.visible).length);renderer.render(scene,camera);}
 function fit(){const b=new T.Box3();for(let i=0;i<=24;i++){pose(i/24,true);b.union(new T.Box3().setFromObject(root));}const center=b.getCenter(new T.Vector3()),size=b.getSize(new T.Vector3()),half=Math.atan(Math.tan(camera.fov*Math.PI/360)*Math.min(1,camera.aspect));const distance=Math.max(3,size.length()*.6/Math.sin(half));controls.target.copy(center);camera.position.copy(center).add(new T.Vector3(1,.7,1).normalize().multiplyScalar(distance));camera.near=Math.max(.001,distance/1000);camera.far=distance*100;camera.updateProjectionMatrix();controls.update();}
 function resize(){const w=Math.max(1,host.clientWidth),h=Math.max(1,host.clientHeight);renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();renderer.render(scene,camera);}
 const observer=new ResizeObserver(resize);observer.observe(host);controls.addEventListener('change',()=>{host.dataset.camera=camera.position.toArray().map(x=>x.toFixed(4)).join(',');renderer.render(scene,camera)});resize();fit();update(progress);host.dataset.ready='true';host.dataset.objectCount=String(items.length);
 current={update,dispose(){observer.disconnect();controls.dispose();dispose(root);renderer.dispose();renderer.domElement.remove();delete host.dataset.ready;}};
}
window.Declic3D={show,clear,progress:p=>current?.update(p)};
