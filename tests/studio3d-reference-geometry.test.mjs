import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from '../frontend3d/node_modules/three/build/three.module.js';
import {referenceLibrary} from '../app/static/studio3d-reference-geometry.mjs';
const source={id:'part',positions:[0,0,0,1,0,0,0,1,0],indices:[0,1,2]};
test('reference clones retain source topology and expose measured deformation',()=>{
 const lib=referenceLibrary(THREE,[source]);const a=lib.geometry('part'),b=lib.geometry('part');
 assert.deepEqual(lib.inspect(a),{id:'part',topology_preserved:true,max_vertex_displacement:0});
 a.attributes.position.setXYZ(0,0,0,.25);assert.equal(lib.inspect(a).max_vertex_displacement,.25);
 assert.equal(lib.inspect(b).max_vertex_displacement,0);assert.equal(source.positions[2],0);
 a.index.array[0]=2;assert.equal(lib.inspect(a).topology_preserved,false);
 assert.throws(()=>lib.geometry('not-a-source'),/Unknown exact source ID/);
});
test('invalid reference data fails rather than fabricating a mesh',()=>{
 assert.throws(()=>referenceLibrary(THREE,[{...source,indices:[0,1,3]}]),/indices/);
 assert.throws(()=>referenceLibrary(THREE,[{...source,positions:[0,0,NaN,1,0,0,0,1,0]}]),/positions/);
 assert.throws(()=>referenceLibrary(THREE,[source,source]),/ID/);
});
test('existing callers need not provide references',()=>{
 const lib=referenceLibrary(THREE);assert.equal(lib.inspect(new THREE.BoxGeometry()),null);
});
test('optional volume reuses sampled source envelope, maps from rest, and seeks without accumulated deformation',()=>{
 const row={...source,fillLevels:[
  {fraction:0,positions:[],indices:[]},
  {fraction:.5,positions:[0,0,0,.5,0,0,0,.5,0],indices:[0,1,2]},
  {fraction:1,positions:[0,0,0,1,0,0,0,1,0],indices:[0,1,2]}
 ]};
 const lib=referenceLibrary(THREE,[row]);
 const v=lib.fill('part',new THREE.MeshBasicMaterial());
 assert.equal(v.setFraction(0),0);assert.equal(v.mesh.visible,false);
 assert.equal(v.setFraction(.48,(x,y,z)=>[x*2,y,z]),.5);
 assert.equal(v.mesh.geometry.attributes.position.getX(1),1);
 assert.deepEqual(lib.inspectFill(v.mesh),{id:'part',fraction:.5,mapped:true});
 v.setFraction(.5,(x,y,z)=>[x*2,y,z]);assert.equal(v.mesh.geometry.attributes.position.getX(1),1);
 v.setFraction(.5);assert.equal(v.mesh.geometry.attributes.position.getX(1),.5);
 v.setFraction(1);assert.equal(v.mesh.geometry.attributes.position.getX(1),1);
 v.setFraction(0);assert.equal(v.mesh.visible,false);
 assert.equal(row.fillLevels[1].positions[3],.5);
 assert.throws(()=>v.setFraction(1.1),/Invalid volume/);
 assert.throws(()=>lib.fill('missing',new THREE.MeshBasicMaterial()),/No eligible/);
});
test('invalid volume samples are rejected',()=>{
 assert.throws(()=>referenceLibrary(THREE,[{...source,fillLevels:[{fraction:0,positions:[],indices:[]},{fraction:1,positions:[0,0,0,1,0,0,0,1,0],indices:[0,1,3]}]}]),/Invalid volume geometry/);
});
