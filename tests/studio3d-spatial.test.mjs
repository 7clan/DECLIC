import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {spatialTools} from '../app/static/studio3d-spatial.mjs';
const api=spatialTools(T),mat=new T.MeshBasicMaterial();
const near=(a,b)=>assert.ok(a.distanceTo(new T.Vector3(...b))<1e-6,JSON.stringify([a,b]));
for(const [name,a,b] of [
 ['vertical',[2,-3,1],[2,5,1]],
 ['horizontal',[0,1,-2],[7,1,-2]],
 ['oblique',[-3,2,1],[5,-4,8]],
 ['reversed',[0,4,0],[0,-3,0]]
]){
 test(name+' cylinder and hollow tube use exact endpoints',()=>{
  const len=new T.Vector3(...a).distanceTo(new T.Vector3(...b));
  for(const obj of [api.cylinder(a,b,.5,mat),api.hollowCylinder(a,b,1,.6,mat)]){
   obj.updateMatrixWorld(true);
   near(obj.localToWorld(new T.Vector3(0,-len/2,0)),a);
   near(obj.localToWorld(new T.Vector3(0,len/2,0)),b);
  }
  const {mount,spin,length}=api.segment(a,b);
  spin.rotation.y=1.8;mount.updateMatrixWorld(true);
  near(spin.localToWorld(new T.Vector3(0,-length/2,0)),a);
  near(spin.localToWorld(new T.Vector3(0,length/2,0)),b);
 });
}
test('hollow tube actually has inner and outer walls and empty center',()=>{
 const tube=api.hollowCylinder([0,-2,0],[0,2,0],1,.5,mat);
 const p=tube.geometry.getAttribute('position');
 let min=Infinity,max=0;
 for(let i=0;i<p.count;i++){const r=Math.hypot(p.getX(i),p.getZ(i));min=Math.min(min,r);max=Math.max(max,r);}
 assert.ok(Math.abs(min-.5)<1e-6&&Math.abs(max-1)<1e-6);
 // A ray parallel to the axis through the center must pass through.
 tube.updateMatrixWorld(true);
 assert.equal(new T.Raycaster(new T.Vector3(0,-4,0),new T.Vector3(0,1,0)).intersectObject(tube).length,0);
});
test('shared coordinates also define moving endpoints',()=>{
 const a=[-2,4,1],b=[3,-1,5],obj=new T.Mesh(new T.CylinderGeometry(1,1,1),mat);
 for(const t of [.2,.6,1]){
  const end=api.pointOn(a,b,t);
  api.alignY(obj,a,end);
  obj.scale.y=end.distanceTo(new T.Vector3(...a));obj.updateMatrixWorld(true);
  near(obj.localToWorld(new T.Vector3(0,-.5,0)),a);
  near(obj.localToWorld(new T.Vector3(0,.5,0)),end.toArray());
 }
});
