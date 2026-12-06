// Bounded arbitrary-section loft. Exact authored section vertices are preserved.
// No subject model; closed cross sections share the same explicitly ordered vertex IDs.
export function loftSections(T,sections,{caps='none'}={}){
 if(!Array.isArray(sections)||sections.length<2||sections.length>128)throw RangeError('Section count');
 const n=sections[0]?.length;
 if(!Number.isInteger(n)||n<3||n>96||!['none','start','end','both'].includes(caps))throw RangeError('Section contract');
 const verts=[];const faces=[];
 for(const s of sections){
  if(!Array.isArray(s)||s.length!==n)throw RangeError('Corresponding section vertex count required');
  for(const p of s){
   if(!Array.isArray(p)||p.length!==3||!p.every(x=>Number.isFinite(x)&&Math.abs(x)<=1e5))throw RangeError('Finite 3D section vertex');
   verts.push(p.slice());
  }
  for(let i=0;i<n;i++)if(new T.Vector3(...s[i]).distanceToSquared(new T.Vector3(...s[(i+1)%n]))<1e-16)throw RangeError('Duplicate section vertices');
 }
 for(let i=0;i<sections.length-1;i++)for(let j=0;j<n;j++){
  const a=i*n+j,b=i*n+(j+1)%n,c=b+n,d=a+n;faces.push(a,b,c,a,c,d);
 }
 // Planar cap triangulation, including concave sections. Source order is
 // retained; reject nonplanar or degenerate cap requests.
 function cap(index,reverse){
  const ring=sections[index].map(p=>new T.Vector3(...p)),origin=ring[0],normal=new T.Vector3();
  for(let j=1;j<ring.length-1;j++)normal.add(new T.Vector3().subVectors(ring[j],origin).cross(new T.Vector3().subVectors(ring[j+1],origin)));
  if(normal.lengthSq()<1e-16)throw RangeError('Degenerate cap');normal.normalize();
  const u=new T.Vector3().subVectors(ring[1],origin).normalize(),v=new T.Vector3().crossVectors(normal,u);
  if(ring.some(p=>Math.abs(new T.Vector3().subVectors(p,origin).dot(normal))>1e-6))throw RangeError('Nonplanar cap');
  const points=ring.map(p=>{const d=new T.Vector3().subVectors(p,origin);return new T.Vector2(d.dot(u),d.dot(v));});
  const tris=T.ShapeUtils.triangulateShape(points,[]);
  if(tris.length!==n-2)throw RangeError('Cap triangulation incomplete');
  for(const t of tris){const q=t.map(j=>index*n+j);faces.push(...(reverse?[q[0],q[2],q[1]]:q));}
 }
 if(caps==='start'||caps==='both')cap(0,true);
 if(caps==='end'||caps==='both')cap(sections.length-1,false);
 for(let i=0;i<faces.length;i+=3){
  const [a,b,c]=faces.slice(i,i+3).map(j=>new T.Vector3(...verts[j]));
  if(new T.Vector3().subVectors(b,a).cross(new T.Vector3().subVectors(c,a)).lengthSq()<1e-20)throw RangeError('Degenerate loft triangle');
 }
 const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(verts.flat(),3));g.setIndex(faces);g.computeVertexNormals();g.computeBoundingBox();return g;
}
