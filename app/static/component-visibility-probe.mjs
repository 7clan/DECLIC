// Geometry-only component visibility probe. Advisory: clipping planes,
// transparency blending and shader effects are not simulated by this ray test.
export function componentVisibility(T,scene,camera,targets,{sampleLimit=24}={}){
 if(!Number.isInteger(sampleLimit)||sampleLimit<1||sampleLimit>64)throw RangeError('sample limit');
 scene.updateMatrixWorld(true);camera.updateMatrixWorld(true);
 const meshes=[];const shown=o=>{for(let q=o;q;q=q.parent)if(!q.visible)return false;return true;};
 scene.traverse(o=>{if(o.isMesh&&shown(o)&&o.geometry?.attributes?.position)meshes.push(o)});
 const opaque=meshes.filter(o=>[].concat(o.material||[]).some(m=>m?.visible!==false&&(!m?.transparent||m.opacity>=.99)));
 const eye=camera.getWorldPosition(new T.Vector3()),ray=new T.Raycaster();
 const rows=[];
 for(const [id,group] of Object.entries(targets)){
  const own=new Set();group.traverse(o=>{if(o.isMesh&&shown(o))own.add(o)});
  const chosen=[...own].filter(o=>o.geometry?.attributes?.position?.count);
  let tested=0,visible=0,outside=0;const occluders={};
  for(const o of chosen){
   const pos=o.geometry.attributes.position,index=o.geometry.index;
   const count=Math.floor((index?.count??pos.count)/3);
   const limit=Math.min(count,Math.max(1,Math.floor(sampleLimit/Math.max(1,chosen.length))));
   for(let i=0;i<limit;i++){
    if(tested>=sampleLimit)break;
    const tri=Math.min(count-1,Math.floor((i+.5)*count/limit));
    const p=new T.Vector3();
    for(let j=0;j<3;j++)p.add(new T.Vector3().fromBufferAttribute(pos,index?index.getX(tri*3+j):tri*3+j));
    p.divideScalar(3).applyMatrix4(o.matrixWorld);tested++;
    const projected=p.clone().project(camera);
    if(Math.abs(projected.x)>1||Math.abs(projected.y)>1||Math.abs(projected.z)>1){outside++;continue}
    const direction=p.clone().sub(eye),distance=direction.length();
    if(distance<1e-9)continue;
    ray.set(eye,direction.normalize());ray.near=0;ray.far=distance+Math.max(1e-6,distance*1e-6);
    const hit=ray.intersectObjects([...new Set([...opaque,...own])],false)[0];
    if(hit&&own.has(hit.object))visible++;
    else if(hit){const key=hit.object.parent?.name||hit.object.name||hit.object.uuid;occluders[key]=(occluders[key]||0)+1}
   }
  }
  rows.push({id,tested,visible,outside,occluders,visible_fraction:tested?visible/tested:null});
 }
 return {components:rows,advisory:true,note:'Sampled opaque mesh ray intersections; not exact rendered-pixel visibility. Clipping and alpha are not simulated.'};
}
export function selectCoverageView(views){
 if(!views.length)return null;
 const score=v=>{const r=v.coverage.components.filter(c=>c.tested>0);return r.length?Math.min(...r.map(c=>c.visible_fraction)): -1;};
 return [...views].sort((a,b)=>score(b)-score(a)||a.id.localeCompare(b.id))[0];
}
