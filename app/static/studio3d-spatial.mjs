// Optional subject-independent geometry utilities. No generated model is required
// to use these helpers, and no educational content is validated here.
export function spatialTools(T){
 const v=p=>p?.isVector3?p.clone():new T.Vector3(...p);
 function axis(a,b){
  const start=v(a),end=v(b),delta=end.clone().sub(start),length=delta.length();
  if(!Number.isFinite(length)||length<=0)throw new RangeError('Distinct finite endpoints required');
  return {start,end,length,direction:delta.multiplyScalar(1/length),center:start.clone().lerp(end,.5)};
 }
 // Set pose in the parent coordinate system, leaving scale intact.
 function alignY(object,a,b){
  const q=axis(a,b);
  object.position.copy(q.center);
  object.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),q.direction);
  return object;
 }
 function segment(a,b){
  const {length}=axis(a,b);
  const mount=alignY(new T.Group(),a,b),spin=new T.Group();
  mount.add(spin);
  return {mount,spin,length};
 }
 function cylinder(a,b,r,material){
  const {length}=axis(a,b);
  return alignY(new T.Mesh(new T.CylinderGeometry(r,r,length,32),material),a,b);
 }
 function hollowCylinder(a,b,outer,inner,material){
  const {length}=axis(a,b);
  if(!(inner>0&&outer>inner))throw new RangeError('Expected 0 < inner radius < outer radius');
  const h=length/2;
  // Closed radial profile: outside wall, annular end, inside wall, other end.
  const profile=[[inner,-h],[outer,-h],[outer,h],[inner,h],[inner,-h]].map(([r,y])=>new T.Vector2(r,y));
  return alignY(new T.Mesh(new T.LatheGeometry(profile,48),material),a,b);
 }
 function pointOn(a,b,t){return v(a).lerp(v(b),t);}
 return Object.freeze({alignY,segment,cylinder,hollowCylinder,pointOn});
}
