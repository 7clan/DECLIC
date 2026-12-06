import test from 'node:test';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {spatialTools} from '../app/static/studio3d-spatial.mjs';
test('generic geometry tools construct real meshes',()=>{
 const scene=new T.Scene(),api=spatialTools(T,{onCreate:o=>scene.add(o)}),m=new T.MeshStandardMaterial();
 const shapes=[api.revolve([[0,0],[1,0],[.5,2],[0,2]],m),api.sweep([[0,0,0],[1,1,0],[2,1,1]],.1,m),api.extrude([[0,0],[2,0],[2,2],[0,2]],.5,m,{holes:[[[.5,.5],[.5,1],[1,1],[1,.5]]]}),api.indexedMesh([[0,0,0],[1,0,0],[0,1,0]],[[0,1,2]],m)];
 for(const x of shapes){assert.ok(x.isMesh);x.geometry.computeBoundingBox();assert.ok(!x.geometry.boundingBox.isEmpty());assert.ok(x.geometry.attributes.position.count>=3)}
 assert.equal(scene.children.length,4);
 assert.throws(()=>api.revolve([[-1,0],[1,1]],m),/Negative radius/);
 assert.throws(()=>api.indexedMesh([[0,0,0],[1,0,0],[0,1,0]],[[0,1,3]],m),/Triangle indices/);
});

test('native vector geometry matches numeric tuple geometry exactly',()=>{
 const api=spatialTools(T),m=new T.MeshStandardMaterial();
 const path=[[0,0,0],[0,-3,0]],profile=[[0,0],[1,0],[.5,2],[0,2]],outline=[[0,0],[2,0],[2,2],[0,2]],hole=[[.5,.5],[.5,1],[1,1],[1,.5]];
 const cases=[
  [api.sweep(path,.03,m),api.sweep(path.map(p=>new T.Vector3(...p)),.03,m)],
  [api.revolve(profile,m),api.revolve(profile.map(p=>new T.Vector2(...p)),m)],
  [api.extrude(outline,.5,m,{holes:[hole]}),api.extrude(outline.map(p=>new T.Vector2(...p)),.5,m,{holes:[hole.map(p=>new T.Vector2(...p))]})],
  [api.indexedMesh([[0,0,0],[1,0,0],[0,1,0]],[[0,1,2]],m),api.indexedMesh([new T.Vector3(),new T.Vector3(1,0,0),new T.Vector3(0,1,0)],[[0,1,2]],m)]
 ];
 for(const [a,b] of cases){
  assert.deepEqual(a.geometry.attributes.position.array,b.geometry.attributes.position.array);
  assert.deepEqual(a.geometry.index?.array,b.geometry.index?.array);
  a.geometry.computeBoundingBox();b.geometry.computeBoundingBox();
  assert.deepEqual(a.geometry.boundingBox,b.geometry.boundingBox);
 }
});
test('wrong dimensions and nonfinite coordinates remain invalid',()=>{
 const api=spatialTools(T),m=new T.MeshStandardMaterial();
 assert.throws(()=>api.sweep([new T.Vector2(0,0),new T.Vector2(1,0)],.1,m),/Point dimension at index 0/);
 assert.throws(()=>api.revolve([new T.Vector3(0,0,0),new T.Vector3(1,0,0)],m),/Point dimension/);
 assert.throws(()=>api.sweep([[0,0,0],[1,2]],.1,m),/Point dimension at index 1/);
 assert.throws(()=>api.sweep([new T.Vector3(),new T.Vector3(Infinity,0,0)],.1,m),/Finite bounded/);
 assert.throws(()=>api.indexedMesh([[0,0,0],[1,0,0],[0,1,0]],[new T.Vector3(0,1,2)],m),/Point dimension/);
});

