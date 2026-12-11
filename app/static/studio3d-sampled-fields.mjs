// Read-only sampled scientific fields. No executable payloads or network access.
// All samples are in physical coordinates and seconds. Linear interpolation
// reconstructs the sampled model, not an independent physics simulation.
export function fieldLibrary(rows=[]){
 if(!Array.isArray(rows)||rows.length>8)throw Error('Invalid field list');
 const fields=new Map(),reads=new Map(),frame=new Map();let budget=0;
 function axis(a,limit){
  if(!Array.isArray(a)||a.length<2||a.length>limit||!a.every((v,i)=>typeof v==='number'&&Number.isFinite(v)&&(!i||v>a[i-1])))throw Error('Invalid field axis');
  return Float64Array.from(a);
 }
 for(const r of rows){
  if(!r||typeof r.id!=='string'||!/^[a-z][a-z0-9_]{0,39}$/.test(r.id)||fields.has(r.id))throw Error('Invalid field ID');
  const t=axis(r.times,1201),x=axis(r.coordinates,481),v=r.values;
  if(!Array.isArray(v)||v.length!==t.length*x.length||!v.every(n=>typeof n==='number'&&Number.isFinite(n)&&Math.abs(n)<=1e15))throw Error('Invalid field values');
  budget+=v.length;if(budget>900000)throw Error('Sampled field budget exceeded');
  fields.set(r.id,{t,x,v:Float64Array.from(v)});
 }
 function interval(a,q){
  if(!Number.isFinite(q))throw Error('Invalid field coordinate');
  const tol=1e-10*Math.max(1,Math.abs(a[0]),Math.abs(a.at(-1)));
  if(q<a[0]-tol||q>a.at(-1)+tol)throw Error('Field extrapolation is not permitted');
  q=Math.max(a[0],Math.min(a.at(-1),q));
  let lo=0,hi=a.length-1;
  while(hi-lo>1){const mid=(hi+lo)>>1;if(a[mid]<=q)lo=mid;else hi=mid;}
  return [lo,(q-a[lo])/(a[hi]-a[lo])];
 }
 function sample(id,time,coordinate){
  const f=fields.get(id);if(!f)throw Error('Unknown exact field ID');
  const [i,a]=interval(f.t,time),[j,b]=interval(f.x,coordinate),n=f.x.length,k=i*n+j;
  const l=f.v[k]+b*(f.v[k+1]-f.v[k]),r=f.v[k+n]+b*(f.v[k+n+1]-f.v[k+n]);
  reads.set(id,(reads.get(id)||0)+1);
  const q=Math.max(0,Math.min(1,(coordinate-f.x[0])/(f.x.at(-1)-f.x[0])));
  const record=frame.get(id)||{reads:0,mask:0,min:1,max:0};
  record.reads++;record.mask|=1<<Math.min(15,Math.floor(q*16+1e-10));record.min=Math.min(record.min,q);record.max=Math.max(record.max,q);frame.set(id,record);
  return l+a*(r-l);
 }
 function domain(id){
  const f=fields.get(id);if(!f)throw Error('Unknown exact field ID');
  return Object.freeze({time:Object.freeze([f.t[0],f.t.at(-1)]),coordinate:Object.freeze([f.x[0],f.x.at(-1)])});
 }
 // Explicit normalized coordinates address the stored sample domain, not
 // the physical boundary of a cell-centred numerical mesh. Never extrapolate.
 function sampleAt(id,p,u){
  const f=fields.get(id);if(!f)throw Error('Unknown exact field ID');
  if(!Number.isFinite(p)||!Number.isFinite(u)||p<0||p>1||u<0||u>1)throw Error('Normalized field coordinates must be in [0,1]');
  return sample(id,f.t[0]+p*(f.t.at(-1)-f.t[0]),f.x[0]+u*(f.x.at(-1)-f.x[0]));
 }
 function profile(id,p,count=33){
  const f=fields.get(id);if(!f)throw Error('Unknown exact field ID');
  if(!Number.isInteger(count)||count<2||count>481)throw Error('Invalid field profile resolution');
  const result=[];
  for(let i=0;i<count;i++){const u=i/(count-1);result.push(Object.freeze({coordinate:f.x[0]+u*(f.x.at(-1)-f.x[0]),value:sampleAt(id,p,u)}));}
  return Object.freeze(result);
 }
 function usage(){return Object.fromEntries(reads);}
 function beginFrame(){frame.clear();}
 function coverage(){return Object.fromEntries([...frame].map(([id,r])=>[id,{reads:r.reads,spatial_bins:(r.mask>>>0).toString(2).replace(/0/g,'').length,normalized_span:r.max-r.min}]));}
 return Object.freeze({sample,sampleAt,profile,domain,usage,beginFrame,coverage});
}
