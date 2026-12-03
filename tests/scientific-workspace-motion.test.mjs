import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {buildWorkspaceMotion} from '../app/static/scientific-workspace-motion.mjs';
test('interpolated tracks drive transforms and shared endpoints deterministically',()=>{
 const parts={driver:new T.Group(),rod:new T.Group()};
 const x=Array.from({length:81},(_,i)=>i/80);
 const m=buildWorkspaceMotion(T,parts,{tracks:{x},bindings:[{component_id:'driver',property:'position.x',value:{track:'x',scale:2},provenance:'computed_track'},{component_id:'rod',property:'align_y',start:[{track:'x',scale:2},0,0],end:[{track:'x',scale:2},2,0],reference_length:2,provenance:'computed_track'}]});
 for(const p of [0,.25,1,.25,0]){const r=m.update(p);assert.equal(parts.driver.position.x,2*p);assert.equal(parts.rod.position.x,2*p);assert.equal(parts.rod.position.y,1);assert.equal(r.applied.length,2);}
});
test('schematic interpolation remains separate',()=>{
 const parts={x:new T.Group()};
 const m=buildWorkspaceMotion(T,parts,{bindings:[{component_id:'x',property:'position.y',value:{frames:[[0,0],[1,4]]},provenance:'schematic'}]});
 assert.equal(m.update(.5).applied[0].provenance,'schematic');assert.equal(parts.x.position.y,2);
});
