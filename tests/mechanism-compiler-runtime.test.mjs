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
 if(f.parents){const scene=new T.Scene();scene.add(...Object.values(parts));scene.updateMatrixWorld(true);for(const [id,parent] of Object.entries(f.parents))if(parent!==null)parts[parent].attach(parts[id]);scene.updateMatrixWorld(true);}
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


test('25.1 Run84 archive-derived corrected kinematic fixture closes both passive pins for 81 phases',()=>{
 const k='run84_corrected_kinematic_subset',fixture=fixtures[k];
 assert.ok(fixture,'Pinned Run84 archive fixture is required by replay workflow');
 const {parts,data,r}=instantiate(k);
 const A=Object.fromEntries(data.anchors.map(a=>[a.id,a]));
 function world(id){const a=A[id];parts[a.component_id].updateWorldMatrix(true,false);return parts[a.component_id].localToWorld(new T.Vector3(...a.local_point));}
 const pairs=[['rod_piston_anchor','wrist_pin_anchor'],['rod_crank_anchor','crank_pin_anchor']];
 const gid=data.coupled_groups[0].id,bridge=data.constraints.find(c=>c.type==='two_anchor_connection').id;
 const pistons=[],valves={intake:[],exhaust:[]},angles=[];
 for(let i=0;i<=80;i++){
  const f=r.update(i/80),g=f.coupled_groups[gid];
  assert.equal(g.status,'solved',JSON.stringify(g));
  assert.ok(g.max_pose_residual<1e-7);
  for(const [a,b] of pairs)near(world(a).distanceTo(world(b)),0);
  near(f.measurements[bridge].joint_separation_a,0);near(f.measurements[bridge].joint_separation_b,0);
  near(f.measurements.wrist_pin_joint.joint_separation,0);near(f.measurements.crank_pin_joint.joint_separation,0);
  pistons.push(world('wrist_pin_anchor').y);angles.push(f.measurements.crank_main_bearing.commanded_angle_rad);
  for(const name of ['intake','exhaust']){
   const o=parts[name+'_valve'];assert.equal(o.visible,true);
   const closed=1.5,stage=name==='intake'?0:3;
   const u=Math.max(0,Math.min(1,4*i/80-stage));
   near(o.position.y,closed-.1*Math.sin(Math.PI*u)**2);
   near(f.measurements[name+'_valve_slider'].axis_deviation,0);
   valves[name].push(o.position.y);
  }
 }
 near(angles.at(-1)-angles[0],4*Math.PI);
 for(let s=0;s<4;s++)for(let i=s*20;i<(s+1)*20;i++)assert.ok((s%2===0?-1:1)*(pistons[i+1]-pistons[i])>=-1e-8);
 for(const v of Object.values(valves)){near(Math.max(...v)-Math.min(...v),.1);near(v[0],v.at(-1));}
});


test('25.2 Run86 inferred body roles and explicitly corrected bearing fixture across 81 phases',()=>{
 const fixture=fixtures.run86_corrected_kinematic_subset;
 assert.ok(fixture,'Pinned Run86 archive fixture required');
 const {parts,data,r}=instantiate('run86_corrected_kinematic_subset');
 const A=Object.fromEntries(data.anchors.map(a=>[a.id,a]));
 const world=id=>{const a=A[id];parts[a.component_id].updateWorldMatrix(true,false);return parts[a.component_id].localToWorld(new T.Vector3(...a.local_point));};
 const pairs=[['wrist_pin_anchor','top_pin'],['bottom_pin','crank_pin_anchor'],['main_bearing','fixture_ground_bearing']];
 const positions=[],angles=[];
 for(let i=0;i<=80;i++){
  const f=r.update(i/80),g=f.coupled_groups[data.coupled_groups[0].id];
  assert.equal(g.status,'solved',JSON.stringify(g));assert.ok(g.max_pose_residual<1e-7);
  for(const [a,b] of pairs)near(world(a).distanceTo(world(b)),0);
  for(const id of ['wrist_pin_joint','crank_pin_joint','crank_main_bearing'])near(f.measurements[id].joint_separation,0);
  positions.push(world('wrist_pin_anchor').y);angles.push(f.measurements.crank_driver.commanded_angle_rad);
  for(const [name,stage] of [['intake',0],['exhaust',3]]){
   const o=parts[name+'_valve'];assert.equal(o.visible,true);
   const u=Math.max(0,Math.min(1,4*i/80-stage)),p=1-Math.abs(2*u-1),ease=p*p*(3-2*p);
   near(o.position.y,1.5-.2*ease);
  }
 }
 near(angles.at(-1)-angles[0],4*Math.PI);
 for(let s=0;s<4;s++)for(let i=s*20;i<(s+1)*20;i++)assert.ok((s%2===0?-1:1)*(positions[i+1]-positions[i])>=-1e-8);
});


