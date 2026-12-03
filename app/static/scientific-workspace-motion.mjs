// Declarative motion adapter: no generated JavaScript or per-frame geometry.
export function buildWorkspaceMotion(T,parts,data){
 const tracks=data.tracks||{},bindings=data.bindings||[];
 const sample=(id,p)=>{
  const a=tracks[id];if(!Array.isArray(a)||a.length!==81)throw Error('Missing workspace track '+id);
  const x=Math.max(0,Math.min(1,p))*80,i=Math.floor(x);
  const v=a[i]+(a[Math.min(80,i+1)]-a[i])*(x-i);
  if(!Number.isFinite(v))throw Error('Nonfinite workspace track '+id);return v;
 };
 const value=(s,p)=>typeof s==='number'?s: s.track!==undefined?sample(s.track,p)*(s.scale??1)+(s.offset??0):s.frames?frameValue(s.frames,p):s.value;
 function frameValue(frames,p){
  let i=0;while(i+1<frames.length&&frames[i+1][0]<=p)i++;
  if(i===frames.length-1||p<=frames[i][0])return frames[i][1];
  const a=frames[i],b=frames[i+1];return a[1]+(b[1]-a[1])*(p-a[0])/(b[0]-a[0]);
 }
 const vector=(v,p)=>new T.Vector3(...v.map(s=>value(s,p)));
 return {update(p){
  const applied=[];
  for(const b of bindings){
   const o=parts[b.component_id];if(!o)throw Error('Unknown motion component '+b.component_id);
   const prop=b.property;
   if(prop==='align_y'){
    const a=vector(b.start,p),z=vector(b.end,p),d=z.clone().sub(a),len=d.length();
    if(len<1e-12)throw Error('Coincident linkage endpoints '+b.component_id);
    o.position.copy(a.clone().lerp(z,.5));o.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),d.divideScalar(len));
    if(b.reference_length!==undefined)o.scale.y=len/b.reference_length;
    applied.push({component_id:b.component_id,property:prop,start:a.toArray(),end:z.toArray(),length:len,provenance:b.provenance});
   }else if(prop==='visible'){
    o.visible=value(b.value,p)>=.5;applied.push({component_id:b.component_id,property:prop,value:o.visible,provenance:b.provenance});
   }else{
    const [kind,axis]=prop.split('.'),n=value(b.value,p);
    if(!['position','rotation','scale'].includes(kind)||!['x','y','z'].includes(axis)||!Number.isFinite(n))throw Error('Invalid workspace transform '+prop);
    if(kind==='scale'&&n<=0)throw Error('Nonpositive scale');
    o[kind][axis]=n;applied.push({component_id:b.component_id,property:prop,value:n,provenance:b.provenance});
   }
  }
  return {phase:p,applied};
 }};
}
