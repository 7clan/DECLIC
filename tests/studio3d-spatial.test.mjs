import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {spatialTools,scientificLabelAnchor,scientificLabelLayout} from '../app/static/studio3d-spatial.mjs';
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


test('cutaway clips only selected meshes and preserves shared material',()=>{
 const mat=new T.MeshBasicMaterial(),outer=new T.Mesh(new T.BoxGeometry(4,4,4),mat),inner=new T.Mesh(new T.SphereGeometry(1),mat);
 api.cutaway(outer,[0,0,-1],[0,0,1]);
 assert.notEqual(outer.material,mat);assert.equal(inner.material,mat);assert.equal(mat.clippingPlanes,null);
 assert.equal(outer.material.side,T.DoubleSide);assert.equal(mat.side,T.FrontSide);
 const plane=outer.material.clippingPlanes[0];
 assert.ok(plane.distanceToPoint(new T.Vector3(0,0,2))<0);
 assert.ok(plane.distanceToPoint(new T.Vector3(0,0,0))>0);
});
test('chapter timing holds previous state and does not start future events early',()=>{
 for(const count of [2,3,4,6])for(let i=0;i<count;i++){
  const a=i/count,b=(i+1)/count;
  assert.equal(api.chapter(a,i,count),0);
  assert.ok(Math.abs(api.chapter((a+b)/2,i,count)-.5)<1e-8);
  assert.equal(api.chapter(b,i,count),1);
  assert.equal(api.chapter(a-.01,i,count),0);
  assert.equal(api.chapter(b+.01,i,count),1);
 }
});
test('arbitrary event intervals remain reversible and clamped',()=>{
 for(const [p,expected] of [[0,0],[.25,0],[.5,.5],[.75,1],[1,1],[.25,0]])assert.equal(api.phase(p,.25,.75),expected);
});


test('coincident endpoints support collapsed and expanding solids and tubes',()=>{
 const a=[2,1,-3],b=[2,6,-3];
 for(const obj of [api.cylinder(a,a,.5,mat),api.hollowCylinder(a,a,1,.6,mat)]){
  assert.equal(obj.scale.y,0);
  for(const frac of [0,.2,.8,1,0]){
   const end=api.pointOn(a,b,frac);
   api.alignY(obj,a,end);obj.scale.y=5*frac;obj.updateMatrixWorld(true);
   near(obj.localToWorld(new T.Vector3(0,-.5,0)),a);
   near(obj.localToWorld(new T.Vector3(0,.5,0)),end.toArray());
  }
 }
});
test('zero length alignment retains previous orientation and nonfinite input still fails',()=>{
 const obj=new T.Group();
 api.alignY(obj,[0,0,0],[1,0,0]);const before=obj.quaternion.clone();
 api.alignY(obj,[1,1,1],[1,1,1]);assert.ok(obj.quaternion.equals(before));
 assert.throws(()=>api.cylinder([NaN,0,0],[1,0,0],1,mat),RangeError);
});
test('helper creation callback respects deliberate detachment and explicit parents',()=>{
 const registered=[],root=new T.Scene(),parent=new T.Group();root.add(parent);
 const a=spatialTools(T,{onCreate:o=>registered.push(o)});
 const orphan=a.cylinder([0,0,0],[0,2,0],1,mat);
 const child=a.hollowCylinder([0,0,0],[1,0,0],1,.5,mat);parent.add(child);
 const detached=a.segment([0,0,0],[1,1,1],{attach:false}).mount;
 for(const o of registered)if(!o.parent)root.add(o);
 assert.equal(orphan.parent,root);assert.equal(child.parent,parent);assert.equal(detached.parent,null);
});


test('transform track interpolates events, holds poses and reverses exactly',()=>{
 const o=new T.Group();o.position.set(-1,0,0);
 const apply=api.track(o,[{at:.2,position:[-1,0,0]},{at:.4,position:[3,2,0],rotation:[0,2*Math.PI,0]},{at:.6,position:[3,2,0]},{at:.8,scale:[1,2,1],visible:false}]);
 for(const [p,pos] of [[0,[-1,0,0]],[.1,[-1,0,0]],[.3,[1,1,0]],[.5,[3,2,0]],[1,[3,2,0]],[.3,[1,1,0]]]){apply(p);near(o.position,pos);}
 apply(.3);assert.ok(Math.abs(o.rotation.y-Math.PI)<1e-8);assert.equal(o.visible,true);
 apply(.7);assert.ok(Math.abs(o.scale.y-1.5)<1e-8);assert.equal(o.visible,true);
 apply(.9);assert.equal(o.visible,false);assert.equal(o.scale.y,2);
 apply(0);assert.equal(o.visible,true);assert.equal(o.scale.y,1);
});
test('camera-facing exposure affects only explicitly selected enclosure',()=>{
 const records=[],a=spatialTools(T,{onExpose:e=>records.push(e)});
 const outer=new T.Mesh(new T.BoxGeometry(5,5,5),mat),inner=new T.Mesh(new T.SphereGeometry(1),mat);
 a.expose(outer,[0,1,0]);assert.equal(records.length,1);
 assert.equal(outer.material.clippingPlanes[0],records[0].plane);
 assert.equal(inner.material,mat);assert.equal(mat.clippingPlanes,null);
 near(records[0].anchor,[0,1,0]);
 const plane=records[0].plane;plane.setFromNormalAndCoplanarPoint(new T.Vector3(1,0,0),records[0].anchor);
 assert.ok(plane.distanceToPoint(new T.Vector3(-1,1,0))<0);
});


