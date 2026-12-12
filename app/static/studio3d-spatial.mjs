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
  // Accept native Three.js shapes as well as coordinate arrays. Sample
  // curves into the same bounded polygon contract; retain holes and validate
  // every coordinate before constructing geometry.
  let points=profile,holes=options.holes??[];
  if(profile instanceof T.Shape){
   if(options.holes!==undefined)throw new RangeError('Use native shape holes or explicit polygon holes, not both');
   const paths=[profile,...profile.holes];
   if(paths.length>17||paths.some(p=>!(p instanceof T.Path)||p.curves.length>256))throw new RangeError('Shape curve budget');
   const extracted=profile.extractPoints(segments(options.curveSegments??12,1,32));
   points=extracted.shape;holes=extracted.holes;
  }
  const outline=tuples(points,2,3,256).map(v=>new T.Vector2(...v));
  const shape=new T.Shape(outline);
  if(!Array.isArray(holes)||holes.length>16)throw new RangeError('Hole count');
  for(const h of holes)shape.holes.push(new T.Path(tuples(h,2,3,256).map(v=>new T.Vector2(...v))));
  return created(new T.Mesh(new T.ExtrudeGeometry(shape,{depth:positive(depth),bevelEnabled:false,steps:1}),materialOf(material)),options);
 }
 // Repeat an author-defined unit profile in an exact parameter lattice.
 // map receives (periodIndex + fraction, offset), not a guessed shape.
 // No domain-specific geometry or physical law is implied.
 function repeatProfile(pattern,count,map){
  const unit=tuples(pattern,2,2,64);
  if(!Number.isInteger(count)||count<1||unit.length*count>256)throw new RangeError('Repeated profile point budget');
  if(typeof map!=='function'||unit.some(([u],i)=>u<0||u>=1||(i>0&&u<unit[i-1][0])))throw new RangeError('Expected ordered unit profile fractions in [0,1)');
  const points=[];
  for(let i=0;i<count;i++)for(const [u,offset] of unit)points.push(map(i+u,offset));
  return tuples(points,2,2,256);
 }
 // Physical-distance variant of repeatProfile. Both unit-profile distances
 // and pitch have the same units. The callback receives actual distance
 // (not a normalized fraction) and the unchanged profile offset.
 function repeatProfileDistance(pattern,count,pitch,map){
  const period=positive(pitch);
  const unit=tuples(pattern,2,2,64);
  if(unit.some(([d])=>d<0||d>=period))throw new RangeError('Profile distances must lie in [0,pitch)');
  if(typeof map!=='function')throw new RangeError('Profile mapping required');
  return repeatProfile(unit.map(([d,h])=>[d/period,h]),count,(u,h)=>map(u*period,h));
 }
 function indexedMesh(vertices,triangles,material,options={}){
  const xyz=tuples(vertices,3,3,16384),faces=tuples(triangles,3,1,32768,false);
  if(faces.some(f=>new Set(f).size!==3||f.some(i=>!Number.isInteger(i)||i<0||i>=xyz.length)))throw new RangeError('Triangle indices');
  const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(xyz.flat(),3));g.setIndex(faces.flat());g.computeVertexNormals();return created(new T.Mesh(g,materialOf(material)),options);
 }
 // Generic rectangular parameter domain with stable indexed topology. The
 // author defines its shape and field mapping, not triangle-buffer offsets.
 function parametricSurface(uSegments,vSegments,material,options={}){
  const nu=segments(uSegments,1,128),nv=segments(vSegments,1,128),stride=nv+1,n=(nu+1)*stride;
  if(n>16384)throw new RangeError('Surface vertex budget');
  const mat=materialOf(material);
  // A Three.js material may already opt into vertex colors. Honor that
  // standard configuration when the helper option is omitted.
  const colored=options.vertexColors===true||(options.vertexColors===undefined&&!Array.isArray(mat)&&mat.vertexColors===true);
  if(colored&&Array.isArray(mat))throw new TypeError('Vertex colors require single material');
  const g=new T.BufferGeometry(),xyz=new Float32Array(n*3),rgb=colored?new Float32Array(n*3):null,idx=[];
  g.setAttribute('position',new T.BufferAttribute(xyz,3));
  if(rgb){rgb.fill(1);g.setAttribute('color',new T.BufferAttribute(rgb,3));}
  for(let i=0;i<nu;i++)for(let j=0;j<nv;j++){const k=i*stride+j;idx.push(k,k+stride,k+1,k+1,k+stride,k+stride+1);}
  g.setIndex(idx);
  const mesh=created(new T.Mesh(g,!Array.isArray(mat)&&mat.vertexColors!==colored?mat.clone():mat),options);
  if(!Array.isArray(mesh.material))mesh.material.vertexColors=colored;
  function setSurface(fn,colorFn){
   if(typeof fn!=='function')throw new TypeError('Surface position mapping must be a function');
   if(colorFn!==undefined&&typeof colorFn!=='function')throw new TypeError('Surface color mapping must be a function');
   if(colorFn!==undefined&&!rgb)throw new TypeError('Surface color mapping requires vertexColors:true on material or helper options');
   for(let i=0;i<=nu;i++)for(let j=0;j<=nv;j++){
    const u=i/nu,v=j/nv,k=3*(i*stride+j),p=fn(u,v);
    const q=p?.isVector3?p.toArray():p;
    if(!Array.isArray(q)||q.length!==3)throw new TypeError('Surface mapping must return xyz');
    xyz[k]=number(q[0]);xyz[k+1]=number(q[1]);xyz[k+2]=number(q[2]);
    if(colorFn){const c=colorFn(u,v);if(!c?.isColor||![c.r,c.g,c.b].every(x=>Number.isFinite(x)&&x>=0&&x<=1))throw new TypeError('Expected finite THREE.Color');rgb[k]=c.r;rgb[k+1]=c.g;rgb[k+2]=c.b;}
   }
   g.attributes.position.needsUpdate=true;if(rgb)g.attributes.color.needsUpdate=true;
   g.computeVertexNormals();g.computeBoundingBox();g.computeBoundingSphere();
   return mesh;
  }
  return Object.freeze({mesh,setSurface});
 }
 // A geometric vector glyph, not a motion or physics solver. The author
 // chooses its display-space endpoints, scale, material and placement.
 // Solid shaft and cone avoid one-pixel WebGL lines and default world-unit heads.
 function vectorGlyph(material,options={}){
  if(!Number.isFinite(options.shaftRadius)||!Number.isFinite(options.headRadius))throw new TypeError('vectorGlyph(material,{shaftRadius,headRadius,headFraction}) requires explicit finite radii in scene units');
  const shaftRadius=positive(options.shaftRadius),headRadius=positive(options.headRadius);
  const headFraction=options.headFraction??.32;
  if(headRadius<shaftRadius||!Number.isFinite(headFraction)||headFraction<=0||headFraction>=1)throw new RangeError('Invalid vector glyph dimensions');
  const mat=materialOf(material),group=created(new T.Group(),options);
  const shaft=new T.Mesh(new T.CylinderGeometry(shaftRadius,shaftRadius,1,12),mat);
  const head=new T.Mesh(new T.ConeGeometry(headRadius,1,16),mat);
  shaft.name='vector-shaft';head.name='vector-head';group.add(shaft,head);group.visible=false;
  function setEndpoints(start,end){
   const a=v(start),b=v(end);
   for(const n of [...a.toArray(),...b.toArray()])number(n);
   const q=axis(a,b);
   group.position.copy(a);group.visible=q.length>1e-12;
   if(!group.visible){shaft.scale.y=0;head.scale.y=0;return group;}
   group.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),q.direction);
   const h=q.length*headFraction,l=q.length-h;
   shaft.position.set(0,l/2,0);shaft.scale.set(1,l,1);
   head.position.set(0,l+h/2,0);head.scale.set(1,h,1);
   return group;
  }
  return Object.freeze({group,setEndpoints});
 }
 // Persistent solid path. Every point is in the group's local coordinate
 // system. The author chooses all points, radius, material, and physical
 // relationships. No automatic pathfinding or domain-specific motion.
 function solidPath(points,radius,material,options={}){
  const r=positive(radius),mat=materialOf(material);
  const initial=tuples(points,3,2,65);
  const group=created(new T.Group(),options);
  if(typeof options.name==='string')group.name=options.name.slice(0,100);
  const geometry=new T.CylinderGeometry(r,r,1,12);
  const links=Array.from({length:initial.length-1},(_,i)=>{
   const mesh=new T.Mesh(geometry,mat);mesh.name='path-segment-'+i;group.add(mesh);return mesh;
  });
  function setPoints(next){
   const xyz=tuples(next,3,initial.length,initial.length);
   for(let i=0;i<links.length;i++){
    const q=axis(xyz[i],xyz[i+1]),mesh=links[i];
    mesh.position.copy(q.center);mesh.visible=q.length>1e-12;
    mesh.scale.set(1,mesh.visible?q.length:0,1);
    if(mesh.visible)mesh.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),q.direction);
   }
   return group;
  }
  setPoints(initial);
  return Object.freeze({group,setPoints});
 }
 return Object.freeze({alignY,segment,cylinder,hollowCylinder,pointOn,cutaway,expose,phase,chapter,track,revolve,sweep,extrude,indexedMesh,parametricSurface,vectorGlyph,repeatProfile,repeatProfileDistance,solidPath});
}

