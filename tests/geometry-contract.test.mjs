import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {assembleGraph,bounds} from '../app/static/studio3d-graph.mjs';
import {spatialTools} from '../app/static/studio3d-spatial.mjs';
const parts=[
 {kind:'ellipsoid',radii:[1,2,3]},
 {kind:'taperedCylinder',top_radius:.4,bottom_radius:.8,height:2},
 {kind:'capsule',radius:.5,length:2},
 {kind:'revolvedProfile',profile:[[0,-1],[1,-1],[.7,1],[0,1]]},
 {kind:'extrudedProfile',profile:[[0,0],[2,0],[2,2],[0,2]],depth:.3,holes:[[[.5,.5],[.5,1],[1,1],[1,.5]]]},
 {kind:'variableSweep',points:[[0,0,0],[0,1,0],[1,2,0]],radii:[[1,.5],[.5,.4],[.2,.2]],caps:'both',subdivisions:2},
 {kind:'indexedSurface',vertices:[[0,0,0],[1,0,0],[0,1,0]],triangles:[[0,1,2]]}
];
test('seven richer geometry types construct real finite meshes without generated code',()=>{
 const scene=new T.Scene(),api={...spatialTools(T),label:()=>{},bounds:()=>{}};
 const data=parts.map((s,i)=>({id:'p'+i,parent_id:null,local_offset:[i*5,0,0],rotation:[0,0,0],attachment:null,physical:true,label:'',expose:false,module_code:'',shapes:[{color:'#99aabb',opacity:1,offset:[0,0,0],rotation:[0,0,0],...s}]}));
 const a=assembleGraph(T,scene,api,{parts:data,motion_code:''});
 const b=a.inspect();assert.equal(b.inventory.length,7);
 assert.ok(b.inventory.every(x=>x.meshes===1));
 for(const r of b.rest_frames)assert.ok([...r.local_bounds.min,...r.local_bounds.max].every(Number.isFinite));
 assert.deepEqual(b.rest_frames[0].local_bounds.min,[-1,-2,-3]);
 assert.deepEqual(b.rest_frames[0].local_bounds.max,[1,2,3]);
 const h=b.rest_frames[1].local_bounds;assert.ok(Math.abs(h.max[1]-h.min[1]-2)<1e-7);
 const ext=b.rest_frames[4].local_bounds;assert.ok(Math.abs(ext.max[2]-ext.min[2]-.3)<1e-6);
 assert.ok(b.geometry_capabilities.find(x=>x.id==='p5').calls.variableSweep===1);
 for(let i=0;i<=80;i++){a.update(i/80);assert.deepEqual(a.inspect().rest_frames,b.rest_frames);}
});