test('paired scalar endpoints reproduce the archived failing geometry call',()=>{
 const a=-.5,b=1.2,len=b-a;
 for(const obj of [api.cylinder(a,b,.5,mat),api.hollowCylinder(a,b,.72,.7,mat)]){
  obj.updateMatrixWorld(true);
  near(obj.localToWorld(new T.Vector3(0,-len/2,0)),[0,a,0]);
  near(obj.localToWorld(new T.Vector3(0,len/2,0)),[0,b,0]);
 }
 const {mount,length}=api.segment(a,b);near(mount.position,[0,(a+b)/2,0]);assert.equal(length,len);
 near(api.pointOn(a,b,.5),[0,(a+b)/2,0]);
 assert.throws(()=>api.hollowCylinder(a,[0,b,0],.72,.7,mat),/finite/);
 assert.throws(()=>api.expose(new T.Mesh(),1),/finite/);
});

test('dynamic parametric surface uses stable valid grid topology, colors and seekable vertices',()=>{
 const {mesh,setSurface}=api.parametricSurface(4,3,mat,{vertexColors:true});
 const update=p=>setSurface((u,v)=>[2*u,v,p*u*v],(u,v)=>new T.Color(u,v,p));
 update(.25);
 const g=mesh.geometry,idx=Array.from(g.index.array),pos=Array.from(g.attributes.position.array),rgb=Array.from(g.attributes.color.array);
 assert.equal(g.attributes.position.count,20);assert.equal(idx.length,72);
 assert.ok(idx.every(i=>Number.isInteger(i)&&i>=0&&i<20));
 near(new T.Vector3().fromBufferAttribute(g.attributes.position,19),[2,1,.25]);
 assert.equal(g.boundingBox.max.z,.25);
 assert.equal(mesh.material.vertexColors,true);assert.equal(mat.vertexColors,false);
 update(.75);assert.equal(g.boundingBox.max.z,.75);
 update(.25);assert.deepEqual(Array.from(g.attributes.position.array),pos);assert.deepEqual(Array.from(g.attributes.color.array),rgb);assert.deepEqual(Array.from(g.index.array),idx);
 assert.throws(()=>api.parametricSurface(128,128,mat),/budget/);
 assert.throws(()=>setSurface(()=>[0,NaN,0]),/Finite/);
});

test('parametric surfaces honor native vertexColors and explicit overrides',()=>{
 const native=new T.MeshPhongMaterial({vertexColors:true,side:T.DoubleSide});
 const {mesh,setSurface}=api.parametricSurface(4,3,native);
 setSurface((u,v)=>[u,v,u*v],(u,v)=>new T.Color(u,.2,1-u));
 assert.equal(mesh.material.vertexColors,true);
 assert.ok(mesh.geometry.attributes.color);
 assert.equal(mesh.geometry.attributes.color.count,20);
 const p=api.parametricSurface(4,3,native,{vertexColors:false});
 assert.equal(p.mesh.material.vertexColors,false);
 assert.equal(native.vertexColors,true);
 assert.equal(p.mesh.geometry.attributes.color,undefined);
 assert.throws(()=>p.setSurface((u,v)=>[u,v,0],()=>new T.Color(1,0,0)),/vertexColors:true/);
});

test('solid vector glyph preserves exact displayed tail and tip across signed reversals',()=>{
 const {group,setEndpoints}=api.vectorGlyph(mat,{shaftRadius:.03,headRadius:.065,headFraction:.25});
 const [shaft,head]=group.children;
 for(const [a,b] of [[[1,2,3],[2,2,3]],[[1,2,3],[0,2,3]],[[1,2,3],[1,2.001,3]],[[1,2,3],[1,2,3]],[[1,2,3],[2,2,3]]]){
  setEndpoints(a,b);group.updateMatrixWorld(true);
  const length=new T.Vector3(...a).distanceTo(new T.Vector3(...b));
  assert.equal(group.visible,length>0);
  if(length===0)continue;
  near(shaft.localToWorld(new T.Vector3(0,-.5,0)),a);
  near(head.localToWorld(new T.Vector3(0,.5,0)),b);
  near(shaft.localToWorld(new T.Vector3(0,.5,0)),head.localToWorld(new T.Vector3(0,-.5,0)).toArray());
  assert.ok(Math.abs(shaft.scale.y+head.scale.y-length)<1e-10);
 }
 assert.throws(()=>setEndpoints([NaN,0,0],[1,0,0]),/Finite/);
 assert.throws(()=>api.vectorGlyph(mat,{shaftRadius:.1,headRadius:.05}),/dimensions/);
});

