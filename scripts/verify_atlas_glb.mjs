import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {GLTFLoader} from '../frontend3d/node_modules/three/examples/jsm/loaders/GLTFLoader.js';
const root=process.argv[2],atlas=JSON.parse(fs.readFileSync(path.join(root,'atlas-report.json'),'utf8'));
const result={};
for(const [name,row] of Object.entries(atlas.cases)){
 if(!row.meshes.length)continue;
 const raw=fs.readFileSync(path.join(root,row.mesh_package.file));
 assert.equal(createHash('sha256').update(raw).digest('hex'),row.mesh_package.sha256);
 const gltf=await new GLTFLoader().parseAsync(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength),'');
 let count=0,triangles=0,maxError=0;
 gltf.scene.traverse(o=>{
   if(!o.isMesh)return;
   const original=row.meshes.find(m=>m.concept_id===o.userData.concept_id);
   assert.ok(original,'Missing source identity');
   const g=o.geometry;g.computeBoundingBox();
   assert.equal(g.attributes.position.count,original.vertices);
   assert.equal(g.index.count/3,original.triangles);
   const actual=[g.boundingBox.min.toArray(),g.boundingBox.max.toArray()];
   for(let i=0;i<2;i++)for(let k=0;k<3;k++)maxError=Math.max(maxError,Math.abs(actual[i][k]-original.bbox[i][k]));
   count++;triangles+=g.index.count/3;
 });
 assert.equal(count,row.meshes.length);assert.ok(maxError<1e-6);
 assert.equal(triangles,row.mesh_package.triangle_count);
 result[name]={mesh_count:count,triangles,bytes:raw.length,max_bbox_error:maxError};
}
assert.ok(Object.keys(result).length>0);
fs.writeFileSync(path.join(root,'three-loader-report.json'),JSON.stringify({cases:result,scope:'Independent Three.js GLB parsing; not live lesson or physiological simulation'},null,2));
console.log(JSON.stringify(result));