// Normalize both documented vector arguments and common coordinate overloads.
// Reject malformed input explicitly; never invent a missing coordinate.
export function normalizeLabelArguments(offset,visual,options){
 if([offset,visual,options].every(Number.isFinite))return {offset:[offset,visual,options],visual:null,options:{}};
 const xyz=offset?.isVector3?offset.toArray():offset;
 if(!Array.isArray(xyz)||xyz.length!==3||!xyz.every(Number.isFinite))throw new TypeError('Label offset requires finite [x,y,z]');
 return {offset:xyz,visual,options};
}

// Scientific callouts must identify a real scene object. Never use the
// legacy world-unit sprite for a null anchor, and never overwrite a name
// the author explicitly assigned. A label supplies semantic metadata only.
export function scientificLabelAnchor(text,object,visual,scene){
 if(!object?.isObject3D||object===scene||object.isSprite)throw new TypeError('Scientific api.label requires an actual Mesh or component Group anchor; for moving values attach the label to the moving group and use api.setLabelText. Null/world-space labels are not supported.');
 if(visual!=null&&(!visual.isObject3D||visual===scene||visual.isSprite))throw new TypeError('Scientific label visual must be an actual component object');
 const name=String(text).trim().slice(0,100);
 if(!object.name&&name)object.name=name;
 return visual??object;
}
// Crop unused transparent width and preserve aspect ratio at a bounded
// screen height. A short label must not be scaled to fit a 512px canvas.
export function scientificLabelLayout(textWidth){
 if(!Number.isFinite(textWidth)||textWidth<0)throw new RangeError('Finite text width required');
 const crop=Math.min(512,Math.max(172,textWidth+16));
 const width=Math.min(184,crop*24/64);
 return {crop,repeat:crop/512,offset:(1-crop/512)/2,w:width,h:width*64/crop};
}