test('extrusion accepts native Shape and preserves a through-hole',()=>{
 const outline=new T.Shape();outline.moveTo(-2,-2);outline.lineTo(2,-2);outline.lineTo(2,2);outline.lineTo(-2,2);outline.closePath();
 const hole=new T.Path();hole.moveTo(-.5,-.5);hole.lineTo(-.5,.5);hole.lineTo(.5,.5);hole.lineTo(.5,-.5);hole.closePath();outline.holes.push(hole);
 const obj=api.extrude(outline,.2,mat);obj.updateMatrixWorld(true);
 assert.ok(obj.geometry.attributes.position.count>0);
 assert.equal(new T.Raycaster(new T.Vector3(0,0,1),new T.Vector3(0,0,-1)).intersectObject(obj).length,0);
 assert.ok(new T.Raycaster(new T.Vector3(1,0,1),new T.Vector3(0,0,-1)).intersectObject(obj).length>0);
 assert.throws(()=>api.extrude(outline,.2,mat,{holes:[]}),/native shape holes/);
});
test('native shape extrusion preserves bounded geometry contract',()=>{
 const s=new T.Shape();s.moveTo(0,0);for(let i=1;i<260;i++)s.lineTo(i,Math.sin(i));
 assert.throws(()=>api.extrude(s,1,mat),/budget/);
 assert.throws(()=>api.extrude(new T.Shape(),1,mat),/point count/);
 const valid=new T.Shape();valid.moveTo(0,0);valid.lineTo(1,0);valid.lineTo(1,1);valid.closePath();
 assert.throws(()=>api.extrude(valid,1,mat,{curveSegments:100}),/Segment count/);
});

test('periodic profile retains exact unit spacing for linear and circular mappings',()=>{
 const unit=[[0,0],[.25,1],[.75,1]];
 const line=api.repeatProfile(unit,8,(u,h)=>[u*.02,h*.005]);
 for(let i=0;i<7;i++)for(let j=0;j<3;j++){
  assert.ok(Math.abs(line[(i+1)*3+j][0]-line[i*3+j][0]-.02)<1e-12);
  assert.equal(line[(i+1)*3+j][1],line[i*3+j][1]);
 }
 const circle=api.repeatProfile(unit,12,(u,h)=>[(.04+.005*h)*Math.cos(u*Math.PI/6),(.04+.005*h)*Math.sin(u*Math.PI/6)]);
 assert.equal(circle.length,36);
 for(let i=0;i<12;i++){
  assert.ok(Math.abs(Math.hypot(...circle[3*i])-.04)<1e-12);
  assert.ok(Math.abs(Math.hypot(...circle[3*i+1])-.045)<1e-12);
  const a=circle[3*i],b=circle[3*((i+1)%12)];
  assert.ok(Math.abs(a[0]*b[0]+a[1]*b[1]-.04**2*Math.cos(Math.PI/6))<1e-12);
 }
 assert.throws(()=>api.repeatProfile(unit,100,(u,h)=>[u,h]),/budget/);
 assert.throws(()=>api.repeatProfile([[.75,0],[.25,0]],4,(u,h)=>[u,h]),/ordered/);
 assert.throws(()=>api.repeatProfile(unit,4,()=>[NaN,0]),/Finite/);
});

test('physical distance profile preserves feature widths across metre and millimetre scales',()=>{
 for(const pitch of [.02,20]){
  const width=pitch*.5,height=pitch*.2;
  const pattern=[[0,0],[0,height],[width,height],[width,0]];
  const points=api.repeatProfileDistance(pattern,6,pitch,(s,h)=>[s,h]);
  for(let i=0;i<6;i++){
   const a=points[i*4+1],b=points[i*4+2];
   assert.ok(Math.abs(b[0]-a[0]-width)<1e-12);
   assert.equal(a[1],height);assert.equal(b[1],height);
  }
  const normalized=api.repeatProfile(pattern.map(([s,h])=>[s/pitch,h]),6,(u,h)=>[u*pitch,h]);
  assert.deepEqual(points,normalized);
  const outline=points.concat([[6*pitch,0],[6*pitch,-height],[0,-height]]);
  const mesh=api.extrude(outline,height,mat);mesh.geometry.computeBoundingBox();
  assert.ok(Math.abs(mesh.geometry.boundingBox.max.y-height)<Math.max(1e-8,pitch*1e-7));
  assert.ok(Math.abs(mesh.geometry.boundingBox.min.y+height)<Math.max(1e-8,pitch*1e-7));
 }
 assert.throws(()=>api.repeatProfileDistance([[0,0],[.02,.005]],4,.02,(s,h)=>[s,h]),/distances/);
 assert.throws(()=>api.repeatProfileDistance([[0,0],[.01,.005]],4,0,(s,h)=>[s,h]),/Positive/);
});

