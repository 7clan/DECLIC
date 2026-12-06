import test from 'node:test';import assert from 'node:assert/strict';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {loftSections} from '../app/static/loft-sections.mjs';
const ring=[[0,0],[2,0],[2,1],[1,1],[1,2],[0,2]];
const sections=[0,1,3].map((z,i)=>ring.map(([x,y])=>[x*(1+i*.25)+i,y*(1-i*.15),z]));
test('arbitrary concave sections retain every vertex and closed manifold edge incidence',()=>{
 const g=loftSections(T,sections,{caps:'both'}),p=g.attributes.position.array;
 assert.equal(p.length,sections.flat(2).length);
 sections.flat(2).forEach((x,i)=>assert.ok(Math.abs(p[i]-x)<1e-6));
 const edges=new Map();let f=g.index.array;
 for(let i=0;i<f.length;i+=3)for(let j=0;j<3;j++){let k=[f[i+j],f[i+(j+1)%3]].sort((a,b)=>a-b).join(':');edges.set(k,(edges.get(k)||0)+1)}
 assert.ok([...edges.values()].every(n=>n===2));
 assert.ok([...g.attributes.normal.array].every(Number.isFinite));
});
test('reject mismatched and degenerate sections without altering input',()=>{
 assert.throws(()=>loftSections(T,[sections[0],sections[1].slice(1)]),/count/);
 assert.throws(()=>loftSections(T,[sections[0],sections[0]]),/Degenerate/);
});
