// Optional data-only reference geometry. No network, file paths or executable payloads.
// Keep trusted originals separate from mutable geometry returned to the author.
export function referenceLibrary(THREE, rows=[]){
 if(!Array.isArray(rows)||rows.length>16)throw Error('Invalid reference list');
 const sources=new Map(),issued=new WeakMap();let budget=0;
 for(const row of rows){
  if(!row||typeof row.id!=='string'||!row.id||row.id.length>80||sources.has(row.id))throw Error('Invalid reference ID');
  const p=row.positions,f=row.indices;
  if(!Array.isArray(p)||p.length<9||p.length%3||!p.every(x=>typeof x==='number'&&Number.isFinite(x)&&Math.abs(x)<=1e5))throw Error('Invalid reference positions');
  if(!Array.isArray(f)||f.length<3||f.length%3||!f.every(x=>Number.isInteger(x)&&x>=0&&x<p.length/3))throw Error('Invalid reference indices');
  budget+=p.length+f.length;if(budget>600000)throw Error('Reference geometry budget exceeded');
  sources.set(row.id,{positions:new Float32Array(p),indices:new Uint32Array(f)});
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
 return {geometry,inspect};
}
