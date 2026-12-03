// Optional subject-independent geometry utilities. No generated model is required
// to use these helpers, and no educational content is validated here.
export function spatialTools(T,{onCreate=()=>{},onExpose=()=>{}}={}){
 const created=(object,options)=>{if(options?.attach!==false)onCreate(object);return object;};
 const v=(p,role='coordinate')=>{
  const values=p?.isVector3?[p.x,p.y,p.z]:p;
  if(!Array.isArray(values)||values.length!==3||!values.every(n=>typeof n==='number'))throw new TypeError(role+': expected numeric [x,y,z] or Vector3');
  if(!values.every(Number.isFinite))throw new RangeError(role+': finite coordinates required');
  return new T.Vector3(...values);
 };
 const endpoints=(a,b)=>typeof a==='number'&&typeof b==='number'?[[0,a,0],[0,b,0]]:[a,b];
 function axis(a,b){
  [a,b]=endpoints(a,b);
  const start=v(a,"axis start"),end=v(b,"axis end"),delta=end.clone().sub(start),length=delta.length();
  if(!Number.isFinite(length))throw new RangeError('Finite endpoints required');
  return {start,end,length,direction:length>0?delta.multiplyScalar(1/length):null,center:start.clone().lerp(end,.5)};
 }
 // Set pose in the parent coordinate system, leaving scale intact.
 function alignY(object,a,b){
  const q=axis(a,b);
  object.position.copy(q.center);
  if(q.direction)object.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),q.direction);
  return object;
 }
 function segment(a,b,options){
  const {length}=axis(a,b);
  const mount=alignY(new T.Group(),a,b),spin=new T.Group();
  mount.add(spin);
  created(mount,options);return {mount,spin,length};
 }
 function cylinder(a,b,r,material,options){
  const {length}=axis(a,b);
  // A collapsed cylinder uses a unit-height reference mesh so scale.y can
  // later grow it from zero to any requested length.
  const obj=alignY(new T.Mesh(new T.CylinderGeometry(r,r,length||1,32),material),a,b);
  if(length===0)obj.scale.y=0;
  return created(obj,options);
 }
 function hollowCylinder(a,b,outer,inner,material,options){
  const {length}=axis(a,b);
  if(!(inner>0&&outer>inner))throw new RangeError('Expected 0 < inner radius < outer radius');
  const h=(length||1)/2;
  // Closed radial profile: outside wall, annular end, inside wall, other end.
  const profile=[[inner,-h],[outer,-h],[outer,h],[inner,h],[inner,-h]].map(([r,y])=>new T.Vector2(r,y));
  const obj=alignY(new T.Mesh(new T.LatheGeometry(profile,48),material),a,b);
  if(length===0)obj.scale.y=0;
  return created(obj,options);
 }
 function pointOn(a,b,t){[a,b]=endpoints(a,b);if(!Number.isFinite(t))throw new TypeError("pointOn: finite fraction required");return v(a,"pointOn start").lerp(v(b,"pointOn end"),t);}
 // Keep the positive side of a world-space plane. Clone materials so other
 // meshes sharing the original material remain unchanged.
 function cutaway(object,normal,point=[0,0,0]){
  const n=v(normal);
  if(!Number.isFinite(n.lengthSq())||n.lengthSq()===0)throw new RangeError('Nonzero finite plane normal required');
  const plane=new T.Plane().setFromNormalAndCoplanarPoint(n.normalize(),v(point));
  applyClip(object,plane);return object;
 }
 function applyClip(object,plane){
  const clone=m=>{const c=m.clone();c.clippingPlanes=[...(m.clippingPlanes||[]),plane];c.side=T.DoubleSide;return c;};
  object.traverse(o=>{if(o.isMesh&&o.material)o.material=Array.isArray(o.material)?o.material.map(clone):clone(o.material);});
 }
 // An explicitly selected enclosure opens toward the camera. Only its own
 // materials are clipped; separate internal objects are not affected.
 function expose(object,point=[0,0,0]){
  const anchor=v(point),plane=new T.Plane().setFromNormalAndCoplanarPoint(new T.Vector3(-1,-1,-1).normalize(),anchor);
  applyClip(object,plane);onExpose({plane,anchor});return object;
 }
 function phase(p,start,end){
  if(![p,start,end].every(Number.isFinite)||end<=start)throw new RangeError('Invalid animation interval');
  return Math.max(0,Math.min(1,(p-start)/(end-start)));
 }
 function chapter(p,index,count){return phase(p,index/count,(index+1)/count);}
 // Optional deterministic transform track. Times are global narration fractions;
 // omitted properties carry forward, including the object's original pose.
 // Rotation is Euler radians and intentionally unwrapped for repeated spins.
 function track(object,frames){
  const keys=['position','rotation','scale'];
  const base={position:object.position.toArray(),rotation:object.rotation.toArray().slice(0,3),scale:object.scale.toArray(),visible:object.visible};
  const state={...base};const poses=[];
  for(const frame of frames){
   if(!Number.isFinite(frame.at)||frame.at<0||frame.at>1||(poses.length&&frame.at<=poses.at(-1).at))throw new RangeError('Track times must increase in [0,1]');
   for(const key of keys)if(frame[key]!==undefined){
    const a=frame[key];if(!Array.isArray(a)||a.length!==3||!a.every(Number.isFinite))throw new RangeError('Expected finite transform vector');
    state[key]=a.slice();
   }
   if(typeof frame.visible==='boolean')state.visible=frame.visible;
   poses.push({at:frame.at,...state});
  }
  if(!poses.length||poses[0].at>0)poses.unshift({at:0,...base});
  return p=>{
   const t=Math.max(0,Math.min(1,p));
   let i=0;while(i+1<poses.length&&poses[i+1].at<=t)i++;
   const a=poses[i],b=poses[i+1]||a,q=a===b?0:phase(t,a.at,b.at);
   for(const key of keys)object[key].set(...a[key].map((n,j)=>n+(b[key][j]-n)*q));
   object.visible=a.visible;
  };
 }
 return Object.freeze({alignY,segment,cylinder,hollowCylinder,pointOn,cutaway,expose,phase,chapter,track});
}
