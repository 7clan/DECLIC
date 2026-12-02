import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import * as T from '../frontend3d/node_modules/three/build/three.module.js';
import {buildBehavior} from '../app/static/physical-behavior-runtime.mjs';
const fixtures=JSON.parse(readFileSync('mechanism-compiler-fixtures.json','utf8'));
const near=(a,b,t=1e-7)=>assert.ok(Math.abs(a-b)<t,`${a} != ${b}`);
function instantiate(k){
 const f=fixtures[k],parts=Object.fromEntries(f.frames.map(row=>{
  const o=new T.Group(),m=new T.Matrix4().fromArray(row.matrix_world);m.decompose(o.position,o.quaternion,o.scale);
  return [row.id,o];
 }));
 return {parts,data:f.ir,r:buildBehavior(T,parts,f.ir)};
}
for(const k of ['slider','fourbar','articulated'])test('25 compiler-to-runtime '+k+' closes real joints across 81 phases',()=>{
 const {parts,data,r}=instantiate(k);
 const bridges=data.constraints.filter(c=>c.type==='two_anchor_connection'),joints=data.constraints.filter(c=>c.type==='fixed_distance');
 for(let i=0;i<=80;i++){
  const f=r.update(i/80);
  for(const g of data.coupled_groups){assert.equal(f.coupled_groups[g.id].status,'solved',JSON.stringify(f.coupled_groups[g.id]));assert.ok(f.coupled_groups[g.id].max_pose_residual<1e-7);}
  for(const c of bridges){near(f.measurements[c.id].joint_separation_a,0);near(f.measurements[c.id].joint_separation_b,0);}
  for(const c of joints)near(f.measurements[c.id].joint_separation,0);
 }
 if(k==='slider'){
  const frames=r.causalAudit(0,81).frames;assert.equal(frames.length,81);
  for(let s=0;s<4;s++)for(let i=s*20;i<(s+1)*20;i++){const delta=frames[i+1].anchor_positions.tip[1]-frames[i].anchor_positions.tip[1];assert.ok((s%2===0?-delta:delta)>=-1e-8);}
  near(frames.at(-1).measurements.rotate.commanded_angle_rad-frames[0].measurements.rotate.commanded_angle_rad,4*Math.PI);
 }
});
test('25 compiler-to-runtime civil exact source ratios and elastic joint closure',()=>{
 const {r}=instantiate('civil');
 for(let i=0;i<=80;i++){
  const f=r.update(i/80);
  for(let j=0;j<3;j++){near(f.measurements['stretch_'+j].actual_link_length,1+[1,4,7][j]*i/800);near(f.measurements['stretch_'+j].joint_separation_b,0);}
 }
});
test('25 compiler-to-runtime continuous stage motion leaves solid visible',()=>{
 const {parts,r}=instantiate('pulse');
 for(const [phase,expected] of [[0,0],[.2,0],[.35,1],[.5,2],[.65,1],[.8,0],[1,0]]){r.update(phase);near(parts.actuator.position.y,expected);assert.equal(parts.actuator.visible,true);}
});
