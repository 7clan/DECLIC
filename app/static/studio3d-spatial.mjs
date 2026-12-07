// Optional subject-independent geometry utilities. No generated model is required
// to use these helpers, and no educational content is validated here.
export function spatialTools(T,{onCreate=()=>{},onExpose=()=>{}}={}){
 const created=(object,options)=>{if(options?.attach!==false)onCreate(object);return object;};
 // Preserve explicit materials (including valid material arrays). A literal
 // color has an unambiguous RGB meaning, but its shading is a documented
 // default, not a guessed physical material property.
 const materialOf=m=>{
  if(m instanceof T.Material)return m;
  if(Array.isArray(m)&&m.length>0&&m.every(x=>x instanceof T.Material))return m;
  const numeric=Number.isInteger(m)&&m>=0&&m<=0xffffff;
  const hex=typeof m==='string'&&/^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i.test(m);
  const named=typeof m==='string'&&Object.prototype.hasOwnProperty.call(T.Color.NAMES||{},m.toLowerCase());
  if(numeric||hex||named||m instanceof T.Color)return new T.MeshStandardMaterial({color:named?m.toLowerCase():m});
  throw new TypeError('Material or explicit RGB color required (THREE.Material, Color, #RGB, #RRGGBB, named color, or 24-bit integer)');
 };
 const v=p=>{
  const xyz=p?.isVector3?p.toArray():p;
  if(!Array.isArray(xyz)||xyz.length!==3)throw new TypeError('Expected finite [x,y,z] or Vector3');
  if(!xyz.every(Number.isFinite))throw new RangeError('Finite coordinates required');
  return new T.Vector3(...xyz);
 };
 // Two finite scalar endpoints mean local Y coordinates. Mixed scalar/vector
 // inputs are ambiguous and never silently projected.
 function endpoints(a,b){
  if(typeof a==='number'&&typeof b==='number'){
   if(![a,b].every(Number.isFinite))throw new RangeError('Finite endpoints required');
   return [new T.Vector3(0,a,0),new T.Vector3(0,b,0)];
  }
  return [v(a),v(b)];
 }
 function axis(a,b){
  const [start,end]=endpoints(a,b),delta=end.clone().sub(start),length=delta.length();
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
  const obj=alignY(new T.Mesh(new T.CylinderGeometry(r,r,length||1,32),materialOf(material)),a,b);
  if(length===0)obj.scale.y=0;
  return created(obj,options);
 }
 function hollowCylinder(a,b,outer,inner,material,options){
  const {length}=axis(a,b);
  if(!(inner>0&&outer>inner))throw new RangeError('Expected 0 < inner radius < outer radius');
  const h=(length||1)/2;
  // Closed radial profile: outside wall, annular end, inside wall, other end.
  const profile=[[inner,-h],[outer,-h],[outer,h],[inner,h],[inner,-h]].map(([r,y])=>new T.Vector2(r,y));
  const obj=alignY(new T.Mesh(new T.LatheGeometry(profile,48),materialOf(material)),a,b);
  if(length===0)obj.scale.y=0;
  return created(obj,options);
 }
 function pointOn(a,b,t){const [start,end]=endpoints(a,b);return start.lerp(end,t);}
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
 // Bounded, reusable geometry constructors: no knowledge of the subject.
 const number=n=>{if(typeof n!=='number'||!Number.isFinite(n)||Math.abs(n)>1e5)throw new RangeError('Finite bounded coordinate required');return n;};
 // Accept native Three.js vectors or exact numeric tuples without projection,
 // padding, coercion, or reordering. Index triples remain numeric arrays only.
 const tuples=(a,n,min,max,allowVectors=true)=>{
  if(!Array.isArray(a)||a.length<min||a.length>max)throw new RangeError('Geometry point count');
  return a.map((p,i)=>{
   const q=allowVectors&&n===2&&p instanceof T.Vector2?[p.x,p.y]:allowVectors&&n===3&&p instanceof T.Vector3?[p.x,p.y,p.z]:p;
   if(!Array.isArray(q)||q.length!==n)throw new RangeError('Point dimension at index '+i+': expected '+n+' finite coordinates');
   return q.map(number);
  });
 };
 const segments=(n,lo,hi)=>{if(!Number.isInteger(n)||n<lo||n>hi)throw new RangeError('Segment count');return n;};
 const positive=n=>{if(number(n)<=0)throw new RangeError('Positive dimension required');return n;};
 function revolve(profile,material,options={}){
  const points=tuples(profile,2,2,256).map(([r,y])=>{if(r<0)throw new RangeError('Negative radius');return new T.Vector2(r,y);});
  return created(new T.Mesh(new T.LatheGeometry(points,segments(options.segments??48,3,128)),materialOf(material)),options);
 }
 function sweep(points,radius,material,options={}){
  const path=new T.CatmullRomCurve3(tuples(points,3,2,256).map(v=>new T.Vector3(...v)));
  if(path.getLength()<=1e-10)throw new RangeError('Degenerate path');
  return created(new T.Mesh(new T.TubeGeometry(path,segments(options.segments??64,2,256),positive(radius),segments(options.radialSegments??12,3,48),false),materialOf(material)),options);
 }
 function extrude(profile,depth,material,options={}){
  const outline=tuples(profile,2,3,256).map(v=>new T.Vector2(...v));
  const shape=new T.Shape(outline),holes=options.holes??[];
  if(!Array.isArray(holes)||holes.length>16)throw new RangeError('Hole count');
  for(const h of holes)shape.holes.push(new T.Path(tuples(h,2,3,256).map(v=>new T.Vector2(...v))));
  return created(new T.Mesh(new T.ExtrudeGeometry(shape,{depth:positive(depth),bevelEnabled:false,steps:1}),materialOf(material)),options);
 }
 function indexedMesh(vertices,triangles,material,options={}){
  const xyz=tuples(vertices,3,3,16384),faces=tuples(triangles,3,1,32768,false);
  if(faces.some(f=>new Set(f).size!==3||f.some(i=>!Number.isInteger(i)||i<0||i>=xyz.length)))throw new RangeError('Triangle indices');
  let g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(xyz.flat(),3));g.setIndex(faces.flat());g.computeVertexNormals();
  if(options.creaseAngleDegrees!==undefined){
   const degrees=options.creaseAngleDegrees;
   if(!Number.isFinite(degrees)||degrees<=0||degrees>=180)throw new RangeError('Explicit crease angle must be between 0 and 180 degrees');
   // Split normal attributes at declared creases without changing any face
   // coordinates. Keep the default indexed geometry for deformation use.
   const normals=faces.map(([a,b,c])=>new T.Vector3().subVectors(new T.Vector3(...xyz[b]),new T.Vector3(...xyz[a])).cross(new T.Vector3().subVectors(new T.Vector3(...xyz[c]),new T.Vector3(...xyz[a]))).normalize());
   if(normals.some(n=>n.lengthSq()<1e-12))throw new RangeError('Degenerate face normal');
   const incident=xyz.map(()=>[]);
   faces.forEach((f,i)=>f.forEach(j=>incident[j].push(i)));
   if(incident.some(a=>a.length>256))throw new RangeError('Crease normal adjacency budget');
   const cutoff=Math.cos(degrees*Math.PI/180),out=[];
   faces.forEach((f,i)=>f.forEach(j=>{
    const n=new T.Vector3();
    for(const k of incident[j])if(normals[i].dot(normals[k])>=cutoff)n.add(normals[k]);
    out.push(...n.normalize().toArray());
   }));
   const old=g;g=g.toNonIndexed();g.setAttribute('normal',new T.Float32BufferAttribute(out,3));old.dispose();
  }
  return created(new T.Mesh(g,materialOf(material)),options);
 }
 function ellipticLoft(sections,sides,subdivisions,material,options={},smooth=false){
  segments(sides,12,96);segments(subdivisions,1,8);
  const input=tuples(sections,5,2,16,false);
  if(input.some((s,i)=>s.some(x=>Math.abs(x)>100)||s[3]<=0||s[4]<=0||(i>0&&input[i-1][0]>=s[0])))throw new RangeError('Finite ordered elliptical sections');
  const h=input.slice(1).map((v,i)=>v[0]-input[i][0]),slopes=h.map((v,i)=>input[i].slice(1).map((x,k)=>(input[i+1][k+1]-x)/v)),derivatives=[slopes[0]];
  for(let i=1;i<input.length-1;i++){const a=slopes[i-1],b=slopes[i],w1=2*h[i]+h[i-1],w2=h[i]+2*h[i-1];derivatives.push(a.map((x,k)=>x*b[k]>0?(w1+w2)/(w1/x+w2/b[k]):0));}
  derivatives.push(slopes.at(-1));
  const rings=[];
  for(let i=0;i<input.length-1;i++)for(let j=0;j<subdivisions;j++){
   const a=input[i],b=input[i+1],t=j/subdivisions;
   if(!smooth){rings.push(a.map((v,k)=>v+(b[k]-v)*j/subdivisions));continue;}
   rings.push([a[0]+h[i]*t,...a.slice(1).map((v,k)=>(2*t**3-3*t**2+1)*v+(t**3-2*t**2+t)*h[i]*derivatives[i][k]+(-2*t**3+3*t**2)*b[k+1]+(t**3-t**2)*h[i]*derivatives[i+1][k])]);
  }
  rings.push(input.at(-1));
  if(rings.length*sides>12000)throw new RangeError('Loft vertex budget');
  const vertices=[],faces=[];
  for(const [z,cx,cy,rx,ry] of rings)for(let i=0;i<sides;i++){const a=2*Math.PI*i/sides;vertices.push([cx+rx*Math.cos(a),z,-(cy+ry*Math.sin(a))]);}
  for(let j=0;j<rings.length-1;j++)for(let i=0;i<sides;i++){const a=j*sides+i,b=j*sides+(i+1)%sides,c=b+sides,d=a+sides;faces.push([a,b,c],[a,c,d]);}
  const end=(rings.length-1)*sides;
  for(let i=1;i<sides-1;i++)faces.push([0,i+1,i],[end,end+i,end+i+1]);
  return indexedMesh(vertices,faces,material,options);
 }
 function variableSweep(points,radii,material,options={}){
  let p=tuples(points,3,2,256).map(x=>new T.Vector3(...x));
  let r=tuples(radii,2,p.length,p.length,false).map(x=>x.map(positive));
  // Optional interpolation preserves every explicit source section. Cap the
  // overall ring count to keep browser memory and helper bounds predictable.
  const subdivisions=segments(options.subdivisions??1,1,8);
  if((p.length-1)*subdivisions+1>256)throw new RangeError('Interpolated section count');
  for(let i=1;i<p.length;i++)if(p[i].distanceToSquared(p[i-1])<1e-16)throw new RangeError('Duplicate sections');
  // Construct source-ring frames before smoothing. Subdivision must not
  // rotate an explicitly specified elliptical section at a connection.
  const sides=segments(options.radialSegments??16,3,48),d=[];
  for(let i=1;i<p.length;i++)d.push(p[i].clone().sub(p[i-1]).normalize());
  const t=p.map((_,i)=>i===0?d[0].clone():i===p.length-1?d.at(-1).clone():d[i-1].clone().add(d[i]));
  for(const v of t){if(v.lengthSq()<1e-16)throw new RangeError('Reversing tangent');v.normalize();}
  const axes=[new T.Vector3(1,0,0),new T.Vector3(0,1,0),new T.Vector3(0,0,1)].sort((a,b)=>Math.abs(a.dot(t[0]))-Math.abs(b.dot(t[0])));
  let n=axes[0].addScaledVector(t[0],-axes[0].dot(t[0])).normalize();
  let frames=[];
  for(let i=0;i<p.length;i++){
   if(i){if(t[i-1].dot(t[i])<-.99999999)throw new RangeError('Antiparallel tangent');n.applyQuaternion(new T.Quaternion().setFromUnitVectors(t[i-1],t[i]));n.addScaledVector(t[i],-n.dot(t[i])).normalize();}
   const bin=new T.Vector3().crossVectors(t[i],n);
   frames.push(new T.Quaternion().setFromRotationMatrix(new T.Matrix4().makeBasis(n,bin,t[i])));
  }
  if(subdivisions>1){
   const curve=new T.CatmullRomCurve3(p,false,'centripetal'),next=[],rnext=[],fnext=[],count=(p.length-1)*subdivisions;
   for(let k=0;k<=count;k++){
    const i=Math.min(p.length-2,Math.floor(k/subdivisions)),f=k/subdivisions-i;
    next.push(k%subdivisions===0?p[k/subdivisions].clone():curve.getPoint(k/count));
    rnext.push(r[i].map((v,j)=>v+(r[i+1][j]-v)*f));
    // Interpolate frames, not source geometry. At every original ring the
    // original frame is reproduced exactly; intermediate sections are illustrative.
    fnext.push(k%subdivisions===0?frames[k/subdivisions].clone():frames[i].clone().slerp(frames[i+1],f));
   }
   p=next;r=rnext;frames=fnext;
  }
  const verts=[],faces=[];
  for(let i=0;i<p.length;i++){
   const n=new T.Vector3(1,0,0).applyQuaternion(frames[i]),bin=new T.Vector3(0,1,0).applyQuaternion(frames[i]);
   for(let j=0;j<sides;j++){const a=2*Math.PI*j/sides;verts.push(p[i].clone().addScaledVector(n,r[i][0]*Math.cos(a)).addScaledVector(bin,r[i][1]*Math.sin(a)).toArray());}
  }
  for(let i=0;i<p.length-1;i++)for(let j=0;j<sides;j++){const a=i*sides+j,b=i*sides+(j+1)%sides,c=b+sides,d=a+sides;faces.push([a,b,c],[a,c,d]);}
  // Optional explicit end caps. Leave conduit openings open by default.
  const caps=options.caps??'none';
  if(!['none','start','end','both'].includes(caps))throw new RangeError('Invalid cap mode');
  if(caps==='start'||caps==='both'){
   const center=verts.length;verts.push(p[0].toArray());
   for(let j=0;j<sides;j++)faces.push([center,(j+1)%sides,j]);
  }
  if(caps==='end'||caps==='both'){
   const center=verts.length;verts.push(p.at(-1).toArray());const off=(p.length-1)*sides;
   for(let j=0;j<sides;j++)faces.push([center,off+j,off+(j+1)%sides]);
  }
  return indexedMesh(verts,faces,material,options);
 }
 return Object.freeze({ellipticLoft,ellipticLoftSmooth:(a,b,c,d,e)=>ellipticLoft(a,b,c,d,e,true),variableSweep,alignY,segment,cylinder,hollowCylinder,pointOn,cutaway,expose,phase,chapter,track,revolve,sweep,extrude,indexedMesh});
}

// Normalize both documented vector arguments and common coordinate overloads.
// Reject malformed input explicitly; never invent a missing coordinate.
export function normalizeLabelArguments(offset,visual,options){
 if([offset,visual,options].every(Number.isFinite))return {offset:[offset,visual,options],visual:null,options:{}};
 const xyz=offset?.isVector3?offset.toArray():offset;
 if(!Array.isArray(xyz)||xyz.length!==3||!xyz.every(Number.isFinite))throw new TypeError('Label offset requires finite [x,y,z]');
 return {offset:xyz,visual,options};
}
