// Read-only sampled scientific fields. No executable payloads or network access.
// All samples are in physical coordinates and seconds. Linear interpolation
// reconstructs the sampled model, not an independent physics simulation.
export function fieldLibrary(rows=[]){
 if(!Array.isArray(rows)||rows.length>8)throw Error('Invalid field list');
 const fields=new Map(),reads=new Map(),frame=new Map(),temporal=new Map();let budget=0,currentPhase=null;
 function axis(a,limit){
  if(!Array.isArray(a)||a.length<2||a.length>limit||!a.every((v,i)=>typeof v==='number'&&Number.isFinite(v)&&(!i||v>a[i-1])))throw Error('Invalid field axis');
  return Float64Array.from(a);
 }
 for(const r of rows){
  if(!r||typeof r.id!=='string'||!/^[a-z][a-z0-9_]{0,39}$/.test(r.id)||fields.has(r.id))throw Error('Invalid field ID');
  const t=axis(r.times,1201),x=axis(r.coordinates,481),v=r.values;
  if(!Array.isArray(v)||v.length!==t.length*x.length||!v.every(n=>typeof n==='number'&&Number.isFinite(n)&&Math.abs(n)<=1e15))throw Error('Invalid field values');
  budget+=v.length;if(budget>900000)throw Error('Sampled field budget exceeded');
  let min=Infinity,max=-Infinity;for(const n of v){min=Math.min(min,n);max=Math.max(max,n);}
  fields.set(r.id,{t,x,v:Float64Array.from(v),range:Object.freeze([min,max])});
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
  if(currentPhase!==null){
   const phase=Math.max(0,Math.min(1,(time-f.t[0])/(f.t.at(-1)-f.t[0])));
   const t=temporal.get(id)||{min:1,max:0,max_error:0};
   t.min=Math.min(t.min,phase);t.max=Math.max(t.max,phase);t.max_error=Math.max(t.max_error,Math.abs(phase-currentPhase));temporal.set(id,t);
  }
  return l+a*(r-l);
 }
 function domain(id){
  const f=fields.get(id);if(!f)throw Error('Unknown exact field ID');
  return Object.freeze({time:Object.freeze([f.t[0],f.t.at(-1)]),coordinate:Object.freeze([f.x[0],f.x.at(-1)])});
 }
 function coordinate(id,u){
  const f=fields.get(id);if(!f)throw Error('Unknown exact field ID');
  if(!Number.isFinite(u)||u<0||u>1)throw Error('Normalized spatial coordinate must be in [0,1]');
  return f.x[0]+u*(f.x.at(-1)-f.x[0]);
 }
 function range(id){
  const f=fields.get(id);if(!f)throw Error('Unknown exact field ID');
  return f.range;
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
 // A renderer-owned frame clock removes ambiguous time/spatial argument
 // ordering from ordinary animated-field authoring. Legacy explicit-time
 // methods remain available for genuinely different temporal comparisons.
 function currentField(id,u){
  if(arguments.length!==2)throw Error('currentField expects exactly (field ID, normalized spatial coordinate)');
  if(currentPhase===null)throw Error('currentField is only available during the scene update');
  return sampleAt(id,currentPhase,u);
 }
 function currentProfile(id,count=33){
  if(arguments.length<1||arguments.length>2)throw Error('currentProfile expects (field ID, optional sample count)');
  if(currentPhase===null)throw Error('currentProfile is only available during the scene update');
  return profile(id,currentPhase,count);
 }
 function beginFrame(p=null){
  if(p!==null&&(!Number.isFinite(p)||p<0||p>1))throw Error('Invalid frame phase');
  currentPhase=p;frame.clear();temporal.clear();
 }
 function temporalCoverage(){return Object.fromEntries([...temporal].map(([id,r])=>[id,{phase_min:r.min,phase_max:r.max,max_phase_error:r.max_error}]));}
 function coverage(){return Object.fromEntries([...frame].map(([id,r])=>[id,{reads:r.reads,spatial_bins:(r.mask>>>0).toString(2).replace(/0/g,'').length,normalized_span:r.max-r.min}]));}
 return Object.freeze({sample,sampleAt,profile,currentField,currentProfile,domain,coordinate,range,usage,beginFrame,coverage,temporalCoverage});
}