test('persistent multi-segment solid paths retain exact endpoints in nested coordinates',()=>{
 const host=new T.Group();host.position.set(2,-3,.8);host.rotation.set(.2,.4,-.7);host.scale.setScalar(2);
 const path=api.solidPath([[0,0,0],[1,2,3],[2,0,4]],.015,mat,{attach:false,name:'moving-path'});
 host.add(path.group);
 const meshes=path.group.children.slice(),geometry=meshes[0].geometry;
 for(let i=0;i<=80;i++){
  const p=i/80,points=[[0,p,0],[1-p,2,3*p],[2,0,4-p]];
  path.setPoints(points);host.updateMatrixWorld(true);
  for(let j=0;j<2;j++){
   assert.equal(path.group.children[j],meshes[j]);assert.equal(meshes[j].geometry,geometry);
   near(meshes[j].localToWorld(new T.Vector3(0,-.5,0)),path.group.localToWorld(new T.Vector3(...points[j])).toArray());
   near(meshes[j].localToWorld(new T.Vector3(0,.5,0)),path.group.localToWorld(new T.Vector3(...points[j+1])).toArray());
  }
 }
 path.setPoints([[0,0,0],[0,0,0],[1,0,0]]);
 assert.equal(meshes[0].visible,false);assert.equal(meshes[1].visible,true);
 path.setPoints([[2,0,0],[1,0,0],[0,0,0]]);
 assert.equal(meshes[0].visible,true);
 assert.throws(()=>path.setPoints([[0,0,0],[1,0,0]]),/point count/);
 assert.throws(()=>api.solidPath([[0,0,0],[NaN,0,0]],.01,mat),/Finite/);
 assert.throws(()=>api.vectorGlyph(0xff0000),/explicit finite radii/);
});

test('scientific labels require component anchors and preserve explicit names',()=>{
 const scene=new T.Scene(),mesh=new T.Mesh(new T.BoxGeometry(1,1,1),mat),group=new T.Group();scene.add(mesh,group);
 assert.equal(scientificLabelAnchor('Lens',mesh,null,scene),mesh);
 assert.equal(mesh.name,'Lens');
 assert.equal(scientificLabelAnchor('Other text',mesh,null,scene),mesh);
 assert.equal(mesh.name,'Lens');
 assert.equal(scientificLabelAnchor('Moving component',group,null,scene),group);
 for(const bad of [null,scene,new T.Sprite(),[0,0,0]])assert.throws(()=>scientificLabelAnchor('invalid',bad,null,scene),/actual Mesh or component Group/);
});
test('scientific label layout retains readable height and aspect without legacy world scaling',()=>{
 for(const measured of [10,30,150,400,490,700]){
  const s=scientificLabelLayout(measured);
  assert.ok(s.w>=64&&s.w<=184&&s.h>=14&&s.h<=24);
  assert.ok(Math.abs(s.w/s.h-s.crop/64)<1e-12);
  assert.ok(Math.abs(s.repeat+2*s.offset-1)<1e-12);
 }
 assert.throws(()=>scientificLabelLayout(NaN),/Finite/);
});

import {scientificLabelFitFactor,fitPhysicalDistance} from '../app/static/studio3d-inspection.mjs';
test('scientific label framing reserves actual label width without changing legacy framing',()=>{
 assert.equal(scientificLabelFitFactor(800,[]),1);
 const narrow=scientificLabelFitFactor(800,[64,76]),wide=scientificLabelFitFactor(800,[184]);
 assert.ok(narrow>1&&narrow<wide&&wide<=1.85+1e-12);
 assert.ok(Math.abs(scientificLabelFitFactor(200,[184])-1.85)<1e-12);
 assert.throws(()=>scientificLabelFitFactor(0,[64]),/Invalid/);
 const box=new T.Box3(new T.Vector3(-1,-.2,-.1),new T.Vector3(1,.2,.1)),center=box.getCenter(new T.Vector3()),dir=new T.Vector3(0,0,1);
 const plain=fitPhysicalDistance(T,box,center,dir,45,1.5,false);
 const adapted=fitPhysicalDistance(T,box,center,dir,45,1.5,narrow);
 const legacy=fitPhysicalDistance(T,box,center,dir,45,1.5,true);
 assert.ok(plain<adapted&&adapted<legacy);
});
