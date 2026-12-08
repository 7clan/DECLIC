import * as T from 'three';
export function sourceVisual(payload,basis){
 const root=new T.Group();root.name='source-visual';basis.add(root);
 const gs=new Map(),ms=new Map(),ts=new Map(),objects=new Map(),unsupported=new Set(),faded=new Map(),sections=new Map();
 let presentation={mode:'restore',ids:new Set(),plane:null,isolate:false};
 const decode=(s,Type)=>{const raw=atob(s),a=new Uint8Array(raw.length);for(let i=0;i<raw.length;i++)a[i]=raw.charCodeAt(i);return new Type(a.buffer);};
 function texture(id,repeat){
  if(id<0)return null;const key=id+':'+repeat.join(',');if(ts.has(key))return ts.get(key);
  const s=payload.textures[String(id)];
  if(!s||s.type!==0||![3,4].includes(s.channels)){unsupported.add('non-2d texture '+id);return null;}
  const bytes=decode(s.pixels,Uint8Array),rgba=new Uint8Array(s.width*s.height*4);
  for(let i=0;i<s.width*s.height;i++){rgba[i*4]=bytes[i*s.channels];rgba[i*4+1]=bytes[i*s.channels+1];rgba[i*4+2]=bytes[i*s.channels+2];rgba[i*4+3]=s.channels===4?bytes[i*4+3]:255;}
  const t=new T.DataTexture(rgba,s.width,s.height,T.RGBAFormat);t.colorSpace=T.SRGBColorSpace;t.wrapS=t.wrapT=T.RepeatWrapping;t.repeat.set(...repeat);t.magFilter=T.LinearFilter;t.minFilter=T.LinearMipmapLinearFilter;t.generateMipmaps=true;t.needsUpdate=true;ts.set(key,t);return t;
 }
 function material(id,hasUV){
  const key=id+':'+hasUV;if(ms.has(key))return ms.get(key);
  const m=payload.materials[id],c=new T.Color().setRGB(...m.rgba.slice(0,3),T.SRGBColorSpace);
  const map=hasUV?texture(m.texture,m.repeat):null;
  if(m.texture>=0&&!hasUV)unsupported.add('missing mesh UV '+m.texture);
  const mat=new T.MeshPhongMaterial({color:c,map,opacity:m.rgba[3],transparent:m.rgba[3]<.999,depthWrite:m.rgba[3]>=.999,side:T.DoubleSide,specular:new T.Color(m.specular,m.specular,m.specular),shininess:Math.max(1,128*m.shininess),emissive:c.clone().multiplyScalar(m.emission)});
  if(m.reflectance>0)unsupported.add('source reflection approximated');
  ms.set(key,mat);return mat;
 }
 function geometry(k,id){
  const key=k==='mesh'?'mesh:'+id:k;if(gs.has(key))return gs.get(key);let g;
  if(k==='mesh'){
   const m=payload.meshes[String(id)];g=new T.BufferGeometry();
   g.setAttribute('position',new T.BufferAttribute(decode(m.position,Float32Array),3));g.setIndex(new T.BufferAttribute(decode(m.index,Uint32Array),1));
   if(m.normal)g.setAttribute('normal',new T.BufferAttribute(decode(m.normal,Float32Array),3));else g.computeVertexNormals();
   if(m.uv)g.setAttribute('uv',new T.BufferAttribute(decode(m.uv,Float32Array),2));
  }else if(k==='box')g=new T.BoxGeometry(2,2,2);
  else if(k==='sphere'||k==='ellipsoid')g=new T.SphereGeometry(1,24,16);
  else if(k==='cylinder'){g=new T.CylinderGeometry(1,1,2,24);g.rotateX(Math.PI/2);}
  else if(k==='plane')g=new T.PlaneGeometry(2,2);
  else throw Error('Unsupported source primitive '+k);
  gs.set(key,g);return g;
 }
 function build(row){
  const [id,k,meshId,mid]=row,group=new T.Group();group.name=id;root.add(group);
  const parts=(k==='capsule'?['cylinder','sphere','sphere']:[k]).map(kind=>{const g=geometry(kind,meshId);return new T.Mesh(g,material(mid,!!g.attributes.uv));});
  for(const p of parts){p.castShadow=k!=='plane';p.receiveShadow=true;group.add(p);}
  const o={group,parts,k,meshId,mid};objects.set(id,o);return o;
 }
 const lightsRoot=new T.Group();basis.add(lightsRoot);const lights=[];
 function setLights(frame){
  while(lights.length<frame.lights.length){const a=new T.DirectionalLight(0xffffff,1),b=new T.AmbientLight(0xffffff,1);lightsRoot.add(a,a.target,b);lights.push([a,b]);}
  for(let i=0;i<lights.length;i++){const [a,b]=lights[i],l=frame.lights[i];a.visible=b.visible=!!l;if(!l)continue;
   a.position.fromArray(l.pos);a.target.position.copy(a.position).add(new T.Vector3(...l.dir));a.color.setRGB(...l.diffuse);b.color.setRGB(...l.ambient);
   a.castShadow=!!l.castshadow&&i===frame.lights.findIndex(x=>x.castshadow);
  }
 }
 function applyPresentation(){
  for(const [id,o] of objects){
   // MuJoCo mjOBJ_GEOM = 5; exported source visual IDs retain objtype/objid.
   const match=/^5-(\d+)-/.exec(id),selected=match&&presentation.ids.has(Number(match[1]));
   o.group.visible=o.sourceVisible&&((presentation.mode!=='isolate'&&!presentation.isolate)||!!selected);
   for(const part of o.parts){
    const base=material(o.mid,!!part.geometry.attributes.uv);
    if(presentation.mode==='transparent'&&selected){
     if(!faded.has(base)){const m=base.clone();m.transparent=true;m.opacity=Math.min(base.opacity,.22);m.depthWrite=false;faded.set(base,m);}
     part.material=faded.get(base);
    }else if(presentation.mode==='section'&&selected&&presentation.plane){
     if(!sections.has(base)){const m=base.clone();m.clippingPlanes=[presentation.plane];m.clipShadows=true;sections.set(base,m);}
     const m=sections.get(base);m.clippingPlanes=[presentation.plane];part.material=m;
    }else part.material=base;
   }
  }
 }
 function setPresentation(mode,indices,plane=null,isolate=false){presentation={mode,ids:new Set(indices),plane,isolate};applyPresentation();}
 function pose(k){
  const frame=payload.frames[k];for(const o of objects.values()){o.group.visible=false;o.sourceVisible=false;}
  for(const row of frame.objects){const [id,kind,meshId,mid,pos,rot,size]=row;
   let o=objects.get(id);if(!o)o=build(row);
   if(o.k!==kind||o.meshId!==meshId)throw Error('Source visual identity changed');
   if(o.mid!==mid){for(const p of o.parts)p.material=material(mid,!!p.geometry.attributes.uv);o.mid=mid;}
   o.group.visible=true;o.sourceVisible=true;o.group.position.fromArray(pos);o.group.quaternion.setFromRotationMatrix(new T.Matrix4().set(...rot[0],0,...rot[1],0,...rot[2],0,0,0,0,1));
   const [x,y,z]=size;
   if(kind==='capsule'){o.parts[0].scale.set(x,x,z);o.parts[0].visible=z>0;for(let i=1;i<3;i++){o.parts[i].scale.setScalar(x);o.parts[i].position.z=(i===1?-1:1)*z;}}
   else if(kind==='mesh')o.parts[0].scale.setScalar(1);
   else if(kind==='sphere')o.parts[0].scale.setScalar(x);
   else if(kind==='cylinder')o.parts[0].scale.set(x,x,z);
   else if(kind==='plane')o.parts[0].scale.set(x,y,1);
   else o.parts[0].scale.set(x,y,z);
  }
  setLights(frame);applyPresentation();
 }
 function applyCamera(k,camera,controls,basisMatrix){
  const c=payload.frames[k].camera;camera.position.fromArray(c.pos).applyMatrix4(basisMatrix);camera.up.fromArray(c.up).transformDirection(basisMatrix);
  controls.target.fromArray(c.lookat).applyMatrix4(basisMatrix);camera.fov=2*Math.atan((c.top-c.bottom)/(2*c.near))*180/Math.PI;camera.near=c.near;camera.far=c.far;camera.updateProjectionMatrix();controls.update();
 }
 function configureShadows(radius){for(const [a] of lights){const s=a.shadow.camera;s.left=s.bottom=-radius*2;s.right=s.top=radius*2;s.near=Math.max(radius/1000,1e-7);s.far=Math.max(radius*100,10);s.updateProjectionMatrix();a.shadow.mapSize.set(512,512);a.shadow.bias=-.0002;}}
 return {pose,applyCamera,configureShadows,setPresentation,root,summary(){return {visibleSourceObjects:[...objects.values()].filter(o=>o.group.visible).length,materials:ms.size,textures:ts.size,sectionedSourceObjects:[...objects.values()].filter(o=>o.group.visible&&o.parts.some(p=>p.material.clippingPlanes?.length)).length,translucentSourceObjects:[...objects.values()].filter(o=>o.group.visible&&o.parts.some(p=>[...faded.values()].includes(p.material))).length,limitations:[...unsupported]};},dispose(){for(const g of gs.values())g.dispose();for(const m of ms.values())m.dispose();for(const m of faded.values())m.dispose();for(const m of sections.values())m.dispose();for(const t of ts.values())t.dispose();for(const [a] of lights)a.shadow.dispose();root.removeFromParent();lightsRoot.removeFromParent();}};
}
