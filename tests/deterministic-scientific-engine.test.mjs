import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {assembleGraph} from '../app/static/studio3d-graph.mjs';
import {spatialTools} from '../app/static/studio3d-spatial.mjs';
const root='deterministic-proof/';
const report={};
function load(name){
 const r=JSON.parse(fs.readFileSync(root+name+'.json','utf8'));
 const code=r.lesson.world_code, data=JSON.parse(code.slice('return api.assembleGraph('.length,-2));
 assert.equal(data.motion_code,'');assert.ok(data.behavior);
 return assembleGraph(T,new T.Scene(),{...spatialTools(T),bounds:()=>{},label:()=>{}},data);
}
const near=(a,b)=>a.distanceTo(b)<1e-6;
function world(obj,v){obj.updateWorldMatrix(true,false);return obj.localToWorld(new T.Vector3(...v))}
test('hinge endpoint continuity independently checked over 81 phases',()=>{
 const g=load('hinge_chain');
 for(let i=0;i<=80;i++){
   g.update(i/80);let a=g.parts.member,b=g.parts.second,c=g.parts.tip;
   assert.ok(near(world(a,[0,1.4,0]),world(b,[0,0,0])));
   assert.ok(near(world(b,[0,1,0]),world(c,[0,0,0])));
   assert.ok(Math.abs(world(a,[0,1.4,0]).distanceTo(world(a,[0,0,0]))-1.4)<1e-6);
 }
 report.hinge_chain={phases:81,checks:243};
});
test('transport stays on independent piecewise path; passage fixed',()=>{
 const g=load('transport'),p=[[0,0,0],[.6,.1,0],[1.1,.65,0],[1.7,.8,0]].map(x=>new T.Vector3(...x));
 for(let i=0;i<=80;i++){
   g.update(i/80);const x=world(g.parts.marker,[0,0,0]);
   const d=Math.min(...p.slice(1).map((b,j)=>new T.Line3(p[j],b).closestPointToPoint(x,true,new T.Vector3()).distanceTo(x)));
   assert.ok(d<1e-6,'marker off path '+i+' '+d);
   assert.ok(near(world(g.parts.passage,[0,0,0]),p[0]));
 }
 report.transport={phases:81,checks:162};
});
test('deformation preserves fixed pivot',()=>{
 const g=load('deformation');
 for(let i=0;i<=80;i++){
   g.update(i/80);const m=g.parts.elastic;
   assert.ok(near(world(m,[0,0,0]),new T.Vector3(0,.1,0)));
   const f=i<=40?1-.4*i/40:.6+.4*(i-40)/40;
   assert.ok(Math.abs(m.scale.y-f)<1e-6);
 }
 report.deformation={phases:81,checks:162};
});
test('typed irregular profiles construct actual geometry and preserve rotor pivot',()=>{
 const g=load('profile_rotor'),m=g.parts.axial;
 let count=0,vertices=0;m.traverse(o=>{if(o.isMesh){count++;vertices+=o.geometry.getAttribute('position').count}});
 assert.ok(count>=2 && vertices>20);
 for(let i=0;i<=80;i++){
   g.update(i/80);assert.ok(near(world(m,[0,0,0]),new T.Vector3(0,.1,0)));
 }
 report.profile_rotor={phases:81,checks:81,mesh_count:count,vertices};
});
test.after(()=>fs.writeFileSync(root+'independent-contract-report.json',JSON.stringify(report,null,2)));
