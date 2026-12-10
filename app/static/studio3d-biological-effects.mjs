import * as T from 'three';
// Qualitative fields, not tissue mechanics or transport. No generated code.
export function biologicalEffects(nodes,basis,track){
 const phases=track.phases,first=phases[0],deforms=new Map(),markers=[];
 const vec=(v)=>new T.Vector3(...v);
 let maxDelta=0,active=[];
 const waveIds=new Set(phases.flatMap(p=>(p.wave_fields||[]).flatMap(f=>f.components)));
 let vertices=0;
 for(const id of waveIds){
  const mesh=nodes.get(id);if(!mesh)throw Error('Unknown wave component');
  const original=mesh.geometry,geometry=original.clone(),position=geometry.attributes.position;
  vertices+=position.count;if(vertices>180000)throw Error('Wave vertex budget exceeded');
  const base=new T.Matrix4().set(...first.world_transforms[id].flat());
  const inverse=base.clone().invert();
  const rest=new Float32Array(position.array);
  // Store actual original source-space vertex positions once.
  const world=new Float64Array(rest.length),v=new T.Vector3();
  for(let i=0;i<position.count;i++){v.fromArray(rest,i*3).applyMatrix4(base).toArray(world,i*3);}
  mesh.geometry=geometry;deforms.set(id,{mesh,original,geometry,position,rest,world,inverse});
 }
 const count=Math.max(0,...phases.map(p=>(p.signals||[]).length));
 for(let i=0;i<count;i++){
  const m=new T.Mesh(new T.SphereGeometry(.015,12,8),new T.MeshBasicMaterial({color:0x007acc,depthTest:false,depthWrite:false,transparent:true,opacity:.85}));
  m.visible=false;m.renderOrder=20;basis.add(m);markers.push(m);
 }
 function pose(k){
  const phase=phases[k],fields=new Map();maxDelta=0;
  for(const f of phase.wave_fields||[])for(const id of f.components)fields.set(id,f);
  const v=new T.Vector3();
  for(const [id,d] of deforms){
   const f=fields.get(id),arr=d.position.array;
   if(!f||f.strength===0)arr.set(d.rest);
   else{
    const [ox,oy,oz]=f.origin,[ax,ay,az]=f.axis;
    for(let i=0;i<arr.length;i+=3){
     const x=d.world[i]-ox,y=d.world[i+1]-oy,z=d.world[i+2]-oz;
     const axial=x*ax+y*ay+z*az;
     const weight=f.strength*Math.exp(-.5*((axial-f.center)/f.width)**2);
     v.set(d.world[i]+weight*(x-axial*ax),d.world[i+1]+weight*(y-axial*ay),d.world[i+2]+weight*(z-axial*az)).applyMatrix4(d.inverse);
     v.toArray(arr,i);
     maxDelta=Math.max(maxDelta,Math.hypot(arr[i]-d.rest[i],arr[i+1]-d.rest[i+1],arr[i+2]-d.rest[i+2]));
    }
   }
   d.position.needsUpdate=true;d.geometry.computeVertexNormals();d.geometry.computeBoundingBox();d.geometry.computeBoundingSphere();
  }
  active=(phase.signals||[]).filter(s=>s.active);
  syncVisibility();
 }
 function syncVisibility(){
  markers.forEach((m,i)=>{
   const s=active[i],node=s&&nodes.get(s.component);
   m.visible=!!node&&node.visible;
   if(m.visible)m.position.setFromMatrixPosition(node.matrix);
  });
 }
 function snapshot(){
  return {maxVertexDisplacement:maxDelta,activeSignals:active.map(s=>({component:s.component,label:s.label})),visibleSignals:markers.filter(m=>m.visible).length,vertexCount:vertices};
 }
 function dispose(){
  for(const d of deforms.values()){d.mesh.geometry=d.original;d.geometry.dispose();}
  markers.forEach(m=>{basis.remove(m);m.geometry.dispose();m.material.dispose();});
 }
 return {pose,syncVisibility,snapshot,dispose};
}