test('master geometry registry examples execute unchanged in real Three.js',()=>{
 const registry=JSON.parse(readFileSync(new URL('../app/library_geometry_contracts.json',import.meta.url),'utf8'));
 assert.equal(registry.version,1);
 assert.equal(new Set(registry.operations.map(r=>r.id)).size,registry.operations.length);
 for(const r of registry.operations){
  const group=new T.Group(),a=spatialTools(T,{onCreate:o=>{if(!o.parent)group.add(o)}});
  assert.equal(typeof a[r.id],'function',r.id);
  new Function('THREE','group','api','m','"use strict";\n'+r.example)(T,group,a,new T.MeshStandardMaterial({color:0x4488cc}));
  group.updateMatrixWorld(true);
  assert.ok(!new T.Box3().setFromObject(group).isEmpty(),r.id);
  group.traverse(o=>{if(o.isMesh)assert.ok(o.material?.isMaterial,r.id)});
 }
});
test('all material-taking helpers accept exact color forms without changing mesh geometry',()=>{
 const a=spatialTools(T),color=0xcbd5e1,material=new T.MeshStandardMaterial({color});
 const constructors=[
 m=>a.extrude([[0,-.3],[0,.3],[3.5,.4],[3.5,-.4]],.3,m),
 m=>a.sweep([new T.Vector3(0,0,0),new T.Vector3(1.5,.8,0),new T.Vector3(3,0,0)],.25,m),
 m=>a.revolve([[0,0],[1,0],[1,1],[0,1]],m),
 m=>a.indexedMesh([[0,0,0],[1,0,0],[0,1,0]],[[0,1,2]],m),
 m=>a.cylinder([0,0,0],[0,2,0],.2,m),
 m=>a.hollowCylinder([0,0,0],[0,2,0],.3,.2,m)
 ];
 for(const f of constructors){
  const baseline=f(material);assert.equal(baseline.material,material);
  for(const c of [color,'#cbd5e1',new T.Color(color)]){
   const obj=f(c);
   assert.ok(obj.material.isMeshStandardMaterial);assert.equal(obj.material.color.getHex(),color);
   assert.deepEqual(obj.geometry.attributes.position.array,baseline.geometry.attributes.position.array);
   assert.deepEqual(obj.geometry.index?.array,baseline.geometry.index?.array);
   a.cutaway(obj,[0,0,1]);assert.ok(obj.material.clippingPlanes.length);
  }
  assert.equal(f('red').material.color.getHex(),0xff0000);
  for(const invalid of [undefined,null,'not-a-color','#abcxyz',-1,0x1000000,{color},[],[material,'red']])assert.throws(()=>f(invalid),/Material or explicit RGB color/);
 }
});

test('variableSweep constructs exact sampled ring centers and continuous open surface',()=>{
 const api=spatialTools(T),p=[[0,0,0],[0,1,0],[1,2,0]],r=[[.1,.2],[.3,.4],[.1,.1]],sides=16;
 const mesh=api.variableSweep(p,r,'#aabbcc',{radialSegments:sides});
 const pos=mesh.geometry.getAttribute('position');assert.equal(pos.count,48);assert.equal(mesh.geometry.index.count,192);
 for(let i=0;i<p.length;i++){
  const center=new T.Vector3();for(let j=0;j<sides;j++)center.add(new T.Vector3().fromBufferAttribute(pos,i*sides+j));center.divideScalar(sides);
  assert.ok(center.distanceTo(new T.Vector3(...p[i]))<1e-6);
 }
 assert.throws(()=>api.variableSweep([[0,0,0],[0,0,0]],[[.1,.1],[.1,.1]],'#aabbcc'),/Duplicate/);
});

test('variableSweep explicitly controls open versus closed boundaries',()=>{
 const api=spatialTools(T),p=[[0,0,0],[0,1,0],[.5,2,0]],r=[[.15,.2],[.35,.25],[.12,.1]];
 for(const [caps,expected] of [['none',32],['start',16],['end',16],['both',0]]){
  const mesh=api.variableSweep(p,r,'#aaaaaa',{radialSegments:16,caps}),idx=mesh.geometry.index.array,edges=new Map();
  for(let i=0;i<idx.length;i+=3){const tri=[idx[i],idx[i+1],idx[i+2]];for(let k=0;k<3;k++){
   const key=[tri[k],tri[(k+1)%3]].sort((a,b)=>a-b).join(':');
   edges.set(key,(edges.get(key)||0)+1);
  }}
  assert.equal([...edges.values()].filter(n=>n===1).length,expected);
  assert.ok([...edges.values()].every(n=>n===1||n===2));
 }
});

test('variableSweep smooths intermediate rings while preserving every explicit section',()=>{
 const api=spatialTools(T),p=[[0,0,0],[0,1,0],[1,2,0]],r=[[.15,.2],[.35,.25],[.12,.1]],s=16;
 const m=api.variableSweep(p,r,'#aaaaaa',{radialSegments:s,subdivisions:4});
 const a=m.geometry.attributes.position;assert.equal(a.count,9*s);
 for(let i=0;i<3;i++){
  const c=new T.Vector3();for(let j=0;j<s;j++)c.add(new T.Vector3().fromBufferAttribute(a,i*4*s+j));
  assert.ok(c.divideScalar(s).distanceTo(new T.Vector3(...p[i]))<1e-6);
 }
});


test('subdivision preserves entire original asymmetric section rings including orientation',()=>{
 const api=spatialTools(T),p=[[0,0,0],[1,1,0],[2,1,2],[2,3,3]],r=[[.14,.3],[.35,.17],[.12,.24],[.4,.11]],s=16;
 const original=api.variableSweep(p,r,'#aaaaaa',{radialSegments:s}).geometry.attributes.position;
 const refined=api.variableSweep(p,r,'#aaaaaa',{radialSegments:s,subdivisions:5}).geometry.attributes.position;
 for(let i=0;i<p.length;i++)for(let j=0;j<s;j++){
  const a=new T.Vector3().fromBufferAttribute(original,i*s+j),b=new T.Vector3().fromBufferAttribute(refined,i*5*s+j);
  assert.ok(a.distanceTo(b)<1e-6,'Source ring vertex moved during subdivision');
 }
});
