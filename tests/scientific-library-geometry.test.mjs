import test from 'node:test';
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
