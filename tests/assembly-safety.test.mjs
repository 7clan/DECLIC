import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {assembleGraph} from '../app/static/studio3d-graph.mjs';
import {spatialTools} from '../app/static/studio3d-spatial.mjs';
const shape={kind:'box',size:[1,1,1],color:'#778899',opacity:1,offset:[0,0,0],rotation:[0,0,0]};
const part=(id,parent_id,local_offset)=>({id,parent_id,local_offset,rotation:[0,0,0],attachment:null,physical:true,label:'',expose:false,module_code:'',shapes:[shape]});
const a={id:'left',component_id:'root',local_point:[0,1,0]},b={id:'right',component_id:'child',local_point:[0,0,0]};
const invariants=[{kind:'fixed_pose',component_id:'root',evidence:'Controlled fixed root'},{kind:'coincident_anchors',a,b,evidence:'Controlled joint at the same point'}];
function run(motion,checks=invariants,parts=[part('root',null,[0,0,0]),part('child','root',[0,1,0])]){
 const api={...spatialTools(T),bounds:()=>{},label:()=>{}};
 const g=assembleGraph(T,new T.Scene(),api,{parts,motion_code:motion,motion_preflight:{phase_count:81,invariants:checks}});
 return g.inspect().motion_preflight;
}
test('all 81 phases preserve explicit joint and fixed root',()=>{
 const r=run('parts.child.rotation.z=p;');
 assert.equal(r.status,'measured_declared_checks_pass');assert.equal(r.phases,81);assert.ok(r.checks.every(c=>c.observations===81&&c.violations===0));
});
test('detect separation between explicit anchors and inherited motion of fixed child',()=>{
 const r=run('parts.child.position.x=p;');
 assert.equal(r.status,'violated');assert.equal(r.checks[0].violations,0);assert.equal(r.checks[1].violations,80);
 const fixed=run('parts.root.rotation.z=p;',[{kind:'fixed_pose',component_id:'child',evidence:'Controlled fixed child'}]);
 assert.equal(fixed.status,'violated');assert.equal(fixed.checks[0].violations,80);
});
test('unrelated moving geometry is not falsely called a physical joint',()=>{
 const r=run('parts.child.position.x=p;',[]);
 assert.equal(r.status,'measured_no_source_invariants');assert.equal(r.phases,81);assert.equal(r.checks.length,0);
});
test('constant distance detects nonrigid change even when root is fixed',()=>{
 const r=run('parts.child.position.y=1+p;',[{kind:'constant_anchor_distance',a:{...a,local_point:[0,0,0]},b,evidence:'Controlled rigid span'}]);
 assert.equal(r.status,'violated');assert.equal(r.checks[0].violations,80);
});