test('25.3 Run89 corrected rest-pose fixture closes pins across 81 phases after aggregate audit',()=>{
 const fixture=fixtures.run89_corrected_kinematic_fixture;
 assert.ok(fixture,'Pinned Run89 fixture required');
 assert.equal(fixture.corrected_preflight.error_count,0);
 assert.equal(fixture.corrected_preflight.review_count,0);
 const {parts,data,r}=instantiate('run89_corrected_kinematic_fixture');
 const A=Object.fromEntries(data.anchors.map(a=>[a.id,a]));
 const world=id=>{const a=A[id];parts[a.component_id].updateWorldMatrix(true,false);return parts[a.component_id].localToWorld(new T.Vector3(...a.local_point));};
 const pairs=[['rod_big_end','crank_pin_anchor'],['rod_small_end','wrist_pin_anchor'],['crank_main_bearing','m_origin_bc143b5e573fcbf3de32a411']];
 const pos=[],angles=[];
 for(let i=0;i<=80;i++){
  const f=r.update(i/80),g=f.coupled_groups[data.coupled_groups[0].id];
  assert.equal(g.status,'solved',JSON.stringify(g));assert.ok(g.max_pose_residual<1e-7);
  for(const [a,b] of pairs)near(world(a).distanceTo(world(b)),0);
  pos.push(world('wrist_pin_anchor').y);angles.push(f.measurements.crank_driver.commanded_angle_rad);
  for(const [name,stage] of [['intake',0],['exhaust',3]]){
   const o=parts[name+'_valve'];assert.equal(o.visible,true);
   const u=Math.max(0,Math.min(1,4*i/80-stage)),p=1-Math.abs(2*u-1);
   near(o.position.y,1.5+.1*p*p*(3-2*p));
  }
 }
 near(angles.at(-1)-angles[0],4*Math.PI);
 for(let s=0;s<4;s++)for(let i=s*20;i<(s+1)*20;i++)assert.ok((s%2===0?-1:1)*(pos[i+1]-pos[i])>=-1e-8);
});


test('26 Run91 explicitly repaired kinematic subset closes both pins over 81 phases',()=>{
 const fixture=fixtures.run91_corrected_kinematic_subset;
 assert.ok(fixture);
 const {parts,data,r}=instantiate('run91_corrected_kinematic_subset');
 const A=Object.fromEntries(data.anchors.map(a=>[a.id,a]));
 const world=id=>{const a=A[id];parts[a.component_id].updateWorldMatrix(true,false);return parts[a.component_id].localToWorld(new T.Vector3(...a.local_point));};
 const angles=[],positions=[];
 for(let i=0;i<=80;i++){
  const f=r.update(i/80),g=f.coupled_groups[data.coupled_groups[0].id];
  assert.equal(g.status,'solved',JSON.stringify(g));assert.ok(g.max_pose_residual<1e-7);
  near(world('rod_bottom_anchor').distanceTo(world('crank_pin_anchor')),0);
  near(world('rod_top_anchor').distanceTo(world('wrist_pin_anchor')),0);
  angles.push(f.measurements.crank_actuator.commanded_angle_rad);positions.push(world('wrist_pin_anchor').y);
  for(const [name,lo] of [['intake',0],['exhaust',.75]]){
   const o=parts[name+'_valve'];assert.equal(o.visible,true);
   const u=Math.max(0,Math.min(1,(i/80-lo)/.25));near(o.position.y,.9+.1*Math.sin(Math.PI*u)**2);
  }
 }
 near(angles.at(-1)-angles[0],4*Math.PI);
 for(let s=0;s<4;s++)for(let i=s*20;i<(s+1)*20;i++)assert.ok((s%2===0?-1:1)*(positions[i+1]-positions[i])>=-1e-8);
});


