// Static mesh provenance controls drawing only, never replaces source vertices.
// Each exact source mesh is rendered by one visible owner; selected owners take
// precedence during focus/cut/isolation. Full original indices remain available.
export function createSurfaceOwnership(nodes,ranges){
 if(!ranges)return null;
 const items=new Map();const sizes=new Map();
 for(const [id,o] of nodes){
  const g=o.geometry,src=g.getIndex(),rs=ranges[id];
  if(!src||!Array.isArray(rs)||!rs.length)throw Error('Missing indexed source surface ranges');
  const original=src.array.slice();let cursor=0;
  for(const [key,start,n] of rs){
   if(typeof key!=='string'||!Number.isInteger(start)||!Number.isInteger(n)||n<=0||start!==cursor||(sizes.has(key)&&sizes.get(key)!==n))throw Error('Invalid source surface provenance');
   sizes.set(key,n);cursor+=n;
  }
  if(cursor*3!==original.length)throw Error('Surface ranges do not match exported indices');
  items.set(id,{o,g,original,rs,count:cursor});
 }
 const total=[...items.values()].reduce((a,x)=>a+x.count,0),unique=[...sizes.values()].reduce((a,x)=>a+x,0);
 let drawn=0,visibleKeys=0;
 function apply(active,selected=[]){
  const allowed=new Set(active),priority=new Set(selected),seen=new Set();
  const order=[...items.entries()].sort((a,b)=>Number(priority.has(b[0]))-Number(priority.has(a[0]))||a[1].count-b[1].count||a[0].localeCompare(b[0]));
  drawn=0;
  for(const [id,x] of order){
   const index=x.g.getIndex(),arr=index.array;let n=0;
   if(allowed.has(id))for(const [key,first,count] of x.rs){
    if(seen.has(key))continue;
    seen.add(key);arr.set(x.original.subarray(first*3,(first+count)*3),n);n+=count*3;
   }
   index.needsUpdate=true;x.g.setDrawRange(0,n);drawn+=n/3;
  }
  visibleKeys=seen.size;
 }
 function summary(){return {sourceTriangleInstances:total,uniqueSourceMeshTriangles:unique,renderedSourceTriangles:drawn,visibleSourceMeshes:visibleKeys};}
 return {apply,summary};
}
