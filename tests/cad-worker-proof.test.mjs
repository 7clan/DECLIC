import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {assembleGraph} from '../app/static/studio3d-graph.mjs';
import {spatialTools} from '../app/static/studio3d-spatial.mjs';
test('actual compiled CAD passes through DÉCLIC scene assembly and preserves a through-hole',()=>{
 const d=JSON.parse(fs.readFileSync('cad-tree-proof/worker-graph.json','utf8'));
 const scene=new T.Scene(),api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 const a=assembleGraph(T,scene,api,d.graph);scene.updateMatrixWorld(true);
 const mesh=[];a.parts.perforated_solid.traverse(o=>{if(o.isMesh)mesh.push(o)});
 assert.equal(mesh.length,1);
 const ray=new T.Raycaster(new T.Vector3(0,5,0),new T.Vector3(0,-1,0));
 assert.equal(ray.intersectObjects(mesh,false).length,0);
 ray.set(new T.Vector3(1.5,5,0),new T.Vector3(0,-1,0));
 assert.ok(ray.intersectObjects(mesh,false).length>0);
 const p=mesh[0].geometry.attributes.position,ix=mesh[0].geometry.index;let vol=0;
 for(let i=0;i<ix.count;i+=3){
  const [u,v,w]=[0,1,2].map(j=>new T.Vector3().fromBufferAttribute(p,ix.getX(i+j)));
  vol+=u.dot(v.cross(w))/6;
 }
 assert.ok(Math.abs(Math.abs(vol)-30)<1e-6);
 const report={scope:'actual Three.js scene assembly; controlled CAD fixture, not fresh PDF or browser screenshot',mesh_count:mesh.length,triangles:ix.count/3,mesh_volume:Math.abs(vol),center_ray_intersections:0,off_center_ray_intersections:ray.intersectObjects(mesh,false).length,scientific_certification:false};
 fs.writeFileSync('cad-tree-proof/worker-mesh-receipt.json',JSON.stringify(report,null,2));
});