test('26.1 Run94 measured serial arm closes joints and agrees with FK across 81 phases',()=>{
 const fixture=fixtures.run94_corrected_serial_fixture;
 assert.ok(fixture);
 const {parts,data,r}=instantiate('run94_corrected_serial_fixture');
 const A=Object.fromEntries(data.anchors.map(a=>[a.id,a]));
 const world=id=>{const a=A[id];parts[a.component_id].updateWorldMatrix(true,false);return parts[a.component_id].localToWorld(new T.Vector3(...a.local_point));};
 const initialBase=parts.base_mount.position.clone();
 const lengths=Object.fromEntries(fixture.measured_spans.map(s=>[s.component_id,s.value]));
 for(let i=0;i<=80;i++){
  const f=r.update(i/80),root=world('j1_origin'),elbow=world('j2_origin'),ee=world('ee_origin');
  near(root.distanceTo(world('j1_target')),0);
  near(elbow.distanceTo(world('j2_target')),0);
  near(ee.distanceTo(world('ee_target')),0);
  near(root.distanceTo(elbow),lengths.link_1_rigid);
  near(elbow.distanceTo(ee),lengths.link_2_rigid);
  near(parts.base_mount.position.distanceTo(initialBase),0);
  const q1=f.states.q1,q2=f.states.q2;
  const x=lengths.link_1_rigid*Math.cos(q1)+lengths.link_2_rigid*Math.cos(q1+q2);
  const y=lengths.link_1_rigid*Math.sin(q1)+lengths.link_2_rigid*Math.sin(q1+q2);
  near(ee.y-root.y,x);near(-(ee.x-root.x),y);
  near(f.states.x_ee,x);near(f.states.y_ee,y);
  near(ee.z-root.z,0);
 }
});


test('26.2 Run97 projected interfaces bind measured spans and agree with FK across 81 phases',()=>{
 const fixture=fixtures.run97_projected_serial_fixture;
 assert.ok(fixture);
 const {parts,data,r}=instantiate('run97_projected_serial_fixture');
 const A=Object.fromEntries(data.anchors.map(a=>[a.id,a]));
 const world=id=>{const a=A[id];parts[a.component_id].updateWorldMatrix(true,false);return parts[a.component_id].localToWorld(new T.Vector3(...a.local_point));};
 const L=Object.fromEntries(fixture.receipt.measured_equation_bindings.map(b=>[b.symbol,b.value]));
 const base=parts.base_anchor.position.clone();
 for(let i=0;i<=80;i++){
  const f=r.update(i/80),root=world('pivot_1'),elbow=world('pivot_2'),ee=world('fixture_ee_origin');
  near(root.distanceTo(world('fixture_base_bearing')),0);
  near(root.distanceTo(world('fixture_link1_proximal')),0);
  near(elbow.distanceTo(world('fixture_link1_distal')),0);
  near(elbow.distanceTo(world('fixture_link2_proximal')),0);
  near(ee.distanceTo(world('fixture_link2_distal')),0);
  near(root.distanceTo(elbow),L.l1);
  near(elbow.distanceTo(ee),L.l2);
  near(parts.base_anchor.position.distanceTo(base),0);
  const q1=f.states.q1,q2=f.states.q2;
  const x=L.l1*Math.cos(q1)+L.l2*Math.cos(q1+q2),y=L.l1*Math.sin(q1)+L.l2*Math.sin(q1+q2);
  near(ee.y-root.y,x);near(-(ee.x-root.x),y);near(ee.z-root.z,0);
  near(f.states.forward_kinematics_x,x);near(f.states.forward_kinematics_y,y);
  near(f.states.jacobian_determinant,L.l1*L.l2*Math.sin(q2));
 }
});


test('26.3 Run99 symbolic annotations remain non-executable and measured serial joints close across 81 phases',()=>{
 const fixture=fixtures.run99_symbolic_serial_fixture;
 assert.ok(fixture);
 const {parts,data,r}=instantiate('run99_symbolic_serial_fixture');
 const A=Object.fromEntries(data.anchors.map(a=>[a.id,a]));
 const world=id=>{const a=A[id];parts[a.component_id].updateWorldMatrix(true,false);return parts[a.component_id].localToWorld(new T.Vector3(...a.local_point));};
 const f0=r.update(0),l1=world('j1_pivot').distanceTo(world('j2_pivot')),l2=world('j2_pivot').distanceTo(world('ee_point'));
 near(l1,2.15);near(l2,2.15);
 for(let i=0;i<=80;i++){
  const f=r.update(i/80),root=world('j1_pivot'),elbow=world('j2_pivot'),ee=world('ee_point');
  near(root.distanceTo(world('base_pivot')),0);near(elbow.distanceTo(world('l1_end')),0);near(ee.distanceTo(world('l2_end')),0);
  near(root.distanceTo(elbow),l1);near(elbow.distanceTo(ee),l2);
  const q1=f.states.q1,q2=f.states.q2;
  near(ee.y-root.y,l1*Math.cos(q1)+l2*Math.cos(q1+q2));
  near(-(ee.x-root.x),l1*Math.sin(q1)+l2*Math.sin(q1+q2));
  assert.equal(f.states.jacobian_velocity,undefined);assert.equal(f.states.singularity_condition,undefined);
 }
});
