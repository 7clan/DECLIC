// Optional data-only reference geometry. No network, file paths or executable payloads.
// Keep trusted originals separate from mutable geometry returned to the author.
export function referenceLibrary(THREE, rows=[]){
 if(!Array.isArray(rows)||rows.length>16)throw Error('Invalid reference list');
 const sources=new Map(),issued=new WeakMap(),fills=new WeakMap();let budget=0,fillBudget=0;
 for(const row of rows){
  if(!row||typeof row.id!=='string'||!row.id||row.id.length>80||sources.has(row.id))throw Error('Invalid reference ID');
  const p=row.positions,f=row.indices;
  if(!Array.isArray(p)||p.length<9||p.length%3||!p.every(x=>typeof x==='number'&&Number.isFinite(x)&&Math.abs(x)<=1e5))throw Error('Invalid reference positions');
  if(!Array.isArray(f)||f.length<3||f.length%3||!f.every(x=>Number.isInteger(x)&&x>=0&&x<p.length/3))throw Error('Invalid reference indices');
  budget+=p.length+f.length;if(budget>600000)throw Error('Reference geometry budget exceeded');
  let levels=null;
  if(row.fillLevels!==undefined){
   if(!Array.isArray(row.fillLevels)||row.fillLevels.length<2||row.fillLevels.length>33)throw Error('Invalid volume levels');
   let prior=-1;
   levels=row.fillLevels.map(level=>{
    const q=level.fraction,a=level.positions,b=level.indices;
    if(!Number.isFinite(q)||q<0||q>1||q<=prior)throw Error('Invalid volume fraction');
    prior=q;
    if(!Array.isArray(a)||a.length%3||!a.every(x=>Number.isFinite(x)&&Math.abs(x)<=1e5)||!Array.isArray(b)||b.length%3||!b.every(x=>Number.isInteger(x)&&x>=0&&x<a.length/3)||((q===0)!==(a.length===0))||(q>0&&(a.length<9||b.length<3)))throw Error('Invalid volume geometry');
    fillBudget+=a.length+b.length;if(fillBudget>1600000)throw Error('Volume geometry budget exceeded');
    return {fraction:q,positions:new Float32Array(a),indices:new Uint32Array(b)};
   });
   if(levels[0].fraction!==0||levels.at(-1).fraction!==1)throw Error('Incomplete volume levels');
  }
  sources.set(row.id,{positions:new Float32Array(p),indices:new Uint32Array(f),levels});
 }
 let issuedCount=0;
 function geometry(id){
  const source=sources.get(id);if(!source)throw Error('Unknown exact source ID');
  if(++issuedCount>64)throw Error('Reference clone limit exceeded');
  const g=new THREE.BufferGeometry();
  g.setAttribute('position',new THREE.BufferAttribute(source.positions.slice(),3));
  g.setIndex(new THREE.BufferAttribute(source.indices.slice(),1));
  g.computeVertexNormals();g.computeBoundingBox();g.computeBoundingSphere();
  issued.set(g,{id,source});return g;
 }
 function inspect(g){
  const r=issued.get(g);if(!r)return null;
  const p=g.attributes.position?.array,f=g.index?.array;
  if(!p||p.length!==r.source.positions.length||!f||f.length!==r.source.indices.length)return {id:r.id,topology_preserved:false,max_vertex_displacement:null};
  let max=0,unchanged=true;
  for(let i=0;i<f.length;i++)if(f[i]!==r.source.indices[i]){unchanged=false;break;}
  for(let i=0;i<p.length;i+=3){
   const d=Math.hypot(p[i]-r.source.positions[i],p[i+1]-r.source.positions[i+1],p[i+2]-r.source.positions[i+2]);
   if(!Number.isFinite(d))return {id:r.id,topology_preserved:unchanged,max_vertex_displacement:null};
   max=Math.max(max,d);
  }
  return {id:r.id,topology_preserved:unchanged,max_vertex_displacement:max};
 }
 let fillCount=0;
 // A volume is precomputed from an inset exterior envelope. It is not
 // anatomical lumen segmentation, fluid transport or a pressure solver.
 function fill(id,material){
  const source=sources.get(id);
  if(!source?.levels)throw Error('No eligible reference volume for exact ID');
  if(!material?.isMaterial)throw Error('Reference volume requires a material');
  if(++fillCount>16)throw Error('Reference volume instance limit exceeded');
  const mesh=new THREE.Mesh(new THREE.BufferGeometry(),material);
  mesh.visible=false;let active=null,mapped=false;
  const info={id,fraction:0,mapped:false};fills.set(mesh,info);
  function setFraction(q,map){
   if(!Number.isFinite(q)||q<0||q>1||(map!==undefined&&typeof map!=='function'))throw Error('Invalid volume fraction or mapping');
   const level=source.levels.reduce((a,b)=>Math.abs(b.fraction-q)<Math.abs(a.fraction-q)?b:a);
   const changed=active!==level;
   if(changed){
    mesh.geometry.dispose();mesh.geometry=new THREE.BufferGeometry();
    mesh.geometry.setAttribute('position',new THREE.BufferAttribute(level.positions.slice(),3));
    mesh.geometry.setIndex(new THREE.BufferAttribute(level.indices.slice(),1));active=level;
   }
   mesh.visible=level.fraction>0;
   if(mesh.visible&&(changed||map||mapped)){
    const p=mesh.geometry.attributes.position;
    for(let i=0;i<p.count;i++){
     const x=level.positions[3*i],y=level.positions[3*i+1],z=level.positions[3*i+2];
     const xyz=map?map(x,y,z):[x,y,z];
     if(!Array.isArray(xyz)||xyz.length!==3||!xyz.every(v=>Number.isFinite(v)&&Math.abs(v)<=1e5))throw Error('Invalid volume deformation');
     p.setXYZ(i,...xyz);
    }
    p.needsUpdate=true;mesh.geometry.computeVertexNormals();mesh.geometry.computeBoundingBox();mesh.geometry.computeBoundingSphere();
   }
   mapped=!!map;info.fraction=level.fraction;info.mapped=mapped;
   return info.fraction;
  }
  return Object.freeze({mesh,setFraction});
 }
 const inspectFill=mesh=>{const v=fills.get(mesh);return v?{...v}:null;};
 return {geometry,inspect,fill,inspectFill};
}
